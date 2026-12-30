import os
import sys
import tempfile
import threading
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

# Server und Browser rechnen in derselben Zeitzone, sonst weicht „heute“ in der CI nachts ab
os.environ["TZ"] = "Europe/Berlin"
time.tzset()
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="etappe-test-")
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

import db as database  # noqa: E402
import main  # noqa: E402

PASSWORD = "ein-langes-passwort"
HASH = generate_password_hash(PASSWORD, method="pbkdf2:sha256:1000")
SPRINT = {"name": "S", "goal": "", "start_date": "2026-01-01", "end_date": "2026-01-14"}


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


def sql(statement, *values):
    connection = database.connect()
    with connection:
        found = connection.execute(statement, values).fetchall()
    connection.close()
    return found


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
        connection.execute("DELETE FROM login_attempts")
    connection.close()


@pytest.fixture
def other(api):
    return new_user("zwei")


WIDE = {"width": 1440, "height": 900}


def iso(days):
    return (date.today() + timedelta(days)).isoformat()


def type_date(page, digits):
    """Tippt TTMMJJ oder TTMMJJJJ in das Datumsfeld unter dem Fokus. Ob es mit Tag oder Monat beginnt, hängt von der
    Sprache des Browsers ab und wird deshalb an einem Feld daneben probiert."""
    probe = page.context.new_page()
    probe.set_content('<input type="date" value="2000-01-01">')
    probe.focus("input")
    probe.keyboard.press("ArrowUp")
    month_first = probe.input_value("input") == "2000-02-01"
    probe.close()
    day, month, year = digits[:2], digits[2:4], digits[4:]
    page.keyboard.type((month + day if month_first else day + month) + year, delay=30)


def settle(page, pause):
    """Wartet die Pause ab und dann, bis alle Schreibzugriffe durch sind und neu gezeichnet ist. Eine feste Pause allein
    reicht auf langsamen Rechnern nicht."""
    page.wait_for_timeout(pause)
    page.evaluate("""async () => {
        for (let seen; seen !== queue;) {
            seen = queue;
            await seen;
            await new Promise((done) => setTimeout(done));
        }
    }""")


@pytest.fixture(scope="session")
def server():
    http = make_server("127.0.0.1", 0, main.app, threaded=True)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}"
    http.shutdown()


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as play:
        instance = play.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def open_page(server, browser, api):
    contexts = []

    def start(route="", size=WIDE, **options):
        context = browser.new_context(viewport=size, locale="de-DE", timezone_id=os.environ["TZ"], **options)
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(4000)
        page.goto(f"{server}/#/{route}")
        page.fill("input[autocomplete=username]", "eins")
        page.fill("input[type=password]", PASSWORD)
        page.keyboard.press("Enter")
        page.wait_for_selector("#main h1")
        return page

    yield start
    for context in contexts:
        context.close()
