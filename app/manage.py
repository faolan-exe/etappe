import argparse
import getpass
import sqlite3
import sys
from datetime import datetime

from werkzeug.security import generate_password_hash

import auth
from db import DATA_DIR, add_default_columns, connect, migrate


def ask_password():
    first = getpass.getpass("Passwort: ")
    auth.check_new_password(first)
    if first != getpass.getpass("Passwort wiederholen: "):
        raise ValueError("Die Passwörter sind verschieden.")
    return generate_password_hash(first)


def create_user(db, name):
    name = name.strip()
    if not 1 <= len(name) <= 64:
        raise ValueError("Der Benutzername muss 1 bis 64 Zeichen lang sein.")
    hashed = ask_password()
    try:
        with db:
            user_id = db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (name, hashed)).lastrowid
            add_default_columns(db, user_id)
    except sqlite3.IntegrityError:
        raise ValueError("Diesen Benutzer gibt es schon.") from None
    print(f"Benutzer {name} angelegt.")


def set_password(db, name):
    user = db.execute("SELECT id FROM users WHERE username = ?", (name.strip(),)).fetchone()
    if user is None:
        raise ValueError("Diesen Benutzer gibt es nicht.")
    hashed = ask_password()
    with db:
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hashed, user["id"]))
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
        db.execute("DELETE FROM login_attempts")
    print("Passwort geändert, alle Sitzungen beendet.")


def backup(db):
    folder = DATA_DIR / "backups"
    folder.mkdir(exist_ok=True)
    path = folder / f"etappe-{datetime.now():%Y-%m-%d-%H%M%S}.db"
    target = sqlite3.connect(path)
    db.backup(target)
    target.close()
    print(path)


def main():
    parser = argparse.ArgumentParser(prog="manage.py")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("create-user", "set-password"):
        commands.add_parser(command).add_argument("name")
    commands.add_parser("backup")
    options = parser.parse_args()
    migrate()
    db = connect()
    try:
        if options.command == "create-user":
            create_user(db, options.name)
        elif options.command == "set-password":
            set_password(db, options.name)
        else:
            backup(db)
    except ValueError as error:
        sys.exit(str(error))
    finally:
        db.close()


main()
