import os
import sqlite3
from contextlib import closing
from datetime import date
from urllib.parse import urlsplit

from flask import Flask, Response, g, jsonify, request
from werkzeug.exceptions import BadRequest, HTTPException, RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

import auth
import importer
from checks import CATEGORIES, EPIC_STATUS, MAX_COLUMNS, PRIORITIES, boolean, choice, day, number, optional_number, text
from db import connect, migrate, write_backup

HTTPS_ONLY = os.environ.get("HTTPS_ONLY", "false").lower() == "true"
PROXY_HOPS = int(os.environ.get("PROXY_HOPS", "0"))
PUBLIC = {"index", "static", "health", "login", "manifest"}

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config.update(MAX_CONTENT_LENGTH=256 * 1024, SEND_FILE_MAX_AGE_DEFAULT=0)
if PROXY_HOPS:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=PROXY_HOPS, x_proto=PROXY_HOPS)
migrate()


class NotFound(Exception):
    pass


@app.before_request
def guard():
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("Origin")
        if request.headers.get("X-Etappe") != "1" or (origin and urlsplit(origin).netloc != request.host):
            return jsonify(error="Anfrage abgelehnt."), 403
    if request.endpoint in ("index", "static", "health", "manifest"):
        return None
    g.db = connect()
    g.user = auth.load_user(g.db, HTTPS_ONLY)
    if g.user is None and request.endpoint not in PUBLIC:
        return jsonify(error="Bitte anmelden."), 401
    return None


@app.after_request
def headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
        "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    if HTTPS_ONLY:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if g.get("refresh_token") and "Set-Cookie" not in response.headers:
        auth.set_cookie(response, g.refresh_token, HTTPS_ONLY)
    return response


@app.teardown_request
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.errorhandler(ValueError)
def bad_value(error):
    return jsonify(error=str(error)), 400


@app.errorhandler(NotFound)
def missing(_error):
    return jsonify(error="Eintrag nicht gefunden."), 404


@app.errorhandler(HTTPException)
def http_error(error):
    return jsonify(error=error.name), error.code


def body():
    data = request.get_json()
    if not isinstance(data, dict):
        raise ValueError("Ungültige Anfrage.")
    return data


def owned(table, item_id):
    try:
        row = g.db.execute(f"SELECT * FROM {table} WHERE id = ? AND user_id = ?",
                           (number(item_id), g.user["id"])).fetchone()
    except OverflowError:  # passt nicht in die 64 Bit von SQLite, kann es also nicht geben
        raise NotFound from None
    if row is None:
        raise NotFound
    return row


def change(table, item_id, fields):
    if fields:
        columns = ", ".join(f"{name} = ?" for name in fields)
        g.db.execute(f"UPDATE {table} SET {columns} WHERE id = ? AND user_id = ?",
                     (*fields.values(), item_id, g.user["id"]))


def insert(table, fields):
    fields = {"user_id": g.user["id"], **fields}
    marks = ", ".join("?" for _ in fields)
    return g.db.execute(f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({marks})",
                        tuple(fields.values())).lastrowid


def next_position(table, column="position"):
    return g.db.execute(f"SELECT coalesce(max({column}), 0) + 1 FROM {table} WHERE user_id = ?",
                        (g.user["id"],)).fetchone()[0]


def active_sprint():
    return g.db.execute("SELECT * FROM sprints WHERE user_id = ? AND state = 'active'",
                        (g.user["id"],)).fetchone()


def rows(table, order):
    found = g.db.execute(f"SELECT * FROM {table} WHERE user_id = ? ORDER BY {order}", (g.user["id"],))
    return [{key: row[key] for key in row.keys() if key != "user_id"} for row in found]


def snapshot():
    return {
        "epics": rows("epics", "position, id"),
        "stories": rows("stories", "position, id"),
        "subtasks": rows("subtasks", "position, id"),
        "sprints": rows("sprints", "id DESC"),
        "columns": rows("board_columns", "position, id"),
    }


def result(**extra):
    return jsonify(user=g.user["username"], **snapshot(), **extra)


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/manifest.webmanifest")
def manifest():
    response = app.send_static_file("manifest.webmanifest")
    response.mimetype = "application/manifest+json"
    return response


@app.get("/healthz")
def health():
    db = connect()
    try:
        db.execute("SELECT 1 FROM users LIMIT 1")
    finally:
        db.close()
    return "ok"


@app.post("/api/login")
def login():
    data = body()
    username = text(data, "username", 64)
    password = data.get("password")
    if not isinstance(password, str) or len(password) > auth.MAX_PASSWORD:
        raise ValueError("Ungültiges Passwort.")
    user, failure = auth.verify_login(g.db, username, password)
    if failure:
        return failure
    token = auth.open_session(g.db, user["id"])
    return auth.set_cookie(jsonify(ok=True), token, HTTPS_ONLY)


@app.post("/api/logout")
def logout():
    with g.db:
        g.db.execute("DELETE FROM sessions WHERE token_hash = ?", (g.user["token_hash"],))
    return auth.set_cookie(jsonify(ok=True), "", HTTPS_ONLY, 0)


@app.post("/api/password")
def password():
    data = body()
    current = data.get("current")
    user = g.db.execute("SELECT password_hash FROM users WHERE id = ?", (g.user["id"],)).fetchone()
    if not isinstance(current, str) or len(current) > auth.MAX_PASSWORD \
            or not check_password_hash(user["password_hash"], current):
        raise ValueError("Das aktuelle Passwort stimmt nicht.")
    auth.check_new_password(data.get("new"))
    with g.db:
        g.db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                     (generate_password_hash(data["new"]), g.user["id"]))
        g.db.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                     (g.user["id"], g.user["token_hash"]))
    return jsonify(ok=True)


@app.get("/api/state")
def state():
    return result()


@app.get("/api/export")
def export():
    content = app.json.dumps({"version": importer.VERSION, "exported": date.today().isoformat(), **snapshot()},
                             indent=2, ensure_ascii=False)
    return Response(content, mimetype="application/json", headers={
        "Content-Disposition": f"attachment; filename=etappe-{date.today().isoformat()}.json"})


@app.post("/api/import")
def import_data():
    request.max_content_length = importer.MAX_BYTES
    try:
        data = request.get_json()
    except RequestEntityTooLarge:
        return jsonify(error=f"Die Datei ist zu groß. Höchstens {importer.MAX_BYTES // 1024**2} MB."), 413
    except (BadRequest, RecursionError):
        raise ValueError("Die Datei ist beschädigt oder kein JSON.") from None
    tables = importer.read(data)
    g.db.execute("BEGIN IMMEDIATE")
    with g.db:
        try:
            # Eigene Verbindung: Solange g.db die Sperre hält, wartet g.db.backup() endlos
            with closing(connect()) as reader:
                write_backup(reader, "-import")
        except (OSError, sqlite3.Error):
            app.logger.exception("Backup vor dem Import gescheitert")
            return jsonify(error="Das Backup ist gescheitert. Es wurde nichts importiert."), 500
        renumbered = replace_all(tables)
    return result(renumbered=renumbered)


def replace_all(tables):
    """Ersetzt alles, was dem Benutzer gehört, und liefert, wie viele Stories eine neue Nummer haben. IDs gelten über
    alle Benutzer hinweg: Was inzwischen einem anderen gehört, bekommt eine neue, und die Verweise ziehen mit."""
    for table in ("epics", "sprints", "board_columns"):  # Stories und Unteraufgaben hängen an den Epics
        g.db.execute(f"DELETE FROM {table} WHERE user_id = ?", (g.user["id"],))
    new_ids = {}
    for name, entries in tables.items():
        table = "board_columns" if name == "columns" else name
        taken = {row["id"] for row in g.db.execute(f"SELECT id FROM {table} WHERE user_id != ?", (g.user["id"],))}
        kept = {item_id for item_id in entries if item_id not in taken and item_id <= importer.HIGHEST}
        new_ids[name] = {None: None}
        # Neue IDs erst vergeben, wenn alle alten wieder ihren Platz haben
        for item_id in sorted(entries, key=lambda item_id: (item_id not in kept, item_id)):
            fields = {**entries[item_id], "id": item_id if item_id in kept else None}
            for key, target in importer.LINKS[name].items():
                fields[key] = new_ids[target][fields[key]]
            if name == "stories":
                column = tables["columns"][entries[item_id]["column_id"]]
                fields.update(column_fields({**column, "id": fields["column_id"]}, fields))
            new_ids[name][item_id] = insert(table, fields)
    return sum(old != new for old, new in new_ids["stories"].items())


@app.post("/api/epics")
def create_epic():
    data = body()
    with g.db:
        new_id = insert("epics", {
            "title": text(data, "title", 200, True),
            "description": text(data, "description", 10000),
            "status": choice(data.get("status", "backlog"), EPIC_STATUS),
            "color": choice(data.get("color", 0), range(8)),
            "position": next_position("epics"),
        })
    return result(id=new_id)


@app.patch("/api/epics/<int:item_id>")
def update_epic(item_id):
    data = body()
    owned("epics", item_id)
    fields = {}
    if "title" in data:
        fields["title"] = text(data, "title", 200, True)
    if "description" in data:
        fields["description"] = text(data, "description", 10000)
    if "status" in data:
        fields["status"] = choice(data["status"], EPIC_STATUS)
    if "color" in data:
        fields["color"] = choice(data["color"], range(8))
    with g.db:
        change("epics", item_id, fields)
    return result()


def column_fields(column, story=None):
    """status ist immer die Kategorie der Spalte. done_at bleibt beim Wechsel zwischen zwei Fertig-Spalten stehen."""
    done_at = None
    if column["category"] == "done":
        done_at = story["done_at"] if story and story["status"] == "done" else date.today().isoformat()
    return {"column_id": column["id"], "status": column["category"], "done_at": done_at}


def past_day(value):
    value = day(value)
    if value > date.today().isoformat():
        raise ValueError("Das Fertig-Datum liegt in der Zukunft.")
    return value


def move_fields(data, story):
    """Wechsel der Spalte. done_at darf nur mitkommen, wenn die Story dabei fertig wird: So behält sie beim
    Zurücknehmen ihr altes Datum."""
    fields = {}
    if story and "column_id" in data and data["column_id"] != story["column_id"]:
        fields = column_fields(owned("board_columns", data["column_id"]), story)
    if "done_at" in data:
        if fields.get("status") != "done" or story["status"] == "done":
            raise ValueError("Das Fertig-Datum gibt es nur beim Wechsel in eine fertige Spalte.")
        fields["done_at"] = past_day(data["done_at"])
    return fields


def first_column():
    return g.db.execute("SELECT * FROM board_columns WHERE user_id = ? AND category = 'todo' ORDER BY position, id",
                        (g.user["id"],)).fetchone()


def detail_fields(data):
    fields = {}
    if "priority" in data:
        fields["priority"] = choice(number(data["priority"]), PRIORITIES)
    if "due_date" in data:
        fields["due_date"] = None if data["due_date"] is None else day(data["due_date"])
    if "points" in data:
        fields["points"] = optional_number(data["points"], 0, 100)
    return fields


def sprint_target(data):
    """sprint_id nennt den laufenden oder einen geplanten Sprint, None das Backlog. in_sprint meint den laufenden.
    Nur unter der Schreibsperre aufrufen, sonst kann der Sprint bis zum Speichern abgeschlossen oder gelöscht sein."""
    if "sprint_id" in data:
        if data["sprint_id"] is None:
            return None
        sprint = owned("sprints", data["sprint_id"])
        if sprint["state"] == "closed":
            raise ValueError("Ein abgeschlossener Sprint nimmt keine Stories mehr an.")
        return sprint["id"]
    if not boolean(data.get("in_sprint", False)):
        return None
    sprint = active_sprint()
    if sprint is None:
        raise ValueError("Es läuft gerade kein Sprint.")
    return sprint["id"]


@app.post("/api/stories")
def create_story():
    data = body()
    epic = owned("epics", data.get("epic_id"))
    column = owned("board_columns", data["column_id"]) if "column_id" in data else first_column()
    move_fields(data, None)
    g.db.execute("BEGIN IMMEDIATE")
    with g.db:
        new_id = insert("stories", {
            "epic_id": epic["id"],
            "sprint_id": sprint_target(data),
            "title": text(data, "title", 300, True),
            "notes": text(data, "notes", 10000),
            "position": next_position("stories"),
            "board_position": next_position("stories", "board_position"),
            **column_fields(column),
            **detail_fields(data),
        })
    return result(id=new_id)


@app.patch("/api/stories/<int:item_id>")
def update_story(item_id):
    data = body()
    story = owned("stories", item_id)
    fields = {}
    if "title" in data:
        fields["title"] = text(data, "title", 300, True)
    if "notes" in data:
        fields["notes"] = text(data, "notes", 10000)
    if "epic_id" in data:
        fields["epic_id"] = owned("epics", data["epic_id"])["id"]
    fields.update(detail_fields(data))
    moved = move_fields(data, story)
    if moved:
        fields.update(moved)
        fields["board_position"] = next_position("stories", "board_position")
    g.db.execute("BEGIN IMMEDIATE")
    with g.db:
        if "sprint_id" in data or "in_sprint" in data:
            fields["sprint_id"] = sprint_target(data)
            fields["board_position"] = next_position("stories", "board_position")
        change("stories", item_id, fields)
    return result()


def check_fields(done, sub=None):
    """done_at ist der Tag des Abhakens. Noch einmal abhaken ändert ihn nicht, Zurücknehmen löscht ihn."""
    done_at = None
    if done:
        done_at = sub["done_at"] if sub and sub["done"] else date.today().isoformat()
    return {"done": int(done), "done_at": done_at}


@app.post("/api/subtasks")
def create_subtask():
    """done_at darf nur mit done mitkommen: So behält eine gelöschte Unteraufgabe beim Zurückholen ihr Datum."""
    data = body()
    story = owned("stories", data.get("story_id"))
    checked = check_fields(boolean(data.get("done", False)))
    if "done_at" in data:
        if not checked["done"]:
            raise ValueError("Das Fertig-Datum gibt es nur bei erledigten Unteraufgaben.")
        checked["done_at"] = past_day(data["done_at"])
    with g.db:
        new_id = insert("subtasks", {
            "story_id": story["id"],
            "title": text(data, "title", 300, True),
            "position": next_position("subtasks"),
            **checked,
        })
        if "after" in data:
            place_subtask(story["id"], new_id, data["after"])
    return result(id=new_id)


def place_subtask(story_id, item_id, after):
    """Reiht die Unteraufgabe hinter after ein, bei None ganz vorn."""
    ids = [row["id"] for row in g.db.execute(
        "SELECT id FROM subtasks WHERE story_id = ? AND user_id = ? AND id != ? ORDER BY position, id",
        (story_id, g.user["id"], item_id))]
    if after is not None and owned("subtasks", after)["id"] not in ids:
        raise ValueError("Die Unteraufgabe gehört zu einer anderen Story.")
    ids.insert(0 if after is None else ids.index(after) + 1, item_id)
    for position, sub_id in enumerate(ids, start=1):
        change("subtasks", sub_id, {"position": position})


@app.patch("/api/subtasks/<int:item_id>")
def update_subtask(item_id):
    data = body()
    sub = owned("subtasks", item_id)
    fields = {}
    if "title" in data:
        fields["title"] = text(data, "title", 300, True)
    if "done" in data:
        fields.update(check_fields(boolean(data["done"]), sub))
    with g.db:
        change("subtasks", item_id, fields)
    return result()


@app.delete("/api/<any(epics, stories, subtasks):table>/<int:item_id>")
def delete_item(table, item_id):
    owned(table, item_id)
    with g.db:
        g.db.execute(f"DELETE FROM {table} WHERE id = ? AND user_id = ?", (item_id, g.user["id"]))
    return result()


ORDER = {
    "epics": ("epics", "position"),
    "stories": ("stories", "position"),
    "board": ("stories", "board_position"),
    "subtasks": ("subtasks", "position"),
    "columns": ("board_columns", "position"),
}


@app.post("/api/order")
def order():
    data = body()
    kind = choice(data.get("kind"), tuple(ORDER))
    table, column = ORDER[kind]
    orders = {column: data.get("ids")}
    if "board" in data:  # Reihenfolge im Epic und im Board zusammen, damit Zurücknehmen ein Schritt bleibt
        choice(kind, ("stories",))
        orders["board_position"] = data["board"]
    if any(not isinstance(ids, list) or len(ids) > 2000 for ids in orders.values()):
        raise ValueError("Ungültige Reihenfolge.")
    known = {row["id"] for row in g.db.execute(f"SELECT id FROM {table} WHERE user_id = ?", (g.user["id"],))}
    fields = {}
    moved = None
    if "moved" in data:
        moved = owned(table, data["moved"])
        if table == "epics" and "status" in data:
            fields["status"] = choice(data["status"], EPIC_STATUS)
    fields.update(move_fields(data, moved if table == "stories" else None))
    g.db.execute("BEGIN IMMEDIATE")
    with g.db:
        if moved and table == "stories" and ("sprint_id" in data or "in_sprint" in data):
            fields["sprint_id"] = sprint_target(data)
        for name, ids in orders.items():
            for position, item_id in enumerate(ids, start=1):
                if number(item_id) in known:
                    change(table, item_id, {name: position})
        if fields:
            change(table, data["moved"], fields)
    return result()


def user_columns():
    return g.db.execute("SELECT * FROM board_columns WHERE user_id = ? ORDER BY position, id",
                        (g.user["id"],)).fetchall()


def keep_required(column):
    """Neue Stories brauchen eine offene Spalte, der Sprint-Abschluss eine fertige."""
    category = column["category"]
    if category != "doing" and sum(other["category"] == category for other in user_columns()) == 1:
        raise ValueError("Es muss mindestens eine offene und eine fertige Spalte geben.")


@app.post("/api/columns")
def create_column():
    data = body()
    fields = {"name": text(data, "name", 40, True), "category": choice(data.get("category"), CATEGORIES),
              "wip_limit": optional_number(data.get("wip_limit"), 1, 99)}
    existing = user_columns()
    if len(existing) >= MAX_COLUMNS:
        raise ValueError(f"Höchstens {MAX_COLUMNS} Spalten.")
    rank = CATEGORIES.index(fields["category"])
    index = max((place for place, column in enumerate(existing, start=1)
                 if CATEGORIES.index(column["category"]) <= rank), default=0)
    with g.db:
        new_id = insert("board_columns", fields)
        ids = [column["id"] for column in existing]
        ids.insert(index, new_id)
        for position, column_id in enumerate(ids, start=1):
            change("board_columns", column_id, {"position": position})
    return result(id=new_id)


@app.patch("/api/columns/<int:item_id>")
def update_column(item_id):
    data = body()
    column = owned("board_columns", item_id)
    fields = {}
    if "name" in data:
        fields["name"] = text(data, "name", 40, True)
    if "wip_limit" in data:
        fields["wip_limit"] = optional_number(data["wip_limit"], 1, 99)
    if "category" in data and choice(data["category"], CATEGORIES) != column["category"]:
        keep_required(column)
        fields["category"] = data["category"]
    with g.db:
        change("board_columns", item_id, fields)
        if "category" in fields:
            move_stories(item_id, owned("board_columns", item_id))
    return result()


def move_stories(from_id, column):
    for story in g.db.execute("SELECT * FROM stories WHERE column_id = ? AND user_id = ?",
                              (from_id, g.user["id"])).fetchall():
        change("stories", story["id"], column_fields(column, story))


@app.delete("/api/columns/<int:item_id>")
def delete_column(item_id):
    data = body()
    column = owned("board_columns", item_id)
    keep_required(column)
    target = owned("board_columns", data.get("move_to"))
    if target["id"] == item_id:
        raise ValueError("Die Stories brauchen eine andere Spalte.")
    with g.db:
        move_stories(item_id, target)
        g.db.execute("DELETE FROM board_columns WHERE id = ? AND user_id = ?", (item_id, g.user["id"]))
    return result()


def sprint_fields(data):
    start, end = (day(data.get(key), "Bitte gib Start und Ende an.") for key in ("start_date", "end_date"))
    if end < start:
        raise ValueError("Das Ende liegt vor dem Start.")
    return {"name": text(data, "name", 100, True), "goal": text(data, "goal", 1000),
            "start_date": start, "end_date": end}


@app.post("/api/sprints")
def create_sprint():
    data = body()
    fields = sprint_fields(data)
    if boolean(data.get("planned", False)):
        fields["state"] = "planned"
    elif active_sprint():
        raise ValueError("Es läuft schon ein Sprint.")
    with g.db:
        try:
            insert("sprints", fields)
        except sqlite3.IntegrityError as error:
            if str(error) != "UNIQUE constraint failed: sprints.user_id":  # Index one_active_sprint
                raise
            raise ValueError("Es läuft schon ein Sprint.") from None
    return result()


@app.patch("/api/sprints/<int:item_id>")
def update_sprint(item_id):
    owned("sprints", item_id)
    fields = sprint_fields(body())
    with g.db:
        change("sprints", item_id, fields)
    return result()


@app.delete("/api/sprints/<int:item_id>")
def delete_sprint(item_id):
    """Die Stories fallen über ON DELETE SET NULL zurück ins Backlog."""
    g.db.execute("BEGIN IMMEDIATE")
    with g.db:
        if owned("sprints", item_id)["state"] != "planned":
            raise ValueError("Nur geplante Sprints lassen sich löschen.")
        g.db.execute("DELETE FROM sprints WHERE id = ? AND user_id = ?", (item_id, g.user["id"]))
    return result()


@app.post("/api/sprints/<int:item_id>/start")
def start_sprint(item_id):
    owned("sprints", item_id)
    fields = sprint_fields(body())
    g.db.execute("BEGIN IMMEDIATE")
    with g.db:
        if owned("sprints", item_id)["state"] != "planned":
            raise ValueError("Nur geplante Sprints lassen sich starten.")
        if active_sprint():
            raise ValueError("Es läuft schon ein Sprint. Schließ ihn zuerst ab.")
        change("sprints", item_id, {**fields, "state": "active"})
    return result()


@app.post("/api/sprints/<int:item_id>/close")
def close_sprint(item_id):
    """Offene Stories gehen mit move_to in einen geplanten Sprint, mit next und carry in einen neuen, der sofort läuft,
    sonst ins Backlog."""
    data = body()
    following = sprint_fields(data["next"]) if isinstance(data.get("next"), dict) else None
    carry = boolean(data.get("carry", False))
    if carry and following is None:
        raise ValueError("Für die Übernahme fehlt der nächste Sprint.")
    move_to = data.get("move_to")
    if move_to is not None and following:
        raise ValueError("Offene Stories können nur in einen Sprint.")
    g.db.execute("BEGIN IMMEDIATE")
    with g.db:
        if owned("sprints", item_id)["state"] != "active":
            raise ValueError("Der Sprint ist schon abgeschlossen.")
        if move_to is not None and owned("sprints", move_to)["state"] != "planned":
            raise ValueError("Offene Stories können nur in einen geplanten Sprint.")
        counts = g.db.execute(
            "SELECT count(*) AS total, coalesce(sum(status = 'done'), 0) AS done FROM stories WHERE sprint_id = ?",
            (item_id,)).fetchone()
        change("sprints", item_id, {"state": "closed", "closed_at": date.today().isoformat(),
                                    "done_count": counts["done"], "total_count": counts["total"]})
        next_id = insert("sprints", following) if following else None
        if move_to is not None:  # hinter die schon eingeplanten
            for story in g.db.execute("SELECT id FROM stories WHERE sprint_id = ? AND user_id = ? AND status != 'done' "
                                      "ORDER BY board_position, id", (item_id, g.user["id"])).fetchall():
                change("stories", story["id"], {"board_position": next_position("stories", "board_position")})
        g.db.execute("UPDATE stories SET sprint_id = ? WHERE sprint_id = ? AND status != 'done'",
                     (next_id if carry else move_to, item_id))
    return result()
