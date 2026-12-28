import pytest
from conftest import PASSWORD, WIDE, iso
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}


def sprint(api, start=-5, end=8):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": iso(start), "end_date": iso(end)})


def by_title(api, title):
    return next(story for story in api.state()["stories"] if story["title"] == title)


def open_story(api, open_page, size=WIDE):
    """Öffnet die einzige Story und liefert die Seite samt Bereich, in dem ihre Details stehen."""
    page = open_page(f"epic/{api.state()['epics'][0]['id']}", size)
    page.locator("#main .issue .title").click()
    return page, page.locator("#aside" if size == WIDE else "dialog")


def writes(page):
    sent = []
    page.on("request", lambda request: sent.append(request.post_data_json) if request.method == "PATCH" else None)
    return sent


# Fehler am Feld

@pytest.mark.parametrize("size", [PHONE, WIDE], ids=["390", "1440"])
@pytest.mark.parametrize("wrong", ["150", "-1", "1.5", "e"])
def test_ungueltige_story_points_zeigen_den_fehler_am_feld(api, open_page, wrong, size):
    story = api.new_story(points=5)
    page, area = open_story(api, open_page, size)
    points = area.get_by_label("Story Points")
    sent = writes(page)
    points.focus()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.type(wrong)
    area.locator("textarea").nth(1).focus()
    expect(points).to_have_attribute("aria-invalid", "true")
    message = area.get_by_role("alert").filter(has_text="0 bis 100")
    expect(message).to_be_visible()
    assert points.get_attribute("aria-describedby") == message.get_attribute("id")
    page.evaluate("load()")
    page.wait_for_timeout(200)
    expect(points).to_have_attribute("aria-invalid", "true")
    assert sent == []
    points.fill("8")
    page.keyboard.press("Enter")
    expect(message).to_be_hidden()
    assert points.get_attribute("aria-invalid") is None
    page.wait_for_timeout(200)
    assert (sent, api.story(story)["points"]) == ([{"points": 8}], 8)


@pytest.mark.parametrize("value", [0, 100, None])
def test_grenzen_der_story_points(api, open_page, value):
    story = api.new_story(points=5)
    page, area = open_story(api, open_page)
    points = area.get_by_label("Story Points")
    points.fill("" if value is None else str(value))
    page.keyboard.press("Tab")
    page.wait_for_timeout(200)
    assert points.get_attribute("aria-invalid") is None
    assert api.story(story)["points"] == value


def test_ungueltiger_wert_beim_schliessen_wird_gemeldet(api, open_page):
    api.new_story(points=5)
    page, area = open_story(api, open_page, PHONE)
    area.get_by_label("Story Points").fill("150")
    page.get_by_role("button", name="Schließen").click()
    expect(page.locator("dialog")).to_have_count(0)
    expect(page.locator("#toast")).to_contain_text("Story Points nicht gespeichert")
    page.locator("#main .issue .title").click()
    expect(area.get_by_label("Story Points")).to_have_value("5")


@pytest.mark.parametrize(("typed", "message"), [
    ("05010202", "2000 bis 2100"), ("05012101", "2000 bis 2100"), ("05", "unvollständig")])
def test_ungueltiges_datum_zeigt_den_fehler_am_feld(api, open_page, typed, message):
    story = api.new_story()
    page, area = open_story(api, open_page)
    due = area.get_by_label("Fällig am")
    sent = writes(page)
    due.focus()
    page.keyboard.type(typed, delay=30)
    page.locator("#main .issue .title").focus()
    expect(area.get_by_role("alert").filter(has_text=message)).to_be_visible()
    expect(due).to_have_attribute("aria-invalid", "true")
    assert sent == []
    due.fill("2027-01-05")
    expect(area.get_by_role("alert").filter(has_text=message)).to_be_hidden()
    page.wait_for_timeout(200)
    assert api.story(story)["due_date"] == "2027-01-05"


@pytest.mark.parametrize("empty", ["", "   "])
def test_leerer_titel_kommt_zurueck(api, open_page, empty):
    story = api.new_story()
    api.call("POST", "subtasks", {"story_id": story, "title": "Schritt"})
    page, area = open_story(api, open_page)
    sent = writes(page)
    step = area.get_by_label("Unteraufgabe", exact=True)
    for field, old in ((area.get_by_label("Titel"), "Story"), (step, "Schritt")):
        field.fill(empty)
        area.locator("textarea").nth(1).focus()
        expect(field).to_have_value(old)
        expect(page.locator("#toast")).to_contain_text("Titel")
        page.evaluate("hideToast()")
    assert sent == []


def test_wert_ohne_server_springt_auf_den_gespeicherten_zurueck(api, open_page):
    """Auch wenn der Fokus im Feld bleibt: Was dasteht, ist gespeichert oder als falsch markiert."""
    api.new_story(points=5, due_date="2027-01-05")
    page, area = open_story(api, open_page)
    page.route("**/api/**", lambda route: route.abort())
    area.get_by_label("Story Points").fill("8")
    page.keyboard.press("Enter")
    expect(page.locator("#toast")).to_contain_text("nicht erreichbar")
    expect(area.get_by_label("Story Points")).to_have_value("5")
    area.get_by_label("Priorität").select_option(label="Dringend")
    expect(area.get_by_label("Priorität")).to_have_value("3")
    area.get_by_label("Fällig am").fill("2027-03-04")
    expect(area.get_by_label("Fällig am")).to_have_value("2027-01-05")


# Passwort

def test_neues_passwort_laesst_sich_anzeigen(api, open_page):
    page = open_page("settings")
    fresh = page.get_by_label("Neues Passwort")
    show = page.get_by_role("button", name="Passwort anzeigen")
    fresh.fill(PASSWORD + "-neu")
    assert (fresh.get_attribute("type"), show.get_attribute("aria-pressed")) == ("password", "false")
    show.click()
    assert (fresh.get_attribute("type"), show.get_attribute("aria-pressed")) == ("text", "true")
    assert (fresh.input_value(), fresh.get_attribute("autocomplete")) == (PASSWORD + "-neu", "new-password")
    page.get_by_label("Aktuelles Passwort").fill(PASSWORD)
    page.get_by_role("button", name="Passwort ändern").click()
    expect(page.locator("#toast")).to_contain_text("Passwort geändert")
    assert (fresh.get_attribute("type"), show.get_attribute("aria-pressed")) == ("password", "false")
    api.call("POST", "login", {"username": "eins", "password": PASSWORD + "-neu"})


def test_passwort_ist_beim_absenden_wieder_verdeckt(api, open_page):
    """Sonst merkt sich der Browser es als gewöhnliche Texteingabe. Nach einem Fehler bleibt es stehen."""
    page = open_page("settings")
    fresh = page.get_by_label("Neues Passwort")
    fresh.fill(PASSWORD + "-neu")
    page.get_by_role("button", name="Passwort anzeigen").click()
    page.get_by_label("Aktuelles Passwort").fill("falsch")
    page.get_by_role("button", name="Passwort ändern").click()
    expect(page.locator("#toast")).to_contain_text("stimmt nicht")
    assert (fresh.get_attribute("type"), fresh.input_value()) == ("password", PASSWORD + "-neu")
