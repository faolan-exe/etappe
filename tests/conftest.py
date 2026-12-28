import os
import sys
import tempfile
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="etappe-test-")
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

import db as database  # noqa: E402
import main  # noqa: E402

PASSWORD = "ein-langes-passwort"
HASH = generate_password_hash(PASSWORD, method="pbkdf2:sha256:1000")


class Api:
    def __init__(self, username):
        self.client = main.app.test_client()
        self.call("POST", "login", {"username": username, "password": PASSWORD})

    def call(self, method, path, data=None, expect=200):
        response = self.client.open(f"/api/{path}", method=method, json=data, headers={"X-Etappe": "1"})
        assert response.status_code == expect, response.get_json()
        return response.get_json()

    def state(self):
        return self.call("GET", "state")

    def story(self, story_id):
        return next(story for story in self.state()["stories"] if story["id"] == story_id)

    def columns(self):
        return {column["name"]: column for column in self.state()["columns"]}

    def new_story(self, **fields):
        epic = self.call("POST", "epics", {"title": "Epic"})["id"]
        return self.call("POST", "stories", {"epic_id": epic, "title": "Story", **fields})["id"]


def new_user(name):
    connection = database.connect()
    with connection:
        user_id = connection.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                                     (name, HASH)).lastrowid
        database.add_default_columns(connection, user_id)
    connection.close()
    return Api(name)


@pytest.fixture
def api():
    yield new_user("eins")
    connection = database.connect()
    with connection:
        connection.execute("DELETE FROM users")
    connection.close()


@pytest.fixture
def other(api):
    return new_user("zwei")
