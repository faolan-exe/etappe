import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import db


def old_database(folder, version):
    folder.mkdir(exist_ok=True)
    connection = sqlite3.connect(folder / "etappe.db")
    connection.executescript(";".join(db.MIGRATIONS[:version]) + f";PRAGMA user_version = {version};")
    if version:
        connection.execute("INSERT INTO users (id, username, password_hash) VALUES (1, 'u', '')")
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
