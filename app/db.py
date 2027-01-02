import os
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
DB_PATH = DATA_DIR / "etappe.db"
LOCK_SECONDS = 10
KEEP_BACKUPS = 10

MIGRATIONS = [
    """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE sessions (
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at INTEGER NOT NULL
    );
    CREATE TABLE login_attempts (
        id INTEGER PRIMARY KEY,
        ip TEXT NOT NULL,
        username TEXT NOT NULL COLLATE NOCASE,
        at INTEGER NOT NULL
    );
    CREATE INDEX login_attempts_at ON login_attempts(at);
    CREATE TABLE epics (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'backlog' CHECK (status IN ('focus','backlog','paused','done')),
        color INTEGER NOT NULL DEFAULT 0,
        position INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX epics_user ON epics(user_id);
    CREATE TABLE sprints (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        goal TEXT NOT NULL DEFAULT '',
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'active' CHECK (state IN ('active','closed')),
        done_count INTEGER,
        total_count INTEGER,
        closed_at TEXT
    );
    CREATE UNIQUE INDEX one_active_sprint ON sprints(user_id) WHERE state = 'active';
    CREATE TABLE stories (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        epic_id INTEGER NOT NULL REFERENCES epics(id) ON DELETE CASCADE,
        sprint_id INTEGER REFERENCES sprints(id) ON DELETE SET NULL,
        title TEXT NOT NULL,
        notes TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo','doing','done')),
        position INTEGER NOT NULL DEFAULT 0,
        board_position INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        done_at TEXT
    );
    CREATE INDEX stories_user ON stories(user_id);
    CREATE INDEX stories_epic ON stories(epic_id);
    CREATE INDEX stories_sprint ON stories(sprint_id);
    CREATE TABLE subtasks (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        story_id INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0,1)),
        position INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX subtasks_user ON subtasks(user_id);
    CREATE INDEX subtasks_story ON subtasks(story_id);
    """,
    """
    CREATE TABLE board_columns (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        category TEXT NOT NULL CHECK (category IN ('todo','doing','done')),
        wip_limit INTEGER,
        position INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX board_columns_user ON board_columns(user_id);
    INSERT INTO board_columns (user_id, name, category, position) SELECT id, 'To do', 'todo', 1 FROM users;
    INSERT INTO board_columns (user_id, name, category, position) SELECT id, 'In Arbeit', 'doing', 2 FROM users;
    INSERT INTO board_columns (user_id, name, category, position) SELECT id, 'Fertig', 'done', 3 FROM users;
    ALTER TABLE stories ADD COLUMN column_id INTEGER REFERENCES board_columns(id);
    ALTER TABLE stories ADD COLUMN priority INTEGER NOT NULL DEFAULT 3;
    ALTER TABLE stories ADD COLUMN due_date TEXT;
    ALTER TABLE stories ADD COLUMN points INTEGER;
    UPDATE stories SET column_id = (
        SELECT c.id FROM board_columns c WHERE c.user_id = stories.user_id AND c.category = stories.status);
    CREATE INDEX stories_column ON stories(column_id);
    """,
    # Eine CHECK-Bedingung lässt sich in SQLite nur durch Neuaufbau der Tabelle ändern. Die Verweise aus stories
    # überstehen das, weil migrate() die Fremdschlüssel solange abschaltet.
    """
    CREATE TABLE sprints_new (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        goal TEXT NOT NULL DEFAULT '',
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'active' CHECK (state IN ('planned','active','closed')),
        done_count INTEGER,
        total_count INTEGER,
        closed_at TEXT
    );
    INSERT INTO sprints_new (id, user_id, name, goal, start_date, end_date, state, done_count, total_count, closed_at)
        SELECT id, user_id, name, goal, start_date, end_date, state, done_count, total_count, closed_at FROM sprints;
    DROP TABLE sprints;
    ALTER TABLE sprints_new RENAME TO sprints;
    CREATE UNIQUE INDEX one_active_sprint ON sprints(user_id) WHERE state = 'active';
    """,
    # Wann schon abgehakte Unteraufgaben erledigt wurden, ist nicht bekannt: Es gilt der Tag der Story, sonst heute.
    """
    ALTER TABLE subtasks ADD COLUMN done_at TEXT;
    UPDATE subtasks SET done_at = coalesce(
        (SELECT s.done_at FROM stories s WHERE s.id = subtasks.story_id), date('now', 'localtime')) WHERE done = 1;
    """,
]

DEFAULT_COLUMNS = (("To do", "todo"), ("In Arbeit", "doing"), ("Fertig", "done"))


def connect():
    db = sqlite3.connect(DB_PATH, timeout=LOCK_SECONDS)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def add_default_columns(db, user_id):
    db.executemany("INSERT INTO board_columns (user_id, name, category, position) VALUES (?, ?, ?, ?)",
                   [(user_id, name, category, position)
                    for position, (name, category) in enumerate(DEFAULT_COLUMNS, start=1)])


def enable_wal(db):
    """Beim Umschalten meldet SQLite „database is locked“ mitunter sofort, statt den Timeout abzuwarten."""
    deadline = time.monotonic() + LOCK_SECONDS
    while True:
        try:
            db.execute("PRAGMA journal_mode = WAL")
            return
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode & 0xFF != sqlite3.SQLITE_BUSY or time.monotonic() > deadline:
                raise
        time.sleep(0.05)


def schema_version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def write_backup(db, suffix=""):
    """Schreibt erst nach .part und benennt dann um: Was auf .db endet, ist vollständig. Wer .part anlegt, hat den Namen
    für sich. Ist er in dieser Sekunde schon vergeben, geht es mit der nächsten weiter. suffix nennt bei automatischen
    Backups den Anlass, von ihnen bleiben nur die letzten."""
    folder = DATA_DIR / "backups"
    folder.mkdir(exist_ok=True)
    while True:
        path = folder / f"etappe-{datetime.now():%Y-%m-%d-%H%M%S}{suffix}.db"
        part = path.with_suffix(".part")
        try:
            part.touch(exist_ok=False)
        except FileExistsError:
            time.sleep(0.1)
            continue
        if path.exists():
            part.unlink()
            time.sleep(0.1)
            continue
        try:
            with closing(sqlite3.connect(part)) as target:
                db.backup(target)
            part.rename(path)
        except BaseException:
            for leftover in folder.glob(f"{part.name}*"):
                leftover.unlink()
            raise
        if suffix:
            drop_old_backups(path, suffix)
        return path


def drop_old_backups(newest, suffix):
    """Zählt je Anlass: Startet der Container nach einer gescheiterten Migration immer wieder neu, verdrängt das keine
    Backups vor einem Import. newest bleibt immer, auch wenn die Uhr zurückgestellt wurde."""
    kind = {"import": "import", "schema": r"schema-\d+"}[suffix.split("-")[1]]
    name = re.compile(rf"etappe-\d{{4}}-\d\d-\d\d-\d{{6}}-{kind}\.db")
    old = sorted(path for path in newest.parent.iterdir() if name.fullmatch(path.name) and path != newest)
    for path in old[:-(KEEP_BACKUPS - 1)]:
        try:
            path.unlink()
        except OSError:  # Das neue Backup ist da, daran soll weder Start noch Import scheitern
            pass


def migrate():
    """Server und manage.py dürfen gleichzeitig starten: Was ansteht, entscheidet erst die Version unter der Sperre.
    Sie gilt für Backup und alle Schritte zusammen, sonst sähe der andere einen Zwischenstand und sicherte den."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = connect()
    try:
        enable_wal(db)
        db.execute("PRAGMA foreign_keys = OFF")  # sonst leert DROP TABLE die Verweise auf eine neu aufgebaute Tabelle
        db.autocommit = True  # sonst schließt executescript die offene Transaktion und gibt die Sperre frei
        if schema_version(db) < len(MIGRATIONS):
            db.execute("BEGIN IMMEDIATE")
            version = schema_version(db)
            if 0 < version < len(MIGRATIONS):
                # Eigene Verbindung: Solange db die Sperre hält, wartet db.backup() endlos
                with closing(connect()) as reader:
                    write_backup(reader, f"-schema-{version}")
            for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
                db.executescript(f"{script};PRAGMA user_version = {number};")
            db.execute("COMMIT")
    finally:
        db.close()
