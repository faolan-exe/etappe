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


# Fokus

def focused(page):
    """Wo der Fokus steht: Name des Elements und Titel des Eintrags, zu dem es gehört."""
    page.wait_for_timeout(250)
    return page.evaluate("""() => {
        const node = document.activeElement;
        const item = node.closest("li");
        const title = item?.querySelector(".title, .check + input, .check + span");
        const name = node.getAttribute("aria-label") || node.textContent || node.id || node.tagName;
        return [name, title && (title.tagName === "INPUT" ? title.value : title.textContent)];
    }""")


def stories(api, *titles, in_sprint=False, **fields):
    epic = (api.state()["epics"] or [api.call("POST", "epics", {"title": "E"})])[0]["id"]
    return [api.call("POST", "stories", {"epic_id": epic, "title": title, "in_sprint": in_sprint, **fields})["id"]
            for title in titles]


def test_fokus_folgt_der_karte_beim_pfeil(api, open_page):
    sprint(api)
    stories(api, "A", "B", in_sprint=True)
    page = open_page("sprint")
    page.get_by_role("button", name="A nach In Arbeit").focus()
    page.keyboard.press("Enter")
    assert focused(page) == ["A nach Fertig", "A"]
    page.keyboard.press("Enter")
    assert focused(page) == ["A", "A"]  # In der letzten Spalte gibt es keinen Pfeil mehr


def test_gehaltene_eingabetaste_schiebt_nur_einmal(api, open_page):
    """Weil der Fokus auf der Karte bleibt, würde die Tastenwiederholung sie sonst durch alle Spalten schicken."""
    sprint(api)
    stories(api, "A", in_sprint=True)
    page = open_page("sprint")
    page.get_by_role("button", name="A nach In Arbeit").focus()
    page.keyboard.down("Enter")
    for _ in range(5):
        page.wait_for_timeout(100)
        page.keyboard.down("Enter")
    page.keyboard.up("Enter")
    assert by_title(api, "A")["status"] == "doing"


def test_fokus_nach_dem_sprint_pfeil(api, open_page):
    sprint(api)
    stories(api, "A", "B")
    page = open_page("backlog")
    page.get_by_role("button", name="A in den Sprint").focus()
    page.keyboard.press("Enter")
    assert focused(page) == ["A aus dem Sprint nehmen", "A"]


def test_fokus_auf_dem_nachbarn_wenn_die_story_verschwindet(api, open_page):
    stories(api, "A", "B", "C")
    page = open_page("backlog")
    for title, neighbour in (("B", "C"), ("C", "A")):
        page.get_by_label(f"Status von {title}").focus()
        page.keyboard.press("Shift")
        page.get_by_label(f"Status von {title}").select_option(label="Fertig")
        assert focused(page)[1] == neighbour
    page.get_by_label("Status von A").focus()
    page.keyboard.press("Shift")
    page.get_by_label("Status von A").select_option(label="Fertig")
    assert focused(page)[0] != "BODY" and page.evaluate("document.activeElement !== document.body")


def test_fokus_nach_haken_und_papierkorb(api, open_page):
    story = api.new_story()
    for title in ("a", "b"):
        api.call("POST", "subtasks", {"story_id": story, "title": title})
    page = open_page(f"epic/{api.state()['epics'][0]['id']}")
    page.locator("#main").get_by_role("checkbox", name="a").focus()
    page.keyboard.press("Space")
    assert focused(page) == ["a", "a"]
    assert page.locator("#main").get_by_role("checkbox", name="a").get_attribute("aria-checked") == "true"
    page.locator("#main .issue .title").focus()
    page.keyboard.press("Enter")
    assert focused(page)[0] == "Story"
    area = page.locator("#aside")
    area.get_by_role("checkbox", name="b").focus()
    page.keyboard.press("Space")
    assert focused(page) == ["b", "b"]
    area.get_by_role("button", name="a löschen").focus()
    page.keyboard.press("Enter")
    # Im Titel des Nachbarn, nicht auf dessen Papierkorb: Ein zweites Enter soll nichts löschen
    assert focused(page) == ["Unteraufgabe", "b"]
    page.keyboard.press("Enter")
    area.get_by_role("button", name="b löschen").focus()
    page.keyboard.press("Enter")
    assert focused(page)[0] == "Neue Unteraufgabe"
    assert api.state()["subtasks"] == []


def test_fokus_nach_rueckgaengig(api, open_page):
    sprint(api)
    stories(api, "A", "B", in_sprint=True)
    page = open_page("sprint")
    page.get_by_role("button", name="A nach In Arbeit").focus()
    page.keyboard.press("Enter")
    page.locator("#toast button").focus()
    page.keyboard.press("Enter")
    assert focused(page) == ["A nach In Arbeit", "A"]


@pytest.mark.parametrize("size", [PHONE, WIDE], ids=["390", "1440"])
def test_fokus_nach_dem_schliessen_der_story(api, open_page, size):
    stories(api, "A", "B")
    page = open_page(f"epic/{api.state()['epics'][0]['id']}", size)
    page.locator("#main .title", has_text="B").focus()
    page.keyboard.press("Enter")
    area = page.locator("#aside" if size == WIDE else "dialog")
    area.locator("textarea").nth(1).fill("Text")
    page.keyboard.press("Escape")
    if size == WIDE:
        page.keyboard.press("Escape")
        area.get_by_label("Priorität").wait_for(state="detached")
    expect(page.locator("dialog")).to_have_count(0)
    assert focused(page) == ["B", "B"]


def test_fokus_nach_story_loeschen(api, open_page):
    stories(api, "A", "B", "C")
    page = open_page(f"epic/{api.state()['epics'][0]['id']}")
    page.locator("#main .title", has_text="B").focus()
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Story löschen").focus()
    page.keyboard.press("Enter")
    page.locator("dialog .danger").focus()
    page.keyboard.press("Enter")
    expect(page.locator("dialog")).to_have_count(0)
    assert focused(page) == ["C", "C"]


def test_fokus_nach_dialogen(api, open_page):
    sprint(api)
    stories(api, "A", in_sprint=True)
    page = open_page("sprint")
    page.get_by_role("button", name="Spalte", exact=True).focus()
    page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    assert focused(page)[0] == "Spalte"
    page.get_by_role("button", name="Sprint bearbeiten").focus()
    page.keyboard.press("Enter")
    page.get_by_label("Ziel").fill("Neues Ziel")
    page.get_by_role("button", name="Speichern").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#main .goal")).to_have_text("Neues Ziel")
    assert focused(page)[0] == "Sprint bearbeiten"


def test_fokus_nach_schnelleingabe_und_filter(api, open_page):
    sprint(api)
    stories(api, "A", in_sprint=True)
    page = open_page("sprint")
    page.locator(".quick-open").first.focus()
    page.keyboard.press("Enter")
    assert focused(page)[0] == "Titel der neuen Story"
    page.keyboard.press("Escape")
    assert focused(page)[0] == "Story"
    page.fill("#filter-text", "xyz")
    page.get_by_role("button", name="Filter zurücksetzen").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#filter-text")).to_be_focused()


def test_fokus_beim_wechsel_der_ansicht(api, open_page):
    stories(api, "A")
    page = open_page()
    page.locator("#nav a", has_text="Backlog").focus()
    page.keyboard.press("Enter")
    assert focused(page)[0] == "Backlog"
    page.keyboard.press("1")
    page.locator(".card.epic .title").focus()
    page.keyboard.press("Enter")
    page.wait_for_selector("#quick-story")
    assert page.evaluate("document.activeElement.tagName") == "H1"


def test_maus_laesst_den_fokus_in_ruhe(api, open_page):
    sprint(api)
    stories(api, "A", "B", in_sprint=True)
    page = open_page("sprint")
    page.get_by_role("button", name="A nach In Arbeit").click()
    page.wait_for_timeout(200)
    assert page.evaluate("document.activeElement === document.body")
    page.locator(".card .title", has_text="B").click()
    page.wait_for_timeout(200)
    assert page.evaluate("document.querySelectorAll(':focus-visible').length") == 0


def test_unteraufgaben_werden_neben_dem_fokus_aktuell(api, open_page):
    """Steht der Fokus in einem Titel, bleiben Eingabe und Cursor, die übrigen Zeilen ziehen nach."""
    story = api.new_story()
    a, b, c = (api.call("POST", "subtasks", {"story_id": story, "title": title})["id"] for title in "abc")
    page, area = open_story(api, open_page)
    field = area.get_by_label("Unteraufgabe", exact=True).nth(1)
    field.fill("b, noch nicht fertig")
    field.evaluate("node => { node.setSelectionRange(3, 3); node.mark = 1; }")
    api.call("DELETE", f"subtasks/{a}")
    api.call("PATCH", f"subtasks/{b}", {"done": True})
    api.call("POST", "subtasks", {"story_id": story, "title": "d"})
    api.call("POST", "order", {"kind": "subtasks", "ids": [c, b]})
    page.evaluate("load()")
    rows = area.locator(".subs li")
    expect(rows).to_have_count(3)
    assert [rows.nth(at).locator("input").input_value() for at in range(3)] == ["c", "b, noch nicht fertig", "d"]
    expect(rows.nth(1).get_by_role("checkbox")).to_have_attribute("aria-checked", "true")
    assert page.evaluate("[document.activeElement.mark, document.activeElement.selectionStart]") == [1, 3]
    page.keyboard.press("Tab")
    page.wait_for_timeout(200)
    assert "b, noch nicht fertig" in [sub["title"] for sub in api.state()["subtasks"]]


def test_geloeschte_unteraufgabe_bleibt_nicht_unter_dem_fokus_stehen(api, open_page):
    story = api.new_story()
    a, b = (api.call("POST", "subtasks", {"story_id": story, "title": title})["id"] for title in "ab")
    page, area = open_story(api, open_page)
    area.get_by_label("Unteraufgabe", exact=True).first.click()
    page.keyboard.press("End")
    api.call("DELETE", f"subtasks/{a}")
    page.evaluate("load()")
    expect(area.locator(".subs li")).to_have_count(1)
    assert focused(page) == ["Unteraufgabe", "b"]
