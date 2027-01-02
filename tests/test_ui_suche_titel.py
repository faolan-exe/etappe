import re

import pytest
from conftest import PASSWORD, WIDE, iso, settle
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}


def story_with(api, title, *subs, **fields):
    """Eine Story mit Unteraufgaben. Ein Sternchen am Anfang hakt die Unteraufgabe ab."""
    story = api.new_story(title=title, **fields)
    for sub in subs:
        sub_id = api.call("POST", "subtasks", {"story_id": story, "title": sub.lstrip("*")})["id"]
        if sub.startswith("*"):
            api.call("PATCH", f"subtasks/{sub_id}", {"done": True})
    return story


def search(page, words):
    """Öffnet bei Bedarf die Suche, tippt und liefert die Treffer."""
    if not page.locator("dialog").count():
        page.keyboard.press("/")
    page.locator("dialog input").fill(words)
    return page.locator("dialog .hits li")


# Suche

@pytest.mark.parametrize("words", ["kabel ziehen", "KABEL", "dose setzen"], ids=["offen", "gross", "erledigt"])
@pytest.mark.parametrize("size", [WIDE, PHONE], ids=["breit", "handy"])
def test_suche_findet_die_story_ueber_ihre_unteraufgabe(api, open_page, words, size):
    story = story_with(api, "Küche", "Kabel ziehen", "*Dose setzen")
    page = open_page(size=size)
    page.evaluate("searchSheet()")
    hits = search(page, words)
    expect(hits).to_have_count(1)
    expect(hits.locator(".key")).to_have_text(f"ET-{story}")
    expect(hits).to_contain_text("Küche")
    expect(hits.locator(".via")).to_have_text(f"Unteraufgabe: {'Dose setzen' if 'dose' in words else 'Kabel ziehen'}")
    expect(hits.locator(".via")).to_be_visible()
    page.keyboard.press("Enter")
    details = page.locator("#aside" if size == WIDE else "dialog")
    expect(details.get_by_label("Titel", exact=True)).to_have_value("Küche")


def test_suche_zeigt_jede_story_nur_einmal(api, open_page):
    """Auch wenn mehrere Unteraufgaben passen. Eine steht nur dabei, wenn in der Story selbst nichts passt."""
    story = story_with(api, "Kabel bestellen", "Kabel messen", "Kabel zahlen")
    story_with(api, "Flur", "Kabel eins", "Kabel zwei")
    api.call("POST", "subtasks", {"story_id": story, "title": f"Siehe ET-{story}"})
    page = open_page()
    hits = search(page, "kabel")
    expect(hits.locator(".key")).to_have_count(2)
    expect(hits.nth(0)).to_contain_text("Kabel bestellen")
    expect(hits.nth(0).locator(".via")).to_have_count(0)
    expect(hits.nth(1).locator(".via")).to_have_text("Unteraufgabe: Kabel eins")
    hits = search(page, f"et-{story}")
    expect(hits).to_have_count(1)
    expect(hits.locator(".via")).to_have_count(0)


def test_treffer_ueber_unteraufgaben_verdraengen_keine_direkten(api, open_page):
    """Die Liste ist kurz. Was in der Story selbst steht, kommt zuerst, auch wenn sie fertig ist."""
    for number in range(13):
        story_with(api, f"Raum {number}", "Kabel")
    done = next(column["id"] for column in api.state()["columns"] if column["category"] == "done")
    story_with(api, "Kabel bestellt", column_id=done)
    page = open_page()
    expect(search(page, "kabel").first).to_contain_text("Kabel bestellt")


def test_suche_verbindet_keine_zwei_unteraufgaben(api, open_page):
    story_with(api, "Wand", "Rot", "Blau")
    page = open_page()
    expect(search(page, "rot")).to_have_count(1)
    expect(search(page, "rot blau")).to_have_text("Nichts gefunden")


def test_suche_kennt_den_neuen_titel_der_unteraufgabe(api, open_page):
    story = story_with(api, "Küche", "Kabel")
    page = open_page()
    expect(search(page, "kabel").locator(".via")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_have_count(0)
    sub = api.state()["subtasks"][0]["id"]
    page.evaluate(f"send('PATCH', 'subtasks/{sub}', {{ title: 'Rohr' }})")
    settle(page, 50)
    expect(search(page, "kabel")).to_have_text("Nichts gefunden")
    expect(search(page, "rohr").locator(".key")).to_have_text(f"ET-{story}")


# Filter

@pytest.mark.parametrize("words", ["kabel", "DOSE"], ids=["offen", "erledigt"])
@pytest.mark.parametrize("view", ["sprint", "backlog"])
def test_filter_findet_die_story_ueber_ihre_unteraufgabe(api, open_page, view, words):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": iso(-1), "end_date": iso(8)})
    inside = view == "sprint"
    story = story_with(api, "Küche", "Kabel ziehen", "Kabel messen", "*Dose setzen", in_sprint=inside)
    story_with(api, "Flur", "Streichen", in_sprint=inside)
    page = open_page(view)
    items = page.locator("#main .card, #main .issue")
    expect(items).to_have_count(2)
    page.fill("#filter-text", words)
    expect(items).to_have_count(1)
    expect(items).to_have_attribute("data-id", str(story))
    expect(page.locator(".filters")).to_contain_text("1 von 2")


def test_filter_folgt_neuen_und_geloeschten_unteraufgaben(api, open_page):
    story = story_with(api, "Küche")
    page = open_page("backlog")
    items = page.locator("#main .issue")
    page.fill("#filter-text", "kabel")
    expect(items).to_have_count(0)
    page.evaluate(f"send('POST', 'subtasks', {{ story_id: {story}, title: 'Kabel' }})")
    expect(items).to_have_count(1)
    page.evaluate("send('DELETE', `subtasks/${state.subtasks[0].id}`)")
    expect(items).to_have_count(0)


# Titel des Tabs

def test_titel_nennt_die_ansicht(api, open_page):
    story = api.new_story(title="Kabel ziehen")
    epic = api.story(story)["epic_id"]
    api.call("PATCH", f"epics/{epic}", {"title": "Umbau"})
    page = open_page()
    expect(page).to_have_title("Übersicht – Etappe")
    for route, title in {"sprint": "Sprint", "backlog": "Backlog", "settings": "Einstellungen", f"epic/{epic}": "Umbau",
                         f"story/{story}": f"ET-{story} Kabel ziehen", "": "Übersicht"}.items():
        page.evaluate("(route) => { location.hash = `#/${route}`; }", route)
        expect(page).to_have_title(f"{title} – Etappe")


@pytest.mark.parametrize("route", ["epic/999999", "story/999999", "gibtsnicht"])
def test_titel_bei_unbekannter_adresse(api, open_page, route):
    expect(open_page(route)).to_have_title("Übersicht – Etappe")


def test_titel_nennt_den_laufenden_sprint(api, open_page):
    api.call("POST", "sprints", {"name": "Geplant", "goal": "", "start_date": iso(20), "end_date": iso(30),
                                 "planned": True})
    page = open_page("sprint")
    expect(page).to_have_title("Sprint – Etappe")
    api.call("POST", "sprints", {"name": "Frühjahr", "goal": "", "start_date": iso(-1), "end_date": iso(8)})
    page.evaluate("load()")
    expect(page).to_have_title("Frühjahr – Etappe")
    page.evaluate("send('PATCH', `sprints/${activeSprint().id}`, { ...activeSprint(), name: 'Sommer' })")
    expect(page).to_have_title("Sommer – Etappe")


def test_titel_zieht_nach_dem_umbenennen_nach(api, open_page):
    story = api.new_story(title="Alt")
    page = open_page(f"story/{story}")
    expect(page).to_have_title(f"ET-{story} Alt – Etappe")
    page.locator("#main").get_by_label("Titel", exact=True).fill("Neu")
    page.keyboard.press("Tab")
    expect(page).to_have_title(f"ET-{story} Neu – Etappe")
    epic = api.story(story)["epic_id"]
    page.evaluate(f"location.hash = '#/epic/{epic}'")
    expect(page).to_have_title("Epic – Etappe")
    page.evaluate(f"send('PATCH', 'epics/{epic}', {{ title: 'Umbau' }})")
    expect(page).to_have_title("Umbau – Etappe")


def test_titel_verraet_ohne_anmeldung_nichts(api, open_page):
    story = api.new_story(title="Geheim")
    page = open_page(f"story/{story}")
    expect(page).to_have_title(re.compile("Geheim"))
    page.context.clear_cookies()
    page.evaluate("load().catch(() => {})")
    page.wait_for_selector("input[autocomplete=username]")
    expect(page).to_have_title("Etappe")
    page.evaluate("location.hash = '#/backlog'")
    settle(page, 100)
    expect(page).to_have_title("Etappe")
    page.fill("input[autocomplete=username]", "eins")
    page.fill("input[type=password]", PASSWORD)
    page.keyboard.press("Enter")
    expect(page).to_have_title("Backlog – Etappe")
    page.evaluate("location.hash = '#/settings'")
    page.get_by_role("button", name="Abmelden").click()
    page.wait_for_selector("input[autocomplete=username]")
    expect(page).to_have_title("Etappe")
