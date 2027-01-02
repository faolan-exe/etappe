"""Erledigte Unteraufgaben zählen in Fortschritt und Burndown des Sprints einzeln."""

import pytest
from conftest import iso, sql
from playwright.sync_api import expect


@pytest.fixture
def columns(api):
    return {name: column["id"] for name, column in api.columns().items()}


def sprint(api, start=-2, end=7):
    api.call("POST", "sprints", {"name": "S", "goal": "", "start_date": iso(start), "end_date": iso(end)})


def add(api, story, expect=200, **fields):
    return api.call("POST", "subtasks", {"story_id": story, "title": "U", **fields}, expect=expect).get("id")


def sub(api, item):
    return next((found["done"], found["done_at"]) for found in api.state()["subtasks"] if found["id"] == item)


def test_datum_kommt_und_geht_mit_dem_haken(api):
    item = add(api, api.new_story())
    assert sub(api, item) == (0, None)
    api.call("PATCH", f"subtasks/{item}", {"done": True})
    assert sub(api, item) == (1, iso(0))
    sql("UPDATE subtasks SET done_at = '2026-01-05' WHERE id = ?", item)
    for data in ({"done": True}, {"title": "neu"}):
        api.call("PATCH", f"subtasks/{item}", data)
        assert sub(api, item) == (1, "2026-01-05")
    api.call("PATCH", f"subtasks/{item}", {"done": False})
    assert sub(api, item) == (0, None)


@pytest.mark.parametrize("fields, wanted", [
    ({"done": True}, (1, iso(0))), ({"done": True, "done_at": iso(0)}, (1, iso(0))),
    ({"done": True, "done_at": iso(-1)}, (1, iso(-1)))])
def test_datum_beim_anlegen(api, fields, wanted):
    assert sub(api, add(api, api.new_story(), **fields)) == wanted


@pytest.mark.parametrize("fields", [
    {"done": True, "done_at": iso(1)}, {"done": True, "done_at": None}, {"done": True, "done_at": "1999-12-31"},
    {"done": False, "done_at": iso(0)}, {"done_at": iso(0)}])
def test_falsches_datum_beim_anlegen(api, fields):
    add(api, api.new_story(), expect=400, **fields)
    assert api.state()["subtasks"] == []


def figures(page):
    return (page.locator("#aside .stack").get_attribute("aria-label"),
            page.locator("#aside .burndown").get_attribute("aria-label").split(",")[0])


def test_abhaken_bewegt_balken_und_kurve(api, columns, open_page):
    sprint(api)
    story = api.new_story(in_sprint=True, column_id=columns["In Arbeit"])
    api.new_story(in_sprint=True)
    items = [add(api, story) for _ in range(4)]
    api.call("PATCH", f"subtasks/{items[0]}", {"done": True})
    page = open_page("sprint")
    assert figures(page) == ("Fertig 1, In Arbeit 3, Offen 1", "Burndown: 4 von 5 Aufgaben offen")
    expect(page.locator("#aside")).to_contain_text("Unteraufgaben zählen einzeln.")
    page.evaluate("id => send('PATCH', `subtasks/${id}`, { done: true })", items[1])
    assert figures(page) == ("Fertig 2, In Arbeit 2, Offen 1", "Burndown: 3 von 5 Aufgaben offen")
    page.evaluate("id => send('PATCH', `subtasks/${id}`, { done: false })", items[1])
    assert figures(page) == ("Fertig 1, In Arbeit 3, Offen 1", "Burndown: 4 von 5 Aufgaben offen")
    page.goto(page.url.split("#")[0] + "#/")
    expect(page.locator("#aside .stack")).to_have_attribute("aria-label", "Fertig 1, In Arbeit 3, Offen 1")


def test_fertige_story_schliesst_offene_unteraufgaben_ein(api, columns, open_page):
    sprint(api)
    story = api.new_story(in_sprint=True, column_id=columns["Fertig"])
    add(api, story)
    add(api, story, done=True)
    page = open_page("sprint")
    assert figures(page) == ("Fertig 2, In Arbeit 0, Offen 0", "Burndown: 0 von 2 Aufgaben offen")
    page.evaluate("([id, column_id]) => send('PATCH', `stories/${id}`, { column_id })", [story, columns["To do"]])
    assert figures(page) == ("Fertig 1, In Arbeit 0, Offen 1", "Burndown: 1 von 2 Aufgaben offen")


def test_es_gilt_der_fruehere_tag(api, columns, open_page):
    sprint(api)
    story = api.new_story(in_sprint=True, column_id=columns["Fertig"])
    sql("UPDATE stories SET done_at = ? WHERE id = ?", iso(-1), story)
    for day in (iso(-2), iso(-1), iso(0)):
        add(api, story, done=True, done_at=day)
    add(api, story)
    page = open_page("sprint")
    points = page.evaluate("burndownPoints(activeSprint(), workItems(state.stories)).map((point) => point.left)")
    assert points == [4, 3, 0, 0]


def test_tempo_beginnt_bei_dem_was_zum_start_offen_war(api, open_page):
    sprint(api, start=0)
    story = api.new_story(in_sprint=True)
    add(api, story, done=True, done_at=iso(-1))
    add(api, story)
    page = open_page("sprint")
    first = page.locator("#aside .series").get_attribute("points").split(" ")[0].split(",")[1]
    assert page.locator("#aside .ideal").get_attribute("y1") == first == "65"


def test_epic_zaehlt_weiter_stories(api, open_page):
    story = api.new_story()
    add(api, story, done=True)
    add(api, story)
    page = open_page(f"epic/{api.story(story)['epic_id']}")
    expect(page.locator("#aside .stack")).to_have_attribute("aria-label", "Fertig 0, In Arbeit 0, Offen 1")
    expect(page.locator("#aside")).not_to_contain_text("Unteraufgaben zählen einzeln.")


def test_rueckgaengig_behaelt_das_datum(api, open_page):
    story = api.new_story()
    add(api, story, done=True, done_at=iso(-3))
    page = open_page(f"epic/{api.story(story)['epic_id']}")
    page.locator("#main .issue .title").click()
    page.get_by_role("button", name="U löschen").click()
    with page.expect_response("**/api/subtasks"):
        page.get_by_role("button", name="Rückgängig").click()
    assert [(item["done"], item["done_at"]) for item in api.state()["subtasks"]] == [(1, iso(-3))]
