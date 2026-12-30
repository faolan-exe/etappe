import re

import pytest
from conftest import PASSWORD, WIDE, iso, type_date
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}
TEXT = "Eine halbe Stunde getippt"


def view(page):
    return page.locator("#main > .detail")


def notes_of(page):
    return view(page).get_by_label("Beschreibung")


def open_view(api, open_page, size=WIDE, **fields):
    """Ruft die Ansicht einer neuen Story direkt auf."""
    story = api.new_story(**fields)
    page = open_page(f"story/{story}", size)
    expect(page.locator("#main h1")).to_have_text(f"ET-{story}")
    return story, page


def saved(page):
    """Wartet, bis alle Schreibzugriffe durch sind."""
    page.evaluate("queue")


# Hinein

@pytest.mark.parametrize("keyboard", [False, True], ids=["maus", "tastatur"])
def test_schluessel_in_der_leiste_oeffnet_die_ansicht(api, open_page, keyboard):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": iso(-1), "end_date": iso(8)})
    story = api.new_story(title="Kabel ziehen", in_sprint=True)
    epic = api.story(story)["epic_id"]
    page = open_page("sprint")
    page.locator("#main .card .title").click()
    link = page.locator("#aside").get_by_role("link", name=f"ET-{story} als eigene Ansicht öffnen")
    assert link.get_attribute("href") == f"#/story/{story}"
    if keyboard:
        link.focus()
        page.keyboard.press("Enter")
    else:
        link.click()
    expect(page.locator("#main h1")).to_have_text(f"ET-{story}")
    assert page.evaluate("location.hash") == f"#/story/{story}"
    expect(view(page).get_by_label("Titel", exact=True)).to_have_value("Kabel ziehen")
    expect(page.locator(".detail")).to_have_count(1)
    if keyboard:
        expect(page.locator("#main h1")).to_be_focused()
    page.locator("#main").get_by_role("link", name="Zum Epic").click()
    expect(page.locator("#main h1")).to_have_text("Epic")
    assert page.evaluate("location.hash") == f"#/epic/{epic}"


def open_aside(api, open_page, **fields):
    story = api.new_story(**fields)
    page = open_page(f"epic/{api.story(story)['epic_id']}")
    page.locator("#main .issue .title").click()
    return story, page, page.locator("#aside")


def test_angefangenes_steht_schon_da_waehrend_es_noch_speichert(api, open_page):
    story, page, aside = open_aside(api, open_page)
    waiting = []
    page.route("**/api/stories/*", lambda route: waiting.append(route))
    aside.get_by_label("Beschreibung").fill(TEXT)
    aside.locator("h2.key a").click()
    expect(page.locator("#main h1")).to_have_text(f"ET-{story}")
    expect(notes_of(page)).to_have_value(TEXT)
    assert (len(waiting), api.story(story)["notes"]) == (1, "")
    waiting[0].continue_()
    saved(page)
    expect(notes_of(page)).to_have_value(TEXT)
    expect(page.locator(".unsaved:visible")).to_have_count(0)
    assert api.story(story)["notes"] == TEXT


def test_angefangenes_steht_auch_da_wenn_das_speichern_scheitert(api, open_page):
    story, page, aside = open_aside(api, open_page)
    page.route("**/api/stories/*", lambda route: route.abort())
    aside.get_by_label("Beschreibung").fill(TEXT)
    aside.locator("h2.key a").click()
    expect(page.locator("#main h1")).to_have_text(f"ET-{story}")
    expect(view(page).locator(".unsaved")).to_contain_text("Beschreibung nicht gespeichert")
    expect(notes_of(page)).to_have_value(TEXT)
    page.unroute("**/api/stories/*")
    view(page).get_by_role("button", name="Erneut versuchen").click()
    expect(page.locator(".unsaved:visible")).to_have_count(0)
    assert api.story(story)["notes"] == TEXT


def test_ungueltige_punkte_in_der_leiste_werden_beim_wechsel_gemeldet(api, open_page):
    story, page, aside = open_aside(api, open_page, points=5)
    aside.get_by_label("Story Points").fill("150")
    aside.locator("h2.key a").click()
    expect(page.locator("#main h1")).to_have_text(f"ET-{story}")
    expect(page.locator("#toast")).to_contain_text("Story Points nicht gespeichert. Nur ganze Zahlen von 0 bis 100.")
    expect(view(page).get_by_label("Story Points")).to_have_value("5")
    assert api.story(story)["points"] == 5


def test_ungueltige_punkte_werden_bei_zurueck_gemeldet(api, open_page):
    story = api.new_story(points=5)
    page = open_page("backlog")
    page.evaluate(f"location.hash = '#/story/{story}'")
    view(page).get_by_label("Story Points").fill("150")
    page.go_back()
    expect(page.locator("#main h1")).to_have_text("Backlog")
    expect(page.locator("#toast")).to_contain_text("Story Points nicht gespeichert")
    assert api.story(story)["points"] == 5


def test_dieselbe_story_oeffnet_sich_nicht_doppelt(api, open_page):
    story, page = open_view(api, open_page)
    epic = api.story(story)["epic_id"]
    other = api.call("POST", "stories", {"epic_id": epic, "title": "Andere"})["id"]
    page.evaluate("load()")
    for wanted, count in ((story, 1), (other, 2)):
        page.keyboard.press("/")
        page.locator("dialog input").fill(f"ET-{wanted}")
        page.keyboard.press("Enter")
        expect(page.locator("dialog")).to_have_count(0)
        expect(page.locator(".detail")).to_have_count(count)
    # Von der einen Ansicht in die andere: Die Leiste schließt, die Ansicht wechselt
    page.locator("#aside h2.key a").click()
    expect(page.locator("#main h1")).to_have_text(f"ET-{other}")
    expect(view(page).get_by_label("Titel", exact=True)).to_have_value("Andere")
    expect(page.locator(".detail")).to_have_count(1)


def test_schmal_oeffnet_dieselbe_story_keinen_dialog(api, open_page):
    story, page = open_view(api, open_page, PHONE)
    page.evaluate(f"openStory({story})")
    expect(page.locator("dialog")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_adresse_bei_offenem_dialog_schliesst_ihn(api, open_page):
    story = api.new_story()
    page = open_page(f"epic/{api.story(story)['epic_id']}", PHONE)
    page.locator("#main .issue .title").click()
    page.locator("dialog").get_by_label("Beschreibung").fill(TEXT)
    page.evaluate(f"location.hash = '#/story/{story}'")
    expect(page.locator("#main h1")).to_have_text(f"ET-{story}")
    expect(page.locator("dialog")).to_have_count(0)
    expect(notes_of(page)).to_have_value(TEXT)
    saved(page)
    assert api.story(story)["notes"] == TEXT


# Bearbeiten

@pytest.mark.parametrize("size", [PHONE, WIDE], ids=["390", "1440"])
def test_bearbeiten_speichert_und_uebersteht_neuladen(api, open_page, size):
    story, page = open_view(api, open_page, size)
    view(page).get_by_label("Titel", exact=True).fill("Neuer Titel")
    notes_of(page).fill(TEXT)
    view(page).get_by_label("Priorität").select_option("1")
    view(page).get_by_label("Story Points").fill("8")
    view(page).get_by_label("Neue Unteraufgabe").fill("Schritt eins")
    page.keyboard.press("Enter")
    expect(view(page).get_by_label("Unteraufgabe", exact=True)).to_have_value("Schritt eins")
    saved(page)
    now = api.story(story)
    assert (now["title"], now["notes"], now["priority"], now["points"]) == ("Neuer Titel", TEXT, 1, 8)
    page.reload()
    expect(page.locator("#main h1")).to_have_text(f"ET-{story}")
    expect(view(page).get_by_label("Titel", exact=True)).to_have_value("Neuer Titel")
    expect(notes_of(page)).to_have_value(TEXT)


def test_text_fokus_und_cursor_ueberstehen_das_neuzeichnen(api, open_page):
    story, page = open_view(api, open_page)
    notes = notes_of(page)
    notes.click()
    page.evaluate("window.events = []; document.addEventListener('focusout', () => events.push('weg'))")
    page.keyboard.type("Anfang Ende")
    for _ in range(5):
        page.keyboard.press("ArrowLeft")
    api.call("PATCH", f"stories/{story}", {"priority": 1})
    page.evaluate("load()")
    expect(view(page).get_by_label("Priorität")).to_have_value("1")
    expect(notes).to_be_focused()
    page.keyboard.type(" Mitte")
    expect(notes).to_have_value("Anfang Mitte Ende")
    assert page.evaluate("events") == []


def test_griff_behaelt_beim_verschieben_den_fokus(api, open_page):
    story = api.new_story()
    for title in ("eins", "zwei", "drei"):
        api.call("POST", "subtasks", {"story_id": story, "title": title})
    page = open_page(f"story/{story}")
    grip = view(page).get_by_role("button", name="eins verschieben")
    grip.focus()
    for place in (1, 2):
        page.keyboard.press("ArrowDown")
        expect(view(page).locator(".subs input").nth(place)).to_have_value("eins")
        expect(grip).to_be_focused()


# Hinaus

def test_browser_zurueck_speichert_angefangenes(api, open_page):
    story = api.new_story()
    page = open_page("backlog")
    page.evaluate(f"location.hash = '#/story/{story}'")
    notes_of(page).fill(TEXT)
    page.go_back()
    expect(page.locator("#main h1")).to_have_text("Backlog")
    expect(page.locator("#main .unsaved")).to_have_count(0)
    saved(page)
    assert api.story(story)["notes"] == TEXT


def test_zurueck_speichert_auch_zahl_und_datum_unter_dem_cursor(api, open_page):
    story = api.new_story()
    page = open_page("backlog")
    page.evaluate(f"location.hash = '#/story/{story}'")
    view(page).get_by_label("Story Points").focus()
    page.keyboard.type("13")
    page.go_back()
    expect(page.locator("#main h1")).to_have_text("Backlog")
    saved(page)
    page.go_forward()
    view(page).get_by_label("Fällig am").focus()
    type_date(page, "05032027")
    page.go_back()
    expect(page.locator("#main h1")).to_have_text("Backlog")
    saved(page)
    assert (api.story(story)["points"], api.story(story)["due_date"]) == (13, "2027-03-05")


def test_ohne_server_verlassen_verliert_keinen_text(api, open_page):
    story, page = open_view(api, open_page)
    page.route("**/api/stories/*", lambda route: route.abort())
    notes_of(page).fill(TEXT)
    page.evaluate("location.hash = '#/backlog'")
    hint = page.locator("#main .unsaved")
    expect(hint).to_contain_text(f"ET-{story} enthält ungespeicherten Text")
    page.evaluate(f"location.hash = '#/story/{story}'")
    expect(notes_of(page)).to_have_value(TEXT)
    expect(page.locator(".unsaved:visible")).to_have_count(1)
    page.unroute("**/api/stories/*")
    view(page).get_by_role("button", name="Erneut versuchen").click()
    expect(page.locator(".unsaved:visible")).to_have_count(0)
    assert api.story(story)["notes"] == TEXT


def test_sitzungsende_behaelt_text_und_ansicht(api, open_page):
    story, page = open_view(api, open_page)
    notes_of(page).fill(TEXT)
    page.context.clear_cookies()
    page.evaluate("load().catch(() => {})")
    page.fill("input[autocomplete=username]", "eins")
    page.fill("input[type=password]", PASSWORD)
    page.keyboard.press("Enter")
    expect(page.locator("#main h1")).to_have_text(f"ET-{story}")
    expect(notes_of(page)).to_have_value(TEXT)
    expect(page.locator(".detail")).to_have_count(1)
    saved(page)
    assert api.story(story)["notes"] == TEXT


# Löschen und unbekannte Adressen

def test_loeschen_fuehrt_zum_epic(api, open_page):
    story = api.new_story()
    epic = api.story(story)["epic_id"]
    page = open_page("backlog")
    page.evaluate(f"location.hash = '#/story/{story}'")
    view(page).get_by_role("button", name="Story löschen").click()
    page.locator("dialog").get_by_role("button", name="Story löschen").click()
    expect(page).to_have_url(re.compile(f"#/epic/{epic}$"))
    expect(page.locator("#main h1")).to_have_text("Epic")
    expect(page.locator("dialog")).to_have_count(0)
    assert api.state()["stories"] == []
    # Der Eintrag der gelöschten Story ist aus dem Verlauf verschwunden
    page.go_back()
    expect(page.locator("#main h1")).to_have_text("Backlog")


def test_anderswo_geloescht_fuehrt_zum_epic(api, open_page):
    story, page = open_view(api, open_page)
    epic = api.story(story)["epic_id"]
    api.call("DELETE", f"stories/{story}")
    page.evaluate("load()")
    expect(page).to_have_url(re.compile(f"#/epic/{epic}$"))
    expect(page.locator("#main h1")).to_have_text("Epic")


@pytest.mark.parametrize("route", ["story/999999", "story/0", "story/abc", "story/"])
def test_unbekannte_story_zeigt_die_uebersicht(api, open_page, route):
    page = open_page(route)
    expect(page.locator("#main h1")).to_have_text("Übersicht")


def test_fremde_story_zeigt_die_uebersicht(api, other, open_page):
    page = open_page(f"story/{other.new_story()}")
    expect(page).to_have_url(re.compile("#/$"))
    expect(page.locator("#main h1")).to_have_text("Übersicht")
