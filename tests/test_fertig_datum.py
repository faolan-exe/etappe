"""Das alte done_at kommt nur beim Zurücknehmen mit: zusammen mit dem Wechsel in eine fertige Spalte."""

import pytest
from conftest import iso, sql


@pytest.fixture
def columns(api):
    return {name: column["id"] for name, column in api.columns().items()}


def patch(api, story, data, expect):
    api.call("PATCH", f"stories/{story}", data, expect=expect)


def order(api, story, data, expect):
    api.call("POST", "order", {"kind": "board", "ids": [story], "moved": story, **data}, expect=expect)


both = pytest.mark.parametrize("move", [patch, order])


@both
@pytest.mark.parametrize("value, expect", [
    (iso(0), 200), (iso(-1), 200), ("2000-01-01", 200), (iso(1), 400), ("1999-12-31", 400), ("2101-01-01", 400),
    ("2026-02-29", 400), ("", 400), (None, 400), (5, 400), (True, 400)])
def test_datum_beim_wechsel_in_eine_fertige_spalte(api, columns, move, value, expect):
    story = api.new_story()
    move(api, story, {"column_id": columns["Fertig"], "done_at": value}, expect)
    wanted = ("done", value) if expect == 200 else ("todo", None)
    assert (api.story(story)["status"], api.story(story)["done_at"]) == wanted


@both
def test_ohne_datum_gilt_heute(api, columns, move):
    story = api.new_story()
    move(api, story, {"column_id": columns["Fertig"]}, 200)
    assert api.story(story)["done_at"] == iso(0)


@both
def test_datum_ohne_spaltenwechsel(api, columns, move):
    offen, fertig = api.new_story(), api.new_story(column_id=columns["Fertig"])
    move(api, offen, {"done_at": iso(-1)}, 400)
    move(api, fertig, {"done_at": iso(-1)}, 400)
    move(api, fertig, {"column_id": columns["Fertig"], "done_at": iso(-1)}, 400)
    assert (api.story(offen)["done_at"], api.story(fertig)["done_at"]) == (None, iso(0))


@both
@pytest.mark.parametrize("target", ["To do", "In Arbeit"])
def test_datum_mit_offener_zielspalte(api, columns, move, target):
    story = api.new_story(column_id=columns["Fertig"])
    move(api, story, {"column_id": columns[target], "done_at": iso(-1)}, 400)
    assert (api.story(story)["status"], api.story(story)["done_at"]) == ("done", iso(0))


@both
def test_datum_zwischen_zwei_fertigen_spalten(api, columns, move):
    """Die Story ist schon fertig, ihr Datum bleibt also stehen und lässt sich dabei nicht ändern."""
    story = api.new_story(column_id=columns["Fertig"])
    sql("UPDATE stories SET done_at = '2026-01-05' WHERE id = ?", story)
    archive = api.call("POST", "columns", {"name": "Archiv", "category": "done"})["id"]
    move(api, story, {"column_id": archive, "done_at": "2026-01-06"}, 400)
    assert (api.story(story)["column_id"], api.story(story)["done_at"]) == (columns["Fertig"], "2026-01-05")
    move(api, story, {"column_id": archive}, 200)
    assert (api.story(story)["column_id"], api.story(story)["done_at"]) == (archive, "2026-01-05")


def test_datum_beim_anlegen(api, columns):
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    api.call("POST", "stories", {"epic_id": epic, "title": "S", "column_id": columns["Fertig"], "done_at": iso(0)},
             expect=400)
    assert api.state()["stories"] == []


def test_reihenfolge_mit_datum_aber_ohne_story(api):
    story = api.new_story()
    epic = api.state()["epics"][0]["id"]
    api.call("POST", "order", {"kind": "board", "ids": [story], "done_at": iso(-1)}, expect=400)
    api.call("POST", "order", {"kind": "epics", "ids": [epic], "moved": epic, "done_at": iso(-1)}, expect=400)


def test_abgelehntes_datum_aendert_auch_die_reihenfolge_nicht(api, columns):
    first = api.new_story()
    second = api.call("POST", "stories", {"epic_id": api.story(first)["epic_id"], "title": "B"})["id"]
    api.call("POST", "order", {"kind": "board", "ids": [second, first], "moved": first,
                               "column_id": columns["Fertig"], "done_at": iso(1)}, expect=400)
    assert api.story(first)["board_position"] < api.story(second)["board_position"]


def test_fremde_story(api, other, columns):
    story = api.new_story()
    mine = other.columns()["Fertig"]["id"]
    patch(other, story, {"column_id": mine, "done_at": iso(-1)}, 404)
    order(other, story, {"column_id": mine, "done_at": iso(-1)}, 404)
