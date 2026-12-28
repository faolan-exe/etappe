import sqlite3

import db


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
