import pytest
from conftest import WIDE, settle
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}
UNDO = "#toast button"
HINT = "Alle Stories sind fertig und ausgeblendet."


@pytest.fixture
def epic(api):
    """A offen, B fertig, C in Arbeit, D fertig, E offen"""
    columns = api.columns()
    epic_id = api.call("POST", "epics", {"title": "Epic"})["id"]
    for title, column in (("A", "To do"), ("B", "Fertig"), ("C", "In Arbeit"), ("D", "Fertig"), ("E", "To do")):
        api.call("POST", "stories", {"epic_id": epic_id, "title": title, "column_id": columns[column]["id"]})
    return epic_id


def chip(page):
    return page.locator("#hide-done")


def rows(page):
    return page.locator("#main .issue .title")


def saved(api, epic_id):
    """Titel in der gespeicherten Reihenfolge des Epics"""
    found = [story for story in api.state()["stories"] if story["epic_id"] == epic_id]
    return [story["title"] for story in sorted(found, key=lambda story: story["position"])]


def set_status(page, title, name):
    page.get_by_label(f"Status von {title}").select_option(label=name)


def drag(page, title, onto):
    row = page.locator(f".issue:has(.title:text-is('{title}'))").bounding_box()
    goal = page.locator(f".issue:has(.title:text-is('{onto}'))").bounding_box()
    page.mouse.move(row["x"] + 150, row["y"] + row["height"] / 2)
    page.mouse.down()
    page.mouse.move(goal["x"] + 150, goal["y"] + goal["height"] / 2, steps=15)
    page.wait_for_timeout(200)
    with page.expect_response("**/api/order"):
        page.mouse.up()
    settle(page, 100)


@pytest.mark.parametrize("size", [PHONE, WIDE], ids=["390", "1440"])
def test_fertige_aus_und_wieder_einblenden(api, epic, open_page, size):
    page = open_page(f"epic/{epic}", size)
    expect(rows(page)).to_have_text(["A", "B", "C", "D", "E"])
    expect(chip(page)).to_have_attribute("aria-pressed", "false")
    expect(chip(page)).to_have_text("Fertige ausblenden (2)")
    chip(page).click()
    expect(rows(page)).to_have_text(["A", "C", "E"])
    expect(chip(page)).to_have_attribute("aria-pressed", "true")
    expect(chip(page)).to_have_text("Fertige ausblenden (2)")
    expect(page.locator("#main .epic-state p")).to_have_text("2 von 5 fertig, 3 offen")
    chip(page).click()
    expect(rows(page)).to_have_text(["A", "B", "C", "D", "E"])


def test_fortschritt_und_infoleiste_zaehlen_weiter_alle(api, epic, open_page):
    page = open_page(f"epic/{epic}")
    before = page.locator("#main .form").inner_html(), page.locator("#aside").inner_html()
    chip(page).click()
    expect(rows(page)).to_have_count(3)
    assert (page.locator("#main .form").inner_html(), page.locator("#aside").inner_html()) == before


def test_knopf_steht_nur_bei_fertigen_stories(api, open_page):
    story = api.new_story()
    empty = api.call("POST", "epics", {"title": "Leer"})["id"]
    page = open_page(f"epic/{empty}")
    expect(page.locator("#quick-story")).to_be_visible()
    expect(chip(page)).to_have_count(0)
    page.goto(page.url.split("#")[0] + f"#/epic/{api.story(story)['epic_id']}")
    expect(rows(page)).to_have_text(["Story"])
    expect(chip(page)).to_have_count(0)
    set_status(page, "Story", "Fertig")
    expect(chip(page)).to_have_text("Fertige ausblenden (1)")
    set_status(page, "Story", "In Arbeit")
    expect(chip(page)).to_have_count(0)


def test_fertig_ist_jede_spalte_der_kategorie(api, epic, open_page):
    column = api.call("POST", "columns", {"name": "Verworfen", "category": "done"})["id"]
    story = next(story for story in api.state()["stories"] if story["title"] == "A")
    api.call("PATCH", f"stories/{story['id']}", {"column_id": column})
    page = open_page(f"epic/{epic}")
    expect(chip(page)).to_have_text("Fertige ausblenden (3)")
    chip(page).click()
    expect(rows(page)).to_have_text(["C", "E"])


def test_wahl_gilt_fuer_alle_epics_und_nach_dem_neuladen(api, epic, open_page):
    other = api.call("POST", "epics", {"title": "Zweites"})["id"]
    for title, column in (("X", "To do"), ("Y", "Fertig")):
        api.call("POST", "stories", {"epic_id": other, "title": title, "column_id": api.columns()[column]["id"]})
    page = open_page(f"epic/{epic}")
    chip(page).click()
    page.goto(page.url.split("#")[0] + f"#/epic/{other}")
    expect(rows(page)).to_have_text(["X"])
    page.reload()
    expect(rows(page)).to_have_text(["X"])
    expect(chip(page)).to_have_attribute("aria-pressed", "true")


@pytest.mark.parametrize("title, onto, expected", [
    ("E", "A", ["E", "A", "B", "C", "D"]),
    ("A", "C", ["B", "C", "A", "D", "E"]),
    ("A", "E", ["B", "C", "D", "E", "A"]),
])
def test_ziehen_laesst_ausgeblendete_an_ihrem_platz(api, epic, open_page, title, onto, expected):
    page = open_page(f"epic/{epic}")
    chip(page).click()
    expect(rows(page)).to_have_count(3)
    drag(page, title, onto)
    assert saved(api, epic) == expected
    chip(page).press("Enter")  # Ein Mausklick so kurz nach dem Neuzeichnen gilt als Fehlklick
    expect(rows(page)).to_have_text(expected)


def test_hinweis_wenn_alle_fertig_und_ausgeblendet_sind(api, open_page):
    story = api.new_story(column_id=api.columns()["Fertig"]["id"])
    page = open_page(f"epic/{api.story(story)['epic_id']}")
    expect(page.get_by_text(HINT)).to_have_count(0)
    chip(page).click()
    expect(page.get_by_text(HINT)).to_be_visible()
    expect(page.locator("#main .list")).to_have_count(0)
    page.fill("#quick-story", "Neu")
    page.keyboard.press("Enter")
    expect(rows(page)).to_have_text(["Neu"])
    expect(page.get_by_text(HINT)).to_have_count(0)


def test_leeres_epic_zeigt_den_hinweis_nicht(api, epic, open_page):
    empty = api.call("POST", "epics", {"title": "Leer"})["id"]
    page = open_page(f"epic/{epic}")
    chip(page).click()
    page.goto(page.url.split("#")[0] + f"#/epic/{empty}")
    expect(page.locator("#main .epic-state p", has_text="Noch keine Stories.")).to_be_visible()
    expect(page.get_by_text(HINT)).to_have_count(0)


def test_fertig_gewordene_verschwindet_und_kommt_per_rueckgaengig_zurueck(api, epic, open_page):
    page = open_page(f"epic/{epic}")
    chip(page).click()
    set_status(page, "C", "Fertig")
    expect(rows(page)).to_have_text(["A", "E"])
    expect(chip(page)).to_have_text("Fertige ausblenden (3)")
    page.locator(UNDO).click()
    expect(rows(page)).to_have_text(["A", "C", "E"])
    assert saved(api, epic) == ["A", "B", "C", "D", "E"]
    assert next(story for story in api.state()["stories"] if story["title"] == "C")["status"] == "doing"


def test_fokus_mit_ausgeblendeten(api, epic, open_page):
    page = open_page(f"epic/{epic}")
    chip(page).focus()
    page.keyboard.press("Enter")
    expect(rows(page)).to_have_count(3)
    expect(chip(page)).to_be_focused()
    # Die Story verschwindet: weiter beim nächsten Nachbarn
    page.get_by_label("Status von C").focus()
    page.keyboard.press("Shift")
    set_status(page, "C", "Fertig")
    expect(rows(page)).to_have_text(["A", "E"])
    expect(rows(page).nth(1)).to_be_focused()
    page.locator(UNDO).focus()
    page.keyboard.press("Enter")
    expect(rows(page)).to_have_text(["A", "C", "E"])
    settle(page, 100)
    expect(rows(page).nth(2)).to_be_focused()


@pytest.mark.parametrize("size", [PHONE, WIDE], ids=["390", "1440"])
def test_fokus_wenn_die_offene_story_fertig_wird(api, epic, open_page, size):
    page = open_page(f"epic/{epic}", size)
    chip(page).click()
    rows(page).nth(1).focus()
    page.keyboard.press("Enter")
    area = page.locator("#aside" if size == WIDE else "dialog")
    area.get_by_label("Status von C").select_option(label="Fertig")
    expect(rows(page)).to_have_text(["A", "E"])
    expect(area.get_by_label("Status von C")).to_be_visible()
    page.keyboard.press("Escape")
    expect(area.get_by_label("Status von C")).to_have_count(0)
    settle(page, 100)
    expect(rows(page).nth(1)).to_be_focused()


def test_fokus_wenn_die_letzte_offene_verschwindet(api, open_page):
    story = api.new_story()
    page = open_page(f"epic/{api.story(story)['epic_id']}")
    page.evaluate("setPref('hideDone', true)")
    page.get_by_label("Status von Story").focus()
    page.keyboard.press("Shift")
    set_status(page, "Story", "Fertig")
    expect(page.get_by_text(HINT)).to_be_visible()
    settle(page, 100)
    assert page.evaluate("document.activeElement !== document.body")
