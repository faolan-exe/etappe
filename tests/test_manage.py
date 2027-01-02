import subprocess
import sys
from pathlib import Path

import main


def test_verwaltung(tmp_path):
    code = f"""
import os, sys, sqlite3, getpass
os.environ["DATA_DIR"] = {str(tmp_path)!r}
getpass.getpass = lambda _: "ein-langes-passwort"
def run(*args):
    sys.argv = ["manage.py", *args]
    sys.modules.pop("manage", None)
    import manage
run("create-user", "a")
db = sqlite3.connect({str(tmp_path / 'etappe.db')!r})
assert db.execute("SELECT count(*) FROM board_columns").fetchone()[0] == 3
db.execute("INSERT INTO sessions VALUES ('t', 1, 9999999999)"); db.commit()
run("set-password", "a")
assert db.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
assert not os.path.exists({str(tmp_path / 'backups')!r})
run("backup")
copy = next(__import__("pathlib").Path({str(tmp_path)!r}, "backups").glob("*.db"))
assert sqlite3.connect(copy).execute("SELECT username FROM users").fetchall() == [("a",)]
"""
    subprocess.run([sys.executable, "-c", code], cwd=Path(main.__file__).parent, check=True)
