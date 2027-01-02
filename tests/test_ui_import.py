"""Der Weg durch die Oberfläche: Datei wählen, Rückfrage, ersetzen. Die Regeln zur Datei prüft test_import.py."""
import json

import pytest
from conftest import settle
from playwright.sync_api import expect
from test_import import content, export, sample, story

import db

QUESTION = "Alles ersetzen?"
PHONE = {"width": 390, "height": 844}


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    return tmp_path / "backups"


def choose(page, data):
    """Wählt über den Knopf eine Datei aus. Immer mit demselben Namen, wie beim erneuten Versuch."""
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Daten importieren").click()
    chooser.value.set_files({"name": "etappe.json", "mimeType": "application/json", "buffer": raw})


def question(page):
    return page.get_by_role("dialog", name=QUESTION)


def confirm(page):
    question(page).get_by_role("button", name="Alles ersetzen").click()


def imports(page):
    sent = []
    page.on("request", lambda request: sent.append(request.url) if request.url.endswith("/api/import") else None)
    return sent


@pytest.mark.parametrize("size", [PHONE, None], ids=["390", "1440"])
def test_importieren(api, open_page, folder, size):
    api.new_story(title="Vorher")
    page = open_page("settings", **({"size": size} if size else {}))
    choose(page, sample())
    expect(question(page).locator("form p")).to_have_text(
        "Die Datei vom 20. Jan. 2026 enthält 1 Epic, 2 Stories und 2 Sprints. Sie ersetzt alle deine Epics, Stories, "
        "Unteraufgaben, Sprints und Spalten. Vorher legt der Server ein Backup an.")
    assert api.state()["stories"][0]["title"] == "Vorher"
    confirm(page)
    expect(page.locator("#toast")).to_have_text("Daten importiert")
    expect(page.locator("dialog")).to_have_count(0)
    assert content(export(api)) == content(sample())
    assert len(list(folder.iterdir())) == 1
    page.goto(page.url.replace("settings", "story/1"))
    expect(page.get_by_label("Titel", exact=True)).to_have_value("Story")


def test_eigener_export_geht_wieder_hinein(api, open_page, tmp_path):
    api.new_story(title="Hin und zurück")
    page = open_page("settings")
    with page.expect_download() as download:
        page.get_by_role("link", name="Daten exportieren").click()
    before = export(api)
    api.new_story(title="Später")
    choose(page, download.value.path().read_bytes())
    confirm(page)
    expect(page.locator("#toast")).to_have_text("Daten importiert")
    assert content(export(api)) == content(before)


@pytest.mark.parametrize("how", ["Abbrechen", "Schließen", "Escape"])
def test_abbrechen_aendert_nichts(api, open_page, folder, how):
    api.new_story()
    before = api.state()
    page = open_page("settings")
    sent = imports(page)
    for _ in range(2):  # dieselbe Datei lässt sich danach wieder wählen
        choose(page, sample())
        expect(question(page)).to_be_visible()
        if how == "Escape":
            page.keyboard.press("Escape")
        else:
            question(page).get_by_role("button", name=how).click()
        expect(page.locator("dialog")).to_have_count(0)
    settle(page, 0)
    assert (sent, api.state(), folder.exists()) == ([], before, False)


@pytest.mark.parametrize(("data", "message"), [
    (b"{", "beschädigt oder kein JSON"), (b"", "beschädigt oder kein JSON"), (b"\x89PNG", "beschädigt oder kein JSON"),
    (b"null", "keine Exportdatei"), (b"[]", "keine Exportdatei"), ({"version": 2}, "keine Exportdatei"),
    ({**sample(), "stories": {}}, "keine Exportdatei"), ({**sample(), "exported": "gestern"}, "keine Exportdatei"),
    (b" " * (16 * 1024 * 1024 + 1), "zu groß. Höchstens 16 MB."),
])
def test_kaputte_datei_faellt_im_browser_auf(api, open_page, data, message):
    page = open_page("settings")
    sent = imports(page)
    choose(page, data)
    expect(page.locator("#toast")).to_contain_text(message)
    expect(page.locator("dialog")).to_have_count(0)
    assert sent == []
    choose(page, sample())
    expect(question(page)).to_be_visible()


def test_abgelehnte_datei_noch_einmal_waehlen(api, open_page):
    api.new_story()
    before = api.state()
    page = open_page("settings")
    bad = sample()
    bad["stories"][0]["title"] = ""
    choose(page, bad)
    confirm(page)
    expect(page.locator("#toast")).to_contain_text("Story 1 (title): Bitte gib einen Titel ein.")
    assert api.state() == before
    question(page).get_by_role("button", name="Abbrechen").click()
    choose(page, sample())
    confirm(page)
    expect(page.locator("#toast")).to_have_text("Daten importiert")
    assert content(export(api)) == content(sample())


def test_proxy_lehnt_die_groesse_ab(api, open_page):
    page = open_page("settings")
    page.route("**/api/import", lambda route: route.fulfill(status=413, content_type="text/html", body="<h1>413</h1>"))
    choose(page, sample())
    confirm(page)
    expect(page.locator("#toast")).to_contain_text("zu groß für den Server oder den Proxy davor")


def test_neue_nummern_werden_gemeldet(api, other, open_page):
    taken = other.new_story()
    page = open_page("settings")
    data = {**sample(), "subtasks": [], "stories": [story(taken), story(taken + 50)]}
    choose(page, data)
    confirm(page)
    expect(page.locator("#toast")).to_have_text("Daten importiert. 1 Story hat eine neue ET-Nummer")


def test_nichts_gemerktes_zeigt_auf_alte_ids(api, open_page):
    """Die Datei bringt dieselben IDs mit anderem Inhalt. Was vorher offen oder getippt war, gilt nicht mehr."""
    story_id = api.new_story(title="Alt")
    epic = api.state()["epics"][0]["id"]
    page = open_page("backlog")
    group = page.locator("details.group", has_text="Epic")
    group.locator("summary").click()
    expect(group).not_to_have_attribute("open", "")
    page.evaluate(f"filters.epic = '{epic}'; filters.text = 'Alt'; lastEpic = {epic}; render()")
    page.evaluate("location.hash = '#/settings'")
    expect(page.get_by_role("heading", name="Einstellungen")).to_be_visible()
    page.evaluate(f"openStory({story_id})")
    page.route("**/api/stories/*", lambda route: route.abort())
    notes = page.locator("#aside textarea").nth(1)
    notes.fill("Nie gespeichert")
    page.locator("#main h1").click()
    expect(page.locator("#aside .unsaved")).to_contain_text("nicht erreichbar")
    page.locator("#aside").get_by_label("Neue Unteraufgabe").fill("Angefangen")
    data = {**sample(), "subtasks": [], "sprints": []}
    data["stories"] = [story(story_id, epic_id=epic, title="Aus der Datei")]
    data["epics"][0]["id"] = epic
    choose(page, data)
    expect(question(page)).to_contain_text("Dein ungespeicherter Text geht dabei verloren.")
    confirm(page)
    expect(page.locator("#toast")).to_have_text("Daten importiert")
    expect(page.locator(".unsaved")).to_have_count(0)
    expect(page.locator("#aside .detail")).to_have_count(0)
    assert page.evaluate("[drafts.size, detail, lastEpic, openGroups.size, filtering(), owner]") == [
        0, None, None, 0, False, "eins"]
    page.unroute("**/api/stories/*")
    page.evaluate("location.hash = '#/backlog'")
    expect(page.locator("#main .issue .title", has_text="Aus der Datei")).to_be_visible()
    page.locator("#main .issue .title", has_text="Aus der Datei").click()
    expect(page.locator("#aside textarea").nth(1)).to_have_value("")
    settle(page, 200)
    assert api.story(story_id)["notes"] == ""


def test_fehler_behaelt_ungespeicherten_text(api, open_page):
    story_id = api.new_story()
    page = open_page("settings")
    page.evaluate(f"openStory({story_id})")
    page.locator("#aside").get_by_label("Neue Unteraufgabe").fill("Angefangen")
    page.route("**/api/import", lambda route: route.abort())
    choose(page, sample())
    confirm(page)
    expect(page.locator("#toast")).to_contain_text("nicht erreichbar")
    question(page).get_by_role("button", name="Abbrechen").click()
    expect(page.locator("#aside").get_by_label("Neue Unteraufgabe")).to_have_value("Angefangen")
    assert page.evaluate("drafts.size") == 1
