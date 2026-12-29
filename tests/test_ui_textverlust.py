from conftest import PASSWORD, WIDE
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}
TEXT = "Eine halbe Stunde getippt"


def open_story(api, open_page, size=WIDE):
    """Öffnet die einzige Story und liefert die Seite samt Bereich, in dem ihre Details stehen."""
    page = open_page(f"epic/{api.state()['epics'][0]['id']}", size)
    page.locator("#main .issue .title").click()
    return page, page.locator("#aside" if size == WIDE else "dialog")


def login(page, name):
    page.fill("input[autocomplete=username]", name)
    page.fill("input[type=password]", PASSWORD)
    page.keyboard.press("Enter")
    page.wait_for_selector("#main h1")


def fill_new_story(api, open_page):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    page.keyboard.press("c")
    page.locator("dialog input").first.fill("Lange überlegt")
    return page


# Dialoge

def test_klick_neben_den_dialog_verwirft_keine_eingaben(api, open_page):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    page.keyboard.press("c")
    page.locator("dialog input").first.fill("Lange überlegt")
    page.locator("dialog textarea").fill("Viele Notizen")
    page.mouse.click(20, 500)
    page.wait_for_timeout(200)
    offen = page.locator("dialog").count()
    if not offen:
        page.keyboard.press("c")
        assert page.locator("dialog input").first.input_value() == "Lange überlegt"


def test_esc_fragt_bei_eingaben_nach(api, open_page):
    page = fill_new_story(api, open_page)
    form = page.get_by_role("dialog", name="Neue Story")
    question = page.get_by_role("dialog", name="Eingaben verwerfen?")
    for _ in range(3):
        page.keyboard.press("Escape")
        expect(question).to_be_visible()
        page.keyboard.press("Escape")
        expect(question).to_have_count(0)
        assert form.locator("input").first.input_value() == "Lange überlegt"
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Weiter bearbeiten").click()
    expect(form).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Verwerfen").click()
    expect(page.locator("dialog")).to_have_count(0)


def test_erzwungenes_schliessen_verliert_keine_eingaben(api, open_page):
    """Die Zurück-Geste schließt einen Dialog beim zweiten Mal, ohne dass die Seite es verhindern kann."""
    page = fill_new_story(api, open_page)
    page.locator("dialog").evaluate("""node => {
        node.dispatchEvent(new Event("cancel", { cancelable: false }));
        node.close();
    }""")
    expect(page.get_by_role("dialog", name="Eingaben verwerfen?")).to_be_visible()
    page.get_by_role("button", name="Weiter bearbeiten").click()
    assert page.locator("dialog input").first.input_value() == "Lange überlegt"


def test_unveraenderter_dialog_schliesst_sofort(api, open_page):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    page.keyboard.press("c")
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_have_count(0)
    page.keyboard.press("c")
    page.mouse.click(20, 500)
    expect(page.locator("dialog")).to_have_count(0)
    page.keyboard.press("c")
    page.locator("dialog input").first.fill("Doch nicht")
    page.locator("dialog input").first.fill("")
    page.get_by_role("button", name="Schließen").click()
    expect(page.locator("dialog")).to_have_count(0)


def test_nach_dem_anlegen_ist_der_dialog_wieder_unveraendert(api, open_page):
    page = fill_new_story(api, open_page)
    page.get_by_label("Danach gleich die nächste anlegen").check()
    page.get_by_role("button", name="Story anlegen").click()
    expect(page.locator("dialog input").first).to_have_value("")
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_have_count(0)


def test_text_markieren_ueber_den_rand_schliesst_nicht(api, open_page):
    page = open_page()
    page.get_by_role("button", name="Tastenkürzel").click()
    box = page.locator("dialog").bounding_box()
    # Beginn im Text und Beginn im Innenabstand, wo der Dialog selbst das Ziel ist
    for x, y in ((box["x"] + 60, box["y"] + 30), (box["x"] + 5, box["y"] + 100)):
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(20, 500, steps=4)
        page.mouse.up()
        page.wait_for_timeout(100)
        assert page.locator("dialog").count() == 1


# Server weg

def test_beschreibung_bleibt_nach_serverfehler_stehen(api, open_page):
    api.new_story()
    page, aside = open_story(api, open_page)
    page.route("**/api/stories/*", lambda route: route.abort())
    notes = aside.locator("textarea").nth(1)
    notes.fill(TEXT)
    page.locator("#main h1").click()
    expect(page.locator("#toast")).to_contain_text("nicht erreichbar")
    assert notes.input_value() == TEXT


def test_dialog_schliessen_ohne_server_verliert_nichts(api, open_page):
    api.new_story()
    page, dialog = open_story(api, open_page, PHONE)
    page.route("**/api/stories/*", lambda route: route.abort())
    dialog.locator("textarea").nth(1).fill(TEXT)
    page.get_by_role("button", name="Schließen").click()
    page.wait_for_timeout(400)
    if not page.locator("dialog").count():
        page.locator("#main .issue .title").click()
    assert page.locator("dialog textarea").nth(1).input_value() == TEXT


def test_fremde_antwort_verwirft_nichts(api, open_page):
    """Ein vorgeschaltetes Portal antwortet mit 200 und einer HTML-Seite."""
    api.new_story()
    page, aside = open_story(api, open_page)
    page.route("**/api/**", lambda route: route.fulfill(status=200, content_type="text/html", body="<h1>Portal</h1>"))
    aside.locator("textarea").nth(1).fill(TEXT)
    page.locator("#main h1").click()
    expect(aside.locator(".unsaved")).to_contain_text("nicht erreichbar")
    assert aside.locator("textarea").nth(1).input_value() == TEXT


def test_erneut_versuchen_speichert(api, open_page):
    story = api.new_story()
    page, aside = open_story(api, open_page)
    page.route("**/api/**", lambda route: route.abort())
    aside.locator("textarea").nth(1).fill(TEXT)
    page.locator("#main h1").click()
    note = aside.locator(".unsaved")
    expect(note).to_contain_text("Beschreibung nicht gespeichert")
    page.unroute("**/api/**")
    note.get_by_role("button", name="Erneut versuchen").click()
    expect(note).to_be_hidden()
    assert api.story(story)["notes"] == TEXT


def test_andere_story_oeffnen_vermischt_nichts(api, open_page):
    first = api.new_story()
    epic = api.state()["epics"][0]["id"]
    second = api.call("POST", "stories", {"epic_id": epic, "title": "Zweite"})["id"]
    page = open_page(f"epic/{epic}")
    page.locator("#main .issue .title", has_text="Story").click()
    page.route("**/api/**", lambda route: route.abort())
    notes = page.locator("#aside textarea").nth(1)
    notes.fill(TEXT)
    page.locator("#aside").get_by_label("Neue Unteraufgabe").fill("Noch nicht abgeschickt")
    page.locator("#main .issue .title", has_text="Zweite").click()
    assert notes.input_value() == ""
    page.keyboard.press("3")
    expect(page.locator("#main .unsaved")).to_contain_text(f"ET-{first} enthält ungespeicherten Text")
    page.unroute("**/api/**")
    page.locator("#main .unsaved").get_by_role("button", name="Öffnen").click()
    assert notes.input_value() == TEXT
    assert page.locator("#aside").get_by_label("Neue Unteraufgabe").input_value() == "Noch nicht abgeschickt"
    page.locator("#aside .unsaved").get_by_role("button", name="Erneut versuchen").click()
    expect(page.locator("#aside .unsaved")).to_be_hidden()
    assert (api.story(first)["notes"], api.story(second)["notes"]) == (TEXT, "")


def test_unteraufgabe_bleibt_nach_serverfehler_stehen(api, open_page):
    story = api.new_story()
    api.call("POST", "subtasks", {"story_id": story, "title": "alt"})
    page, aside = open_story(api, open_page)
    page.route("**/api/**", lambda route: route.abort())
    name = aside.get_by_label("Unteraufgabe", exact=True)
    name.fill("Neu benannt")
    page.locator("#main h1").click()
    expect(aside.locator(".unsaved")).to_contain_text("Unteraufgabe nicht gespeichert")
    assert name.input_value() == "Neu benannt"


def test_schnelleingabe_ueberlebt_fehler_und_ansichtswechsel(api, open_page):
    api.new_story()
    page = open_page(f"epic/{api.state()['epics'][0]['id']}")
    held = []
    page.route("**/api/stories", lambda route: held.append(route))
    page.fill("#quick-story", "Erste")
    page.keyboard.press("Enter")
    page.fill("#quick-story", "Zweite")
    page.wait_for_timeout(100)
    held[0].abort()
    note = page.locator("#main .unsaved")
    expect(note).to_contain_text("„Erste“ nicht gespeichert")
    page.locator("#nav a", has_text="Backlog").click()
    page.go_back()
    assert page.input_value("#quick-story") == "Zweite"
    page.unroute("**/api/stories")
    note.get_by_role("button", name="Erneut versuchen").click()
    expect(note).to_have_count(0)
    assert [story["title"] for story in api.state()["stories"]] == ["Story", "Erste"]


def test_geloeschte_story_gibt_den_text_noch_her(api, open_page):
    story = api.new_story()
    page, aside = open_story(api, open_page)
    aside.locator("textarea").nth(1).fill(TEXT)
    api.call("DELETE", f"stories/{story}")
    sent = []
    page.on("request", lambda request: sent.append(request.method) if request.method == "PATCH" else None)
    page.locator("#main h1").click()
    note = page.locator("#main .unsaved")
    expect(note).to_contain_text("inzwischen gelöscht")
    expect(note).to_contain_text(TEXT)
    page.wait_for_timeout(300)
    assert sent == ["PATCH"]
    note.get_by_role("button", name="Text verwerfen").click()
    expect(note).to_have_count(0)


def test_abgelehnter_text_wird_nicht_endlos_wiederholt(api, open_page):
    api.new_story()
    page, aside = open_story(api, open_page)
    sent = []

    def refuse(route):
        sent.append(1)
        route.fulfill(status=400, json={"error": "Abgelehnt."})

    page.route("**/api/stories/*", refuse)
    aside.locator("textarea").nth(1).fill(TEXT)
    page.locator("#main h1").click()
    expect(aside.locator(".unsaved")).to_contain_text("Abgelehnt.")
    page.keyboard.press("Escape")
    expect(page.locator("#main .unsaved")).to_be_visible()
    page.wait_for_timeout(200)
    assert len(sent) == 1


def test_aenderung_aus_anderem_tab_wird_nicht_unbemerkt_ueberschrieben(api, open_page):
    story = api.new_story(notes="alt")
    page, aside = open_story(api, open_page)
    page.route("**/api/**", lambda route: route.abort())
    notes = aside.locator("textarea").nth(1)
    notes.fill(TEXT)
    page.locator("#main h1").click()
    note = aside.locator(".unsaved")
    expect(note).to_contain_text("nicht erreichbar")
    api.call("PATCH", f"stories/{story}", {"notes": "Von anderswo"})
    page.unroute("**/api/**")
    note.get_by_role("button", name="Erneut versuchen").click()
    expect(note).to_contain_text("Von anderswo")
    assert api.story(story)["notes"] == "Von anderswo"
    assert notes.input_value() == TEXT
    note.get_by_role("button", name="Meinen Text speichern").click()
    expect(note).to_be_hidden()
    assert api.story(story)["notes"] == TEXT


# Reihenfolge der Antworten

def test_alte_antwort_ueberschreibt_keine_neuere(api, open_page):
    api.new_story()
    page = open_page(f"epic/{api.state()['epics'][0]['id']}")
    held = []

    def hold(route):
        held.append((route, route.fetch()))

    page.route("**/api/state", hold)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(300)
    page.locator("#main select.lozenge").last.select_option(label="Fertig")
    page.wait_for_timeout(300)
    route, response = held[0]
    route.fulfill(response=response)
    page.wait_for_timeout(300)
    assert api.state()["stories"][0]["status"] == "done"
    assert page.locator("#main select.lozenge").last.evaluate("n => n.selectedOptions[0].text") == "Fertig"


def test_fehlgeschlagenes_laden_blockiert_das_speichern_nicht(api, open_page):
    api.new_story()
    page = open_page(f"epic/{api.state()['epics'][0]['id']}")
    held = []
    page.route("**/api/state", lambda route: held.append(route))
    for end in (lambda route: route.abort(), lambda route: route.fulfill(status=500, json={}), None):
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        page.wait_for_timeout(100)
        if end:
            end(held.pop())
        column = "In Arbeit" if end else "Fertig"
        with page.expect_response("**/api/stories/*"):
            page.locator("#main select.lozenge").last.select_option(label=column)
    page.wait_for_timeout(200)
    assert api.state()["stories"][0]["status"] == "done"


# Wechsel der Ansicht bei offener Story in der Leiste

def story_after_backlog(api, open_page):
    """Kommt vom Backlog ins Epic, damit Browser-Zurück den Cursor im Feld der offenen Story lässt."""
    page = open_page("backlog")
    page.locator("#nav .nav-epics a").first.click()
    page.locator("#main .issue .title").click()
    return page, page.locator("#aside")


def test_ansichtswechsel_speichert_angefangene_eingaben(api, open_page):
    story = api.new_story(points=5)
    for label, value in (("Beschreibung", TEXT), ("Titel", "Neuer Titel"), ("Story Points", "8")):
        page, aside = story_after_backlog(api, open_page)
        aside.get_by_label(label).focus()
        page.keyboard.press("ControlOrMeta+a")
        page.keyboard.type(value)
        with page.expect_response("**/api/stories/*") as answer:
            page.go_back()
        assert answer.value.ok
        expect(page.locator("#main h1")).to_have_text("Backlog")
        expect(aside.locator(".detail")).to_have_count(0)
        expect(page.locator("#main .unsaved")).to_have_count(0)
    saved = api.story(story)
    assert (saved["notes"], saved["title"], saved["points"]) == (TEXT, "Neuer Titel", 8)


def test_ansichtswechsel_ohne_server_verliert_nichts(api, open_page):
    story = api.new_story()
    page, aside = story_after_backlog(api, open_page)
    page.route("**/api/**", lambda route: route.abort())
    aside.locator("textarea").nth(1).fill(TEXT)
    page.go_back()
    note = page.locator("#main .unsaved")
    expect(note).to_contain_text(f"ET-{story} enthält ungespeicherten Text")
    page.unroute("**/api/**")
    note.get_by_role("button", name="Öffnen").click()
    assert aside.locator("textarea").nth(1).input_value() == TEXT


def test_ansichtswechsel_meldet_ungueltige_werte(api, open_page):
    story = api.new_story(points=5)
    page, aside = story_after_backlog(api, open_page)
    aside.get_by_label("Story Points").fill("150")
    page.go_back()
    expect(aside.locator(".detail")).to_have_count(0)
    expect(page.locator("#toast")).to_contain_text("Story Points nicht gespeichert. Nur ganze Zahlen von 0 bis 100.")
    assert api.story(story)["points"] == 5


# Sitzung

def test_session_abgelaufen_text_bleibt(api, open_page):
    api.new_story()
    page, aside = open_story(api, open_page)
    page.context.clear_cookies()
    aside.locator("textarea").nth(1).fill(TEXT)
    page.locator("#main h1").click()
    page.wait_for_selector("input[autocomplete=username]")
    login(page, "eins")
    page.wait_for_timeout(300)
    if not page.locator("#aside textarea").count():
        page.locator("#main .issue .title").click()
    assert page.locator("#aside textarea").nth(1).input_value() == TEXT


def test_session_abgelaufen_formular_kommt_wieder(api, open_page):
    page = fill_new_story(api, open_page)
    page.context.clear_cookies()
    page.get_by_role("button", name="Story anlegen").click()
    page.wait_for_selector("input[autocomplete=username]")
    assert page.locator("dialog").count() == 0
    login(page, "eins")
    assert page.locator("dialog input").first.input_value() == "Lange überlegt"
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Weiter bearbeiten").click()
    page.get_by_role("button", name="Story anlegen").click()
    expect(page.locator("dialog")).to_have_count(0)
    assert [story["title"] for story in api.state()["stories"]] == ["Lange überlegt"]


def test_anderer_benutzer_sieht_und_sendet_den_text_nie(api, other, open_page):
    story = api.new_story()
    other.new_story()
    page, aside = open_story(api, open_page)
    page.locator("#main .head h1").click()
    page.fill("#quick-story", "Geheime Story")
    page.context.clear_cookies()
    aside.locator("textarea").nth(1).fill(TEXT)
    page.keyboard.press("Tab")
    page.wait_for_selector("input[autocomplete=username]")
    sent = []
    page.on("request", lambda request: sent.append(request.method) if request.method != "GET" else None)
    login(page, "zwei")
    page.goto(page.url.split("#")[0] + f"#/epic/{other.state()['epics'][0]['id']}")
    page.locator("#main .issue .title").click()
    page.wait_for_timeout(300)
    assert sent == ["POST"]  # nur die Anmeldung
    everything = page.evaluate("""document.body.innerText
        + [...document.querySelectorAll("input, textarea")].map((node) => node.value).join()""")
    assert TEXT not in everything and "Geheime Story" not in everything
    assert page.evaluate("[drafts.size, parked.length, reopen]") == [0, 0, None]
    assert api.story(story)["notes"] == ""


def test_anderer_benutzer_bekommt_kein_fremdes_formular(api, other, open_page):
    page = fill_new_story(api, open_page)
    page.context.clear_cookies()
    page.get_by_role("button", name="Story anlegen").click()
    page.wait_for_selector("input[autocomplete=username]")
    login(page, "zwei")
    page.wait_for_timeout(200)
    assert page.locator("dialog").count() == 0
    assert other.state()["stories"] == []


def test_abmelden_verwirft_gemerkten_text(api, open_page):
    story = api.new_story()
    page, aside = open_story(api, open_page)
    page.route("**/api/stories/*", lambda route: route.abort())
    aside.locator("textarea").nth(1).fill(TEXT)
    page.locator("#main h1").click()
    expect(aside.locator(".unsaved")).to_be_visible()
    page.keyboard.press("4")
    page.get_by_role("button", name="Abmelden").click()
    page.wait_for_selector("input[autocomplete=username]")
    page.unroute("**/api/stories/*")
    login(page, "eins")
    page.wait_for_timeout(200)
    assert page.locator(".unsaved").count() == 0
    assert api.story(story)["notes"] == ""
