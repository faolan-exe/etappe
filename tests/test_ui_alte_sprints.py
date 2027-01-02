import pytest
from conftest import WIDE, iso
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}
COUNTS = ".result"
MISSING = "#main .note"


def start(api, name, first=-13, last=0, **fields):
    api.call("POST", "sprints", {"name": name, "goal": "", "start_date": iso(first), "end_date": iso(last), **fields})
    return api.state()["sprints"][0]["id"]


def close(api, sprint, **data):
    api.call("POST", f"sprints/{sprint}/close", data)


def add(api, epic, title, sprint, column="Fertig"):
    return api.call("POST", "stories", {"epic_id": epic, "title": title, "sprint_id": sprint,
                                        "column_id": api.columns()[column]["id"]})["id"]


@pytest.fixture
def old(api):
    """Ein abgeschlossener Sprint mit zwei fertigen Stories. Die offene liegt seit dem Abschluss im Backlog."""
    epic = api.call("POST", "epics", {"title": "Garten"})["id"]
    sprint = start(api, "Alt", goal="Beet fertig")
    ids = {title: add(api, epic, title, sprint) for title in ("Umgraben", "Säen")}
    ids["Gießen"] = add(api, epic, "Gießen", sprint, "To do")
    close(api, sprint)
    return {"sprint": sprint, "epic": epic, **ids}


def titles(page):
    return page.locator("#main .issue .title")


def address(page):
    return page.evaluate("location.hash")


# Inhalt

def test_zeigt_zeitraum_ziel_ergebnis_und_stories(api, old, open_page):
    page = open_page(f"sprint/{old['sprint']}")
    expect(page.locator("#main h1")).to_have_text("Alt")
    expect(page).to_have_title("Alt – Etappe")
    dates, today = page.evaluate("[spanDates(state.sprints[0]).join(' bis '), shortDate(isoDate())]")
    expect(page.locator("#main .head")).to_contain_text(f"{dates}, abgeschlossen am {today}")
    expect(page.locator("#main .goal")).to_have_text("Beet fertig")
    expect(page.locator(COUNTS)).to_have_text("2 von 3 Stories fertig")
    expect(titles(page)).to_have_text(["Umgraben", "Säen"])
    expect(page.locator("#main .issue .epic-tag")).to_have_text(["Garten", "Garten"])
    expect(page.locator(MISSING)).to_contain_text("1 Story steht nicht mehr hier.")
    expect(page.locator("#nav a[aria-current=page]")).to_have_text("Sprint")


def test_ergebnis_bleibt_wenn_stories_geloescht_oder_verschoben_werden(api, old, open_page):
    running = start(api, "Neu", 1, 14)
    api.call("DELETE", f"stories/{old['Umgraben']}")
    api.call("PATCH", f"stories/{old['Säen']}", {"sprint_id": running})
    page = open_page(f"sprint/{old['sprint']}")
    expect(page.locator(COUNTS)).to_have_text("2 von 3 Stories fertig")
    expect(page.locator(MISSING)).to_contain_text("3 Stories stehen nicht mehr hier.")
    expect(page.locator("#main .list")).to_have_count(0)


def test_wieder_geoeffnete_story_steht_mit_jetzigem_status_da(api, old, open_page):
    api.call("PATCH", f"stories/{old['Säen']}", {"column_id": api.columns()["In Arbeit"]["id"]})
    page = open_page(f"sprint/{old['sprint']}")
    expect(titles(page)).to_have_text(["Umgraben", "Säen"])
    expect(page.locator("#main .issue .badge")).to_have_text(["Fertig", "In Arbeit"])
    expect(page.locator(COUNTS)).to_have_text("2 von 3 Stories fertig")


def test_ohne_fehlende_stories_kein_hinweis(api, open_page):
    epic = api.call("POST", "epics", {"title": "Epic"})["id"]
    full = start(api, "Voll")
    add(api, epic, "A", full)
    close(api, full)
    empty = start(api, "Leer")
    close(api, empty)
    page = open_page(f"sprint/{full}")
    expect(page.locator(COUNTS)).to_have_text("1 von 1 Story fertig")
    expect(page.locator(MISSING)).to_have_count(0)
    page.evaluate(f"location.hash = '#/sprint/{empty}'")
    expect(page.locator("#main h1")).to_have_text("Leer")
    expect(page.locator(COUNTS)).to_have_text("Beim Abschluss lagen keine Stories darin.")
    expect(page.locator(MISSING)).to_have_count(0)


def test_nur_ansehen(api, old, open_page):
    start(api, "Neu", 1, 14)  # läuft: Sonst gäbe es ohnehin kein Ziel zum Verschieben
    api.call("PATCH", f"stories/{old['Säen']}", {"column_id": api.columns()["To do"]["id"]})
    page = open_page(f"sprint/{old['sprint']}")
    expect(titles(page)).to_have_count(2)
    expect(page.locator("#main button:not(.title), #main select, #main input")).to_have_count(0)
    assert page.evaluate("Sortable.get(document.querySelector('#main .list')) ?? null") is None
    expect(page.locator("#aside h2")).to_have_text(["Frühere Sprints"])


@pytest.mark.parametrize("size", [WIDE, PHONE], ids=["breit", "schmal"])
def test_klick_oeffnet_die_story(api, old, open_page, size):
    page = open_page(f"sprint/{old['sprint']}", size)
    titles(page).first.click()
    shown = page.locator("#aside" if size is WIDE else "dialog")
    expect(shown.get_by_label("Titel", exact=True)).to_have_value("Umgraben")
    assert address(page) == f"#/sprint/{old['sprint']}"


# Adressen

def test_andere_adressen_fuehren_weiter(api, old, open_page):
    running = start(api, "Läuft", 1, 14)
    planned = start(api, "Geplant", 15, 28, planned=True)
    page = open_page(f"sprint/{running}")
    page.wait_for_function("location.hash === '#/sprint'")
    expect(page.locator("#main h1")).to_have_text("Läuft")
    page.evaluate(f"location.hash = '#/sprint/{planned}'")
    page.wait_for_function("location.hash === '#/backlog'")
    expect(page.locator("#main h1")).to_have_text("Backlog")
    page.evaluate("location.hash = '#/sprint/999999'")
    page.wait_for_function("location.hash === '#/'")
    expect(page.locator("#main h1")).to_have_text("Übersicht")


def test_fremder_sprint_ist_unbekannt(api, other, open_page):
    foreign = start(other, "Fremd")
    close(other, foreign)
    page = open_page(f"sprint/{foreign}")
    page.wait_for_function("location.hash === '#/'")
    expect(page.locator("#main h1")).to_have_text("Übersicht")


# Zugang

@pytest.mark.parametrize("running", [False, True], ids=["ohne-laufenden", "mit-laufendem"])
@pytest.mark.parametrize("size", [WIDE, PHONE], ids=["breit", "schmal"])
def test_weg_ueber_fruehere_sprints_und_zurueck(api, old, open_page, size, running):
    if running:
        start(api, "Läuft", 1, 14)
    page = open_page("sprint", size)
    heading = "Läuft" if running else "Sprint"
    expect(page.locator("#main h1")).to_have_text(heading)
    page.locator("#aside").get_by_role("link", name="Alt", exact=True).click()
    expect(page.locator("#main h1")).to_have_text("Alt")
    assert address(page) == f"#/sprint/{old['sprint']}"
    page.locator("#main").get_by_role("link", name="Zur Sprint-Ansicht").click()
    expect(page.locator("#main h1")).to_have_text(heading)


def test_auch_aeltere_sprints_sind_verlinkt(api, open_page):
    first = start(api, "Nr. 0")
    close(api, first)
    for number in range(1, 9):
        close(api, start(api, f"Nr. {number}"))
    page = open_page("backlog")
    page.locator("#aside summary", has_text="1 ältere").click()
    page.locator("#aside details").get_by_role("link", name="Nr. 0").click()
    expect(page.locator("#main h1")).to_have_text("Nr. 0")
    assert address(page) == f"#/sprint/{first}"
