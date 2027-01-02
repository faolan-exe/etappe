"""Import einer Exportdatei: Er ersetzt alles oder nichts und rührt nie an, was anderen gehört."""
import copy
import json
import sqlite3
from contextlib import closing
from datetime import date

import pytest
from conftest import PASSWORD, iso, new_user, sql

import db
import importer
import main

LISTS = ("epics", "stories", "subtasks", "sprints", "columns")
STAMP = "2026-01-02 03:04:05"
BIG = 2**63 - 1


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    """Nur die Backups landen im eigenen Ordner, die Datenbank bleibt die gemeinsame."""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    return tmp_path / "backups"


def column(item_id, category, **fields):
    return {"id": item_id, "name": category, "category": category, "wip_limit": None, "position": item_id, **fields}


def sprint(item_id, state="planned", **fields):
    done = {"done_count": 1, "total_count": 2, "closed_at": "2026-01-14"} if state == "closed" else {
        "done_count": None, "total_count": None, "closed_at": None}
    return {"id": item_id, "name": "S", "goal": "", "start_date": "2026-01-01", "end_date": "2026-01-14",
            "state": state, **done, **fields}


def story(item_id, **fields):
    return {"id": item_id, "epic_id": 1, "sprint_id": None, "column_id": 1, "title": "Story", "notes": "",
            "status": "todo", "position": 1, "board_position": 1, "created_at": STAMP, "done_at": None, "priority": 3,
            "due_date": None, "points": None, **fields}


def sub(item_id, **fields):
    return {"id": item_id, "story_id": 1, "title": "Schritt", "done": 0, "position": 1, "done_at": None, **fields}


def sample():
    return {
        "version": 2, "exported": "2026-01-20",
        "epics": [{"id": 1, "title": "Epic", "description": "", "status": "focus", "color": 0, "position": 1,
                   "created_at": STAMP}],
        "stories": [story(1), story(2, column_id=3, status="done", done_at="2026-01-05", sprint_id=1)],
        "subtasks": [sub(1), sub(2, done=1, done_at="2026-01-04")],
        "sprints": [sprint(2, "active"), sprint(1, "closed")],
        "columns": [column(1, "todo"), column(2, "doing"), column(3, "done")],
    }


def content(export):
    return {key: export[key] for key in ("version", *LISTS)}


def export(api):
    return api.call("GET", "export")


def rejected(api, data, message):
    """Abgelehnt mit passender Meldung, alles noch da und kein Backup."""
    before = api.state()
    answer = api.call("POST", "import", data, expect=400)
    assert message in answer["error"]
    assert api.state() == before


def send_raw(client, raw, **options):
    return client.post("/api/import", data=raw, content_type="application/json", headers={"X-Etappe": "1"}, **options)


def fill(api):
    """Ein Bestand mit allem, was sich über die Schnittstelle anlegen lässt."""
    review = api.call("POST", "columns", {"name": "Prüfung", "category": "doing", "wip_limit": 3})["id"]
    archive = api.call("POST", "columns", {"name": "Archiv", "category": "done"})["id"]
    columns = [item["id"] for item in api.state()["columns"]]
    api.call("POST", "order", {"kind": "columns", "ids": [archive, *(item for item in columns if item != archive)]})
    epic = api.call("POST", "epics", {"title": "E" * 200, "description": "ä\r\n\0😀" * 2000, "status": "focus",
                                      "color": 7})["id"]
    api.call("POST", "epics", {"title": "Leer", "status": "paused"})
    dates = {"start_date": iso(-5), "end_date": iso(8)}
    api.call("POST", "sprints", {"name": "Alt", "goal": "g" * 1000, **dates})
    old = api.state()["sprints"][0]["id"]
    place = {"epic_id": epic, "sprint_id": old, "column_id": archive}
    done = api.call("POST", "stories", {**place, "title": "T" * 300, "notes": "n" * 10000, "points": 0, "priority": 1,
                                        "due_date": "2000-01-01"})["id"]
    reopened = api.call("POST", "stories", {**place, "title": "Wieder offen", "points": 100,
                                            "due_date": "2100-12-31"})["id"]
    for title in ("offen", "fertig"):
        api.call("POST", "subtasks", {"story_id": done, "title": title, "done": title == "fertig"})
    api.call("POST", f"sprints/{old}/close", {"next": {"name": "Jetzt", "goal": "", **dates}})
    api.call("PATCH", f"stories/{reopened}", {"column_id": review})
    api.call("POST", "sprints", {"name": "Bald", "goal": "", "planned": True, **dates})
    for number, item in enumerate(api.state()["sprints"]):
        if item["state"] != "closed":
            api.call("POST", "stories", {"epic_id": epic, "title": f"Nr. {number}", "sprint_id": item["id"]})
    last = api.call("POST", "stories", {"epic_id": epic, "title": "Backlog"})["id"]
    api.call("POST", "order", {"kind": "stories", "ids": [last, reopened, done], "board": [reopened, last, done]})
    sql("UPDATE stories SET created_at = ?, done_at = ? WHERE id = ?", STAMP, "2026-01-05", done)
    sql("UPDATE epics SET created_at = ? WHERE id = ?", STAMP, epic)
    sql("UPDATE subtasks SET done_at = '2026-01-03' WHERE done = 1")
    return done, reopened


# Hin und zurück

def test_export_import_export_ergibt_dasselbe(api, folder):
    done, reopened = fill(api)
    first = export(api)
    assert {item["state"] for item in first["sprints"]} == {"planned", "active", "closed"}
    assert api.story(reopened)["status"] == "doing"
    assert api.story(reopened)["sprint_id"] == api.story(done)["sprint_id"]
    for item in first["epics"]:
        api.call("DELETE", f"epics/{item['id']}")
    api.new_story(title="Neu und gleich weg")
    answer = api.call("POST", "import", first)
    assert content(export(api)) == content(first)
    assert answer == {**api.state(), "renumbered": 0}
    # Noch einmal über den eigenen Stand ändert nichts
    api.call("POST", "import", first)
    assert content(export(api)) == content(first)


def test_import_in_ein_leeres_konto_und_danach_normal_weiter(api):
    api.call("POST", "import", sample())
    assert content(export(api)) == content(sample())
    new = api.call("POST", "stories", {"epic_id": 1, "title": "Neu"})["id"]
    assert (new, api.story(new)["column_id"], api.story(new)["position"]) == (3, 1, 2)
    api.call("PATCH", "stories/1", {"column_id": 3})
    assert api.story(1)["done_at"] == iso(0)


def test_leerer_bestand(api):
    api.new_story()
    empty = {**sample(), "epics": [], "stories": [], "subtasks": [], "sprints": []}
    api.call("POST", "import", empty)
    assert content(export(api)) == content(empty)


def test_daten_ausserhalb_des_jahresbereichs_bleiben_importierbar(api):
    """ADR 4: Ältere Werte dürfen im Bestand bleiben, also muss auch ihr Export wieder hineingehen."""
    story_id = api.new_story()
    api.call("POST", "sprints", {"name": "S", "goal": "", "start_date": "2026-01-01", "end_date": "2026-01-14"})
    sql("UPDATE stories SET due_date = '0027-01-05' WHERE id = ?", story_id)
    sql("UPDATE sprints SET start_date = '0202-01-01', end_date = '2999-12-31'")
    first = export(api)
    api.call("POST", "import", first)
    assert content(export(api)) == content(first)


# Ältere Exporte

def test_export_ohne_fertig_datum_der_unteraufgaben(api):
    data = sample()
    data["subtasks"] = [sub(1, done=1, story_id=2), sub(2, done=0, story_id=2), sub(3, done=1), sub(4, done=0)]
    for item in data["subtasks"]:
        del item["done_at"]
    api.call("POST", "import", data)
    found = {item["id"]: item["done_at"] for item in api.state()["subtasks"]}
    assert found == {1: "2026-01-05", 2: None, 3: iso(0), 4: None}


def test_fertig_datum_fehlt_nur_bei_manchen_unteraufgaben(api):
    data = sample()
    del data["subtasks"][1]["done_at"]
    rejected(api, data, "Unteraufgabe 2: Das Feld „done_at“ fehlt.")


# Andere Benutzer

def everything_of(name):
    user = sql("SELECT * FROM users WHERE username = ?", name)[0]
    tables = ("epics", "stories", "subtasks", "sprints", "board_columns", "sessions")
    owned = [sql(f"SELECT * FROM {table} WHERE user_id = ? ORDER BY 1", user["id"]) for table in tables]
    return [tuple(user), *([tuple(row) for row in found] for found in owned)]


def test_ids_eines_anderen_bekommen_neue_und_verweise_ziehen_mit(api, other):
    """Jede ID aus der Datei, die zwei gehört, wird neu. Die übrigen bleiben."""
    other.call("POST", "sprints", {"name": "Fremd", "goal": "", "start_date": "2026-01-01", "end_date": "2026-01-14"})
    foreign = other.new_story()
    other.call("POST", "subtasks", {"story_id": foreign, "title": "Fremd"})
    theirs = other.state()
    epic, step, lap, done = (theirs[key][0]["id"] for key in ("epics", "subtasks", "sprints", "columns"))
    before = everything_of("zwei")
    data = sample()
    data["epics"][0]["id"] = epic
    data["columns"] = [column(done, "todo"), column(900, "done"), column(901, "doing")]
    data["sprints"] = [sprint(lap, "closed"), sprint(902, "active")]
    data["stories"] = [
        story(foreign, title="A", epic_id=epic, column_id=done, sprint_id=lap),
        story(903, title="B", epic_id=epic, column_id=900, status="done", done_at="2026-01-05", sprint_id=902)]
    data["subtasks"] = [sub(step, story_id=foreign, title="zu A"), sub(904, story_id=903, title="zu B"),
                        sub(905, story_id=foreign, title="auch zu A")]
    answer = api.call("POST", "import", data)
    assert everything_of("zwei") == before
    assert answer["renumbered"] == 1
    first, second = sorted(answer["stories"], key=lambda item: item["title"])
    [new_epic] = answer["epics"]
    columns = {item["category"]: item["id"] for item in answer["columns"]}
    sprints = {item["state"]: item["id"] for item in answer["sprints"]}
    assert epic != new_epic["id"] and foreign != first["id"] and second["id"] == 903
    assert columns["done"] == 900 and columns["doing"] == 901 and columns["todo"] not in (done, 900, 901)
    assert sprints["active"] == 902 and sprints["closed"] not in (lap, 902)
    assert [(item["epic_id"], item["column_id"], item["sprint_id"], item["status"]) for item in (first, second)] == [
        (new_epic["id"], columns["todo"], sprints["closed"], "todo"), (new_epic["id"], 900, 902, "done")]
    steps = {item["title"]: item for item in answer["subtasks"]}
    assert {title: item["story_id"] for title, item in steps.items()} == {
        "zu A": first["id"], "zu B": 903, "auch zu A": first["id"]}
    assert steps["zu A"]["id"] not in (step, 904, 905) and steps["zu B"]["id"] == 904


def test_neue_id_trifft_keine_andere_aus_der_datei(api, other):
    """Die nächste freie ID nach dem Bestand steht selbst in der Datei und darf nicht vorher vergeben werden."""
    foreign = other.new_story()
    api.call("POST", "import", {**sample(), "subtasks": [], "stories": [
        story(foreign, title="weicht"), story(foreign + 1, title="bleibt"), story(foreign + 2, title="bleibt auch")]})
    assert {item["title"]: item["id"] for item in api.state()["stories"]} == {
        "weicht": foreign + 3, "bleibt": foreign + 1, "bleibt auch": foreign + 2}


def test_export_eines_anderen_kontos(api, other):
    """Derselbe Export in ein zweites Konto: alles neu nummeriert, sonst gleich, und das Original bleibt."""
    fill(api)
    first, before = export(api), everything_of("eins")
    answer = other.call("POST", "import", first)
    assert everything_of("eins") == before
    assert answer["renumbered"] == len(first["stories"])
    hidden = {"id", "epic_id", "sprint_id", "column_id", "story_id"}
    for key in LISTS:
        plain = [[{name: value for name, value in item.items() if name not in hidden} for item in state[key]]
                 for state in (first, answer)]
        assert plain[0] == plain[1]
        assert not {item["id"] for item in first[key]} & {item["id"] for item in answer[key]}


def test_riesige_id_verschiebt_nicht_die_nummern_aller(api, other):
    """SQLite zählt ab der höchsten ID weiter, auch für andere, und JavaScript kann so hohe nicht genau darstellen."""
    data = sample()
    data["stories"] = [story(1), story(2**52), story(2**53, title="Hoch"), story(BIG, title="Höher")]
    answer = api.call("POST", "import", data)
    assert answer["renumbered"] == 2
    assert all(item["id"] < 2**53 for item in answer["stories"])
    assert other.new_story() < 2**53


def test_konto_und_sitzungen_bleiben(api):
    account = [[tuple(row) for row in sql(f"SELECT * FROM {table}")] for table in ("users", "sessions")]
    api.call("POST", "import", sample())
    assert [[tuple(row) for row in sql(f"SELECT * FROM {table}")] for table in ("users", "sessions")] == account
    api.call("POST", "login", {"username": "eins", "password": PASSWORD})


# Alles oder nichts

def backup_titles(path):
    with closing(sqlite3.connect(path)) as connection:
        return [title for title, in connection.execute("SELECT title FROM stories")]


def test_backup_enthaelt_den_stand_vor_dem_import(api, folder):
    api.new_story(title="Vorher")
    api.call("POST", "import", sample())
    [path] = folder.iterdir()
    assert path.name.startswith("etappe-") and path.name.endswith("-import.db")
    assert backup_titles(path) == ["Vorher"]


def test_ohne_backup_kein_import(api, folder):
    api.new_story()
    before = api.state()
    folder.write_text("kein Ordner")
    answer = api.call("POST", "import", sample(), expect=500)
    assert "Backup" in answer["error"]
    assert api.state() == before
    folder.unlink()
    api.call("POST", "import", sample())


@pytest.mark.parametrize("table", ["board_columns", "sprints", "epics", "stories", "subtasks"])
def test_abbruch_mittendrin_laesst_alles_beim_alten(api, other, monkeypatch, table):
    fill(api)
    before, theirs = everything_of("eins"), everything_of("zwei")
    insert, seen = main.insert, []

    def failing(name, fields):
        seen.append(name)
        if name == table and seen.count(name) == 2:
            raise sqlite3.OperationalError("database or disk is full")
        return insert(name, fields)

    data = sample()
    data["epics"].append({**data["epics"][0], "id": 2})
    monkeypatch.setattr(main, "insert", failing)
    api.call("POST", "import", data, expect=500)
    monkeypatch.undo()
    assert (everything_of("eins"), everything_of("zwei")) == (before, theirs)


def test_schreiben_anderer_wartet_auf_den_import(api, monkeypatch):
    """Zwischen Backup und Ersetzen kann nichts dazukommen, was danach in beiden fehlte."""
    api.new_story()
    found = []

    def backup(reader, suffix):
        with closing(sqlite3.connect(db.DB_PATH, timeout=0)) as second:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                second.execute("UPDATE stories SET title = 'dazwischen'")
        found.append((suffix, reader.execute("SELECT count(*) FROM stories").fetchone()[0]))

    monkeypatch.setattr(main, "write_backup", backup)
    api.call("POST", "import", sample())
    assert found == [("-import", 1)]


# Kaputte und fremde Dateien

@pytest.mark.parametrize(("data", "message"), [
    ([], "keine Exportdatei"), ("x", "keine Exportdatei"), (5, "keine Exportdatei"),
    ({}, "keine Exportdatei"), ({"epics": []}, "keine Exportdatei"),
    *(({**sample(), "version": version}, "unbekannte Version") for version in (1, 3, 0, None, "2", 2.0, True, [2])),
])
def test_keine_passende_datei(api, folder, data, message):
    rejected(api, data, message)
    assert not folder.exists()


@pytest.mark.parametrize("raw", [b"", b"{", b"kein json", b"\xff\xfe\x00", b'{"version": 2,}', b"[" * 200_000,
                                 b'{"version": ' + b"9" * 5000 + b"}"])
def test_kaputtes_json(api, folder, raw):
    response = send_raw(api.client, raw)
    assert (response.status_code, response.get_json()["error"]) == (400, "Die Datei ist beschädigt oder kein JSON.")
    assert not folder.exists()


def test_json_ohne_inhalt(api):
    response = send_raw(api.client, b"null")
    assert (response.status_code, response.get_json()["error"]) == (400, "Das ist keine Exportdatei von Etappe.")


@pytest.mark.parametrize("key", ["exported", *LISTS])
def test_fehlender_teil(api, key):
    data = sample()
    del data[key]
    rejected(api, data, f"Das Feld „{key}“ fehlt.")


@pytest.mark.parametrize("key", LISTS)
@pytest.mark.parametrize("value", [None, {}, "x", 1, True])
def test_keine_liste(api, key, value):
    rejected(api, {**sample(), key: value}, f"Datei ({key}): Ungültige Liste.")


@pytest.mark.parametrize("key", LISTS)
@pytest.mark.parametrize("value", [None, [], "x", 1])
def test_eintrag_ist_kein_objekt(api, key, value):
    data = sample()
    data[key].append(value)
    rejected(api, data, "Ungültiger Eintrag.")


@pytest.mark.parametrize("key", LISTS)
@pytest.mark.parametrize("name", ["user_id", "quatsch", "ID", "x" * 5000])
def test_unbekanntes_feld(api, key, name):
    data = sample()
    data[key][0][name] = 1
    rejected(api, data, f"Unbekanntes Feld „{name[:40]}“.")


def test_unbekanntes_feld_in_der_datei(api):
    rejected(api, {**sample(), "user": "zwei"}, "Unbekanntes Feld „user“.")


@pytest.mark.parametrize(("key", "name"), [(key, name) for key in LISTS for name in sample()[key][0]
                                           if (key, name) != ("subtasks", "done_at")])
def test_fehlendes_feld(api, key, name):
    data = sample()
    del data[key][0][name]
    rejected(api, data, f"Das Feld „{name}“ fehlt.")


@pytest.mark.parametrize("key", LISTS)
def test_doppelte_id(api, key):
    data = sample()
    data[key].append(copy.deepcopy(data[key][0]))
    rejected(api, data, "gibt es doppelt.")


IDS = [0, -1, 2**63, -2**63, 10**30, 1.0, True, "1", None, [], {}]
WHOLE = [-1, 2**53, 2**63, 10**30, 1.5, True, "1", None, []]
DAYS = ["", "2026-02-30", "2026-13-01", "01.02.2026", "2026-01-01T00:00", "heute", 20260101, True, [], "\ud800"]
STAMPS = ["", "2026-01-02", "2026-01-02T03:04:05", "2026-02-30 03:04:05", "2026-01-02 25:00:00", "2026-01-02 03:04:05Z",
          "2026-01-02 03:04+01", 5, None, []]
TEXTS = [None, 5, True, [], {}, "\ud800"]
WRONG = [
    *((key, name, value) for key, name in [*((key, "id") for key in LISTS), ("stories", "epic_id"),
                                           ("stories", "column_id"), ("subtasks", "story_id")] for value in IDS),
    *(("stories", "sprint_id", value) for value in IDS if value is not None),
    *((key, name, value) for key, name in [*((key, "position") for key in LISTS if key != "sprints"),
                                           ("stories", "board_position")] for value in WHOLE),
    *((key, name, value) for key, name, limit in [
        ("epics", "title", 200), ("stories", "title", 300), ("subtasks", "title", 300), ("sprints", "name", 100),
        ("columns", "name", 40)] for value in [*TEXTS, "", "  ", "x" * (limit + 1)]),
    *((key, name, value) for key, name, limit in [
        ("epics", "description", 10000), ("stories", "notes", 10000), ("sprints", "goal", 1000)]
      for value in [*TEXTS, "x" * (limit + 1)]),
    *((key, "created_at", value) for key in ("epics", "stories") for value in STAMPS),
    *(("stories", "due_date", value) for value in DAYS),
    *(("sprints", name, value) for name in ("start_date", "end_date") for value in [*DAYS, None]),
    *((key, name, value) for key, name in [("epics", "status"), ("stories", "status"), ("sprints", "state"),
                                           ("columns", "category")] for value in ["quatsch", "", None, 1, [], {}]),
    *(("epics", "color", value) for value in (-1, 8, 1.0, True, None, "1", [])),
    *(("stories", "priority", value) for value in (0, 5, 1.0, True, None, "1", [])),
    *(("stories", "points", value) for value in (-1, 101, 1.0, True, "1", [])),
    *(("columns", "wip_limit", value) for value in (0, 100, 1.0, True, "1", [])),
    *(("subtasks", "done", value) for value in (-1, 2, 1.0, True, False, None, "1")),
]


@pytest.mark.parametrize("key", LISTS)
def test_falsche_werte(api, folder, key):
    """Der erste Eintrag ist jeweils gültig, bis auf das eine Feld."""
    for name, value in [(name, value) for where, name, value in WRONG if where == key]:
        data = sample()
        data[key][0][name] = value
        answer = api.call("POST", "import", data, expect=400)
        label = importer.ENTRIES[key][0]
        assert answer["error"].startswith(f"{label} 1 ({name}): "), (name, value, answer)
        assert len(answer["error"]) < 200
    assert not folder.exists()
    assert not api.state()["epics"]


@pytest.mark.parametrize("value", DAYS)
def test_falsches_exportdatum(api, value):
    rejected(api, {**sample(), "exported": value}, "Datei (exported): Ungültiges Datum.")


@pytest.mark.parametrize(("key", "name"), [("stories", "epic_id"), ("stories", "sprint_id"), ("stories", "column_id"),
                                           ("subtasks", "story_id")])
def test_verweis_ins_leere(api, other, key, name):
    """Auch ein Verweis auf den Eintrag eines anderen geht ins Leere."""
    other.call("POST", "sprints", {"name": "S", "goal": "", "start_date": "2026-01-01", "end_date": "2026-01-14"})
    other.new_story()
    target = {"epic_id": "epics", "sprint_id": "sprints", "column_id": "columns", "story_id": "stories"}[name]
    for value in (777, max(other.state()[target][0]["id"], 50)):
        data = sample()
        data[key][0][name] = value
        rejected(api, data, f"({name}): {value} gibt es in der Datei nicht.")


def changed(key, place=0, **fields):
    data = sample()
    data[key][place].update(fields)
    return data


@pytest.mark.parametrize(("data", "message"), [
    (changed("stories", status="doing"), "Status und Spalte"),
    (changed("stories", status="done", done_at="2026-01-05"), "Status und Spalte"),
    (changed("stories", column_id=3), "Status und Spalte"),
    (changed("stories", done_at="2026-01-05"), "Status und Fertig-Datum"),
    (changed("stories", 1, done_at=None), "Status und Fertig-Datum"),
    (changed("subtasks", done_at="2026-01-05"), "Haken und Fertig-Datum"),
    (changed("subtasks", 1, done_at=None), "Haken und Fertig-Datum"),
    (changed("columns", category="doing"), "mindestens eine offene und eine fertige Spalte"),
    (changed("columns", 2, category="doing"), "mindestens eine offene und eine fertige Spalte"),
    ({**sample(), "stories": [], "subtasks": [], "columns": []}, "mindestens eine offene und eine fertige Spalte"),
    (changed("sprints", 1, state="active", done_count=None, total_count=None, closed_at=None), "nur ein Sprint laufen"),
    (changed("sprints", end_date="2025-12-31"), "Das Ende liegt vor dem Start."),
    (changed("sprints", closed_at="2026-01-14"), "Zustand und Ergebnis"),
    (changed("sprints", state="planned", done_count=0), "Zustand und Ergebnis"),
    (changed("sprints", 1, closed_at=None), "Zustand und Ergebnis"),
    (changed("sprints", 1, total_count=None), "Zustand und Ergebnis"),
    (changed("sprints", 1, done_count=3), "mehr Stories fertig"),
])
def test_widersprueche(api, folder, data, message):
    rejected(api, data, message)
    assert not folder.exists()


def test_grenze_der_spalten(api):
    data = sample()
    data["columns"] += [column(number, "doing") for number in range(4, main.MAX_COLUMNS + 1)]
    api.call("POST", "import", data)
    assert len(api.state()["columns"]) == main.MAX_COLUMNS
    data["columns"].append(column(99, "doing"))
    rejected(api, data, f"Höchstens {main.MAX_COLUMNS} Spalten.")


# Zugang und Größe

def padded(size):
    raw = json.dumps(sample()).encode()
    return raw + b" " * (size - len(raw))


def test_nur_mit_header_und_anmeldung(api):
    assert api.client.post("/api/import", json=sample()).status_code == 403
    assert send_raw(main.app.test_client(), padded(1000)).status_code == 401
    assert send_raw(main.app.test_client(), padded(300 * 1024)).status_code == 401
    assert api.client.get("/api/import", headers={"X-Etappe": "1"}).status_code == 405


def test_groesse(api, folder):
    response = send_raw(api.client, padded(importer.MAX_BYTES + 1))
    assert (response.status_code, response.get_json()["error"]) == (413, "Die Datei ist zu groß. Höchstens 16 MB.")
    assert not folder.exists()
    assert send_raw(api.client, padded(importer.MAX_BYTES)).status_code == 200


def test_andere_routen_behalten_ihre_grenze(api):
    send_raw(api.client, padded(1000))
    response = api.client.post("/api/epics", data=padded(256 * 1024 + 1), content_type="application/json",
                               headers={"X-Etappe": "1"})
    assert response.status_code == 413


def test_groesserer_bestand(api):
    """Deutlich über der Grenze der anderen Routen."""
    data = sample()
    data["stories"] += [story(number, notes="n" * 500) for number in range(3, 2000)]
    assert len(json.dumps(data)) > 1024**2
    api.call("POST", "import", data)
    assert content(export(api))["stories"][0] == data["stories"][0]
    assert len(api.state()["stories"]) == 1999


def test_zweiter_benutzer_importiert_danach_auch(api):
    api.call("POST", "import", sample())
    second = new_user("zwei")
    assert second.call("POST", "import", sample())["renumbered"] == 2
    assert content(export(api)) == content(sample())
    assert date.fromisoformat(export(second)["exported"]) == date.today()
