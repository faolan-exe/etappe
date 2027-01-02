"""Prüft eine Exportdatei vollständig, bevor main.py damit etwas ersetzt. Die Datei ist nicht vertrauenswürdig."""
from datetime import date, datetime

from checks import CATEGORIES, EPIC_STATUS, MAX_COLUMNS, PRIORITIES, calendar_day, choice, number, optional_number, text

VERSION = 2
MAX_BYTES = 16 * 1024 * 1024
# SQLite vergibt die nächste ID ab der höchsten, für alle Benutzer zusammen, und JavaScript rechnet nur bis 2**53 genau.
# Höhere IDs werden deshalb nicht übernommen, sondern neu vergeben.
HIGHEST = 2**52


def item_id(value):
    if not 0 < number(value) < 2**63:
        raise ValueError("Ungültige ID.")
    return value


def count(value):
    if not 0 <= number(value) <= HIGHEST:
        raise ValueError("Ungültige Zahl.")
    return value


def calendar(value):
    """Ohne den Jahresbereich aus ADR 4: Ältere Werte außerhalb dürfen im Bestand bleiben, also auch im Export."""
    return calendar_day(value).isoformat()


def timestamp(value):
    """Genau die Form, die datetime('now') in SQLite liefert."""
    try:
        if len(value) == 19 and datetime.fromisoformat(value).isoformat(" ") == value:
            return value
    except (TypeError, ValueError):
        pass
    raise ValueError("Ungültiger Zeitpunkt.")


def words(limit, required=False):
    def check(value):
        value = text({"value": value}, "value", limit, required)
        try:
            value.encode()
        except UnicodeEncodeError:  # halbe Zeichen wie \ud800, die SQLite nicht speichern kann
            raise ValueError("Ungültiger Text.") from None
        return value
    return check


def one_of(options):
    return lambda value: choice(value, options)


def number_of(options):
    return lambda value: choice(number(value), options)


def between(low, high):
    return lambda value: optional_number(value, low, high)


def optional(check):
    return lambda value: None if value is None else check(value)


# Liste in der Datei: Name eines Eintrags in Meldungen und seine Felder. Ein Verweis steht immer hinter seinem Ziel.
ENTRIES = {
    "columns": ("Spalte", {
        "id": item_id, "name": words(40, True), "category": one_of(CATEGORIES), "wip_limit": between(1, 99),
        "position": count,
    }),
    "sprints": ("Sprint", {
        "id": item_id, "name": words(100, True), "goal": words(1000), "start_date": calendar, "end_date": calendar,
        "state": one_of(("planned", "active", "closed")), "done_count": optional(count), "total_count": optional(count),
        "closed_at": optional(calendar),
    }),
    "epics": ("Epic", {
        "id": item_id, "title": words(200, True), "description": words(10000), "status": one_of(EPIC_STATUS),
        "color": number_of(range(8)), "position": count, "created_at": timestamp,
    }),
    "stories": ("Story", {
        "id": item_id, "epic_id": item_id, "sprint_id": optional(item_id), "column_id": item_id,
        "title": words(300, True), "notes": words(10000), "status": one_of(CATEGORIES), "position": count,
        "board_position": count, "created_at": timestamp, "done_at": optional(calendar),
        "priority": number_of(PRIORITIES), "due_date": optional(calendar), "points": between(0, 100),
    }),
    "subtasks": ("Unteraufgabe", {
        "id": item_id, "story_id": item_id, "title": words(300, True), "done": number_of((0, 1)), "position": count,
        "done_at": optional(calendar),
    }),
}
LINKS = {
    "columns": {}, "sprints": {}, "epics": {},
    "stories": {"epic_id": "epics", "sprint_id": "sprints", "column_id": "columns"},
    "subtasks": {"story_id": "stories"},
}


def read(data):
    """Liefert je Liste ein dict von der ID zum geprüften Eintrag, mit genau den Feldern aus ENTRIES."""
    if not isinstance(data, dict) or "version" not in data:
        raise ValueError("Das ist keine Exportdatei von Etappe.")
    if type(data["version"]) is not int or data["version"] != VERSION:
        raise ValueError(f"Die Datei hat eine unbekannte Version. Importieren lässt sich nur Version {VERSION}.")
    fields("Datei", data, {"version", "exported", *ENTRIES})
    calendar_day(data["exported"], "Datei (exported): Ungültiges Datum.")
    for name in ENTRIES:
        if not isinstance(data[name], list):
            raise ValueError(f"Datei ({name}): Ungültige Liste.")
    undated = without_dates(data["subtasks"])
    tables = {name: table(name, data[name], undated) for name in ENTRIES}
    check_links(tables)
    check_columns(tables["columns"])
    check_sprints(tables["sprints"])
    check_done(tables, undated)
    return tables


def fields(place, entry, expected):
    if not isinstance(entry, dict):
        raise ValueError(f"{place}: Ungültiger Eintrag.")
    for name in entry:
        if name not in expected:
            raise ValueError(f"{place}: Unbekanntes Feld „{name[:40]}“.")
    for name in expected:
        if name not in entry:
            raise ValueError(f"{place}: Das Feld „{name}“ fehlt.")


def without_dates(subtasks):
    """Exporte vor ADR 9 kennen done_at bei Unteraufgaben noch nicht. Dann fehlt es überall."""
    return all(isinstance(sub, dict) and "done_at" not in sub for sub in subtasks)


def table(name, entries, undated):
    label, checks = ENTRIES[name]
    if name == "subtasks" and undated:
        entries = [{**entry, "done_at": None} for entry in entries]
    found = {}
    for place, entry in enumerate(entries, start=1):
        fields(f"{label} {place}", entry, checks)
        checked = {}
        for key, check in checks.items():
            try:
                checked[key] = check(entry[key])
            except ValueError as error:
                raise ValueError(f"{label} {place} ({key}): {error}") from None
        if checked["id"] in found:
            raise ValueError(f"{label} {place}: Die ID {checked['id']} gibt es doppelt.")
        found[checked["id"]] = checked
    return found


def check_columns(columns):
    if len(columns) > MAX_COLUMNS:
        raise ValueError(f"Höchstens {MAX_COLUMNS} Spalten.")
    if not {"todo", "done"} <= {column["category"] for column in columns.values()}:
        raise ValueError("Es muss mindestens eine offene und eine fertige Spalte geben.")


def check_sprints(sprints):
    if sum(sprint["state"] == "active" for sprint in sprints.values()) > 1:
        raise ValueError("Es darf nur ein Sprint laufen.")
    for sprint in sprints.values():
        place = f"Sprint mit der ID {sprint['id']}"
        if sprint["end_date"] < sprint["start_date"]:
            raise ValueError(f"{place}: Das Ende liegt vor dem Start.")
        result = [sprint[key] for key in ("done_count", "total_count", "closed_at")]
        if [value is not None for value in result] != [sprint["state"] == "closed"] * 3:
            raise ValueError(f"{place}: Zustand und Ergebnis passen nicht zusammen.")
        if sprint["state"] == "closed" and sprint["done_count"] > sprint["total_count"]:
            raise ValueError(f"{place}: Es sind mehr Stories fertig, als es gibt.")


def check_links(tables):
    for name, links in LINKS.items():
        for entry in tables[name].values():
            for key, target in links.items():
                if entry[key] is not None and entry[key] not in tables[target]:
                    raise ValueError(f"{ENTRIES[name][0]} mit der ID {entry['id']} ({key}): "
                                     f"{entry[key]} gibt es in der Datei nicht.")


def check_done(tables, undated):
    for story in tables["stories"].values():
        place = f"Story mit der ID {story['id']}"
        if story["status"] != tables["columns"][story["column_id"]]["category"]:
            raise ValueError(f"{place}: Status und Spalte passen nicht zusammen.")
        if (story["done_at"] is not None) != (story["status"] == "done"):
            raise ValueError(f"{place}: Status und Fertig-Datum passen nicht zusammen.")
    for sub in tables["subtasks"].values():
        if undated and sub["done"]:  # dieselbe Regel wie in der Migration
            sub["done_at"] = tables["stories"][sub["story_id"]]["done_at"] or date.today().isoformat()
        if (sub["done_at"] is not None) != bool(sub["done"]):
            raise ValueError(f"Unteraufgabe mit der ID {sub['id']}: Haken und Fertig-Datum passen nicht zusammen.")
