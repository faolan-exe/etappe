import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import iso

import db


def old_database(folder, version):
    folder.mkdir(exist_ok=True)
    connection = sqlite3.connect(folder / "etappe.db")
    connection.executescript(";".join(db.MIGRATIONS[:version]) + f";PRAGMA user_version = {version};")
    if version:
        connection.execute("INSERT INTO users (id, username, password_hash) VALUES (1, 'u', '')")
    if version > 1:
        db.add_default_columns(connection, 1)
    connection.commit()
    return connection


def test_existing_stories_keep_their_status(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "etappe.db")
    old = sqlite3.connect(tmp_path / "etappe.db")
    old.executescript(db.MIGRATIONS[0] + "PRAGMA user_version = 1;")
    for user in (1, 2):
        old.execute("INSERT INTO users (id, username, password_hash) VALUES (?, ?, '')", (user, f"u{user}"))
        old.execute("INSERT INTO epics (id, user_id, title) VALUES (?, ?, 'E')", (user, user))
        for status in ("todo", "doing", "done"):
            old.execute("INSERT INTO stories (user_id, epic_id, title, status) VALUES (?, ?, 'S', ?)",
                        (user, user, status))
    old.commit()
    old.close()
    db.migrate()
    connection = db.connect()
    found = connection.execute(
        "SELECT s.user_id AS owner, s.status, c.user_id, c.category FROM stories s "
        "JOIN board_columns c ON c.id = s.column_id").fetchall()
    connection.close()
    assert len(found) == 6
    assert all(row["owner"] == row["user_id"] and row["status"] == row["category"] for row in found)


def test_geplante_sprints_behalten_alle_zuordnungen(tmp_path, monkeypatch):
    """Der Neuaufbau von sprints darf weder Sprints noch die Verweise aus stories verlieren."""
    monkeypatch.setattr(db, "MIGRATIONS", db.MIGRATIONS[:3])
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "etappe.db")
    old = old_database(tmp_path, 2)
    old.execute("INSERT INTO users (id, username, password_hash) VALUES (2, 'v', '')")
    db.add_default_columns(old, 2)
    old.executemany("INSERT INTO epics (id, user_id, title) VALUES (?, ?, 'E')", [(1, 1), (2, 2)])
    old.executemany(
        "INSERT INTO sprints (id, user_id, name, goal, start_date, end_date, state, done_count, total_count, "
        "closed_at) VALUES (?, ?, ?, 'Ziel', '2026-01-01', '2026-01-14', ?, ?, ?, ?)",
        [(3, 1, "Alt", "closed", 1, 2, "2026-01-14"), (5, 1, "Jetzt", "active", None, None, None),
         (9, 2, "Fremd", "active", None, None, None)])
    old.executemany("INSERT INTO stories (id, user_id, epic_id, sprint_id, column_id, title) "
                    "VALUES (?, ?, ?, ?, ?, 'S')",
                    [(1, 1, 1, 3, 1), (2, 1, 1, 5, 1), (3, 1, 1, None, 2), (4, 2, 2, 9, 4)])
    old.execute("INSERT INTO subtasks (user_id, story_id, title) VALUES (1, 2, 'U')")
    old.commit()
    tables = ("users", "epics", "sprints", "stories", "subtasks", "board_columns")
    before = {table: old.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() for table in tables}
    old.close()
    db.migrate()
    connection = db.connect()
    after = {table: [tuple(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY id")]
             for table in tables}
    assert after == before
    assert not connection.execute("PRAGMA foreign_key_check").fetchall()
    insert = "INSERT INTO sprints (user_id, name, start_date, end_date, state) VALUES (1, 'N', '2026-02-01', '', ?)"
    for _ in range(2):
        connection.execute(insert, ("planned",))
    for state, reason in (("active", "UNIQUE"), ("quatsch", "CHECK")):
        with pytest.raises(sqlite3.IntegrityError, match=reason):
            connection.execute(insert, (state,))
    # Der Fremdschlüssel zeigt auf die neue Tabelle und räumt weiter auf
    connection.execute("DELETE FROM sprints WHERE id = 5")
    left = connection.execute("SELECT sprint_id FROM stories ORDER BY id")
    assert [row["sprint_id"] for row in left] == [3, None, None, 9]
    connection.close()


def test_abgehakte_unteraufgaben_bekommen_ein_datum(tmp_path, monkeypatch):
    """Der Tag der Story, sonst heute. Offene bleiben ohne Datum, auch in einer fertigen Story."""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "etappe.db")
    old = old_database(tmp_path, 3)
    old.execute("INSERT INTO epics (id, user_id, title) VALUES (1, 1, 'E')")
    old.executemany("INSERT INTO stories (id, user_id, epic_id, column_id, title, status, done_at) "
                    "VALUES (?, 1, 1, ?, 'S', ?, ?)", [(1, 3, "done", "2026-01-05"), (2, 1, "todo", None)])
    old.executemany("INSERT INTO subtasks (user_id, story_id, title, done) VALUES (1, ?, 'U', ?)",
                    [(1, 1), (1, 0), (2, 1), (2, 0)])
    old.commit()
    old.close()
    db.migrate()
    connection = db.connect()
    found = [row["done_at"] for row in connection.execute("SELECT done_at FROM subtasks ORDER BY id")]
    connection.close()
    assert found == ["2026-01-05", None, iso(0), None]


@pytest.mark.parametrize("version", range(len(db.MIGRATIONS)))
def test_server_und_manage_duerfen_gleichzeitig_migrieren(tmp_path, version):
    for attempt in range(15):
        folder = tmp_path / str(attempt)
        if version:
            old_database(folder, version).close()
        runs = [subprocess.Popen([sys.executable, "-c", "import db; db.migrate()"], cwd=Path(db.__file__).parent,
                                 env={**os.environ, "DATA_DIR": str(folder)}, stderr=subprocess.PIPE, text=True)
                for _ in range(4)]
        errors = [run.communicate()[1].strip().splitlines()[-1:] for run in runs]
        assert not any(errors), errors
        connection = sqlite3.connect(folder / "etappe.db")
        assert connection.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)
        users, columns = (connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                          for table in ("users", "board_columns"))
        connection.close()
        assert columns == users * len(db.DEFAULT_COLUMNS)


def test_abgebrochene_migration_hinterlaesst_nichts(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "etappe.db")
    complete = db.MIGRATIONS
    monkeypatch.setattr(db, "MIGRATIONS", [*complete, "CREATE TABLE halb (id INTEGER); INSERT INTO fehlt VALUES (1);"])
    with pytest.raises(sqlite3.OperationalError, match="fehlt"):
        db.migrate()
    connection = sqlite3.connect(tmp_path / "etappe.db")
    assert connection.execute("PRAGMA user_version").fetchone()[0] == len(complete)
    assert not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'halb'").fetchall()
    monkeypatch.setattr(db, "MIGRATIONS", [*complete, "CREATE TABLE halb (id INTEGER);"])
    db.migrate()
    assert connection.execute("PRAGMA user_version").fetchone()[0] == len(complete) + 1
    connection.close()
