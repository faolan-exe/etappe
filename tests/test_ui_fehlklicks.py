import pytest
from conftest import PASSWORD, WIDE, iso, settle, sql
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}


def sprint(api, start=-5, end=8):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": iso(start), "end_date": iso(end)})


def by_title(api, title):
    return next(story for story in api.state()["stories"] if story["title"] == title)


def board(api, *titles, **fields):
    sprint(api)
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    return [api.call("POST", "stories", {"epic_id": epic, "title": title, "in_sprint": True, **fields})["id"]
            for title in titles]


def with_subs(api, *titles):
    story = api.new_story()
    for title in titles:
        api.call("POST", "subtasks", {"story_id": story, "title": title})
    return story


def open_story(api, open_page, size=WIDE):
    page = open_page(f"epic/{api.state()['epics'][0]['id']}", size)
    page.locator("#main .issue .title").click()
    return page


def slow(page, path, seconds=0.5):
    """Antwortet erst nach der Wartezeit und zählt die Anfragen."""
    sent = []

    def handle(route):
        sent.append(route.request.method)
        page.wait_for_timeout(seconds * 1000)
        route.continue_()

    page.route(path, handle)
    return sent


def cards(page, column=0):
    return page.locator(".board .col").nth(column).locator(".card .title").all_inner_texts()


def subs(api):
    return [(sub["title"], sub["done"]) for sub in api.state()["subtasks"]]


undo = "#toast button"

# Doppelklick


def test_doppelklick_auf_anlegen_erzeugt_nur_eine_story(api, open_page):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    page.keyboard.press("c")
    page.locator("dialog input").first.fill("Einmal")
    page.get_by_role("button", name="Story anlegen").dblclick()
    page.wait_for_timeout(500)
    assert [story["title"] for story in api.state()["stories"]] == ["Einmal"]


def test_doppelklick_auf_epic_anlegen_erzeugt_nur_ein_epic(api, open_page):
    page = open_page()
    page.get_by_role("button", name="Erstes Epic anlegen").click()
    page.locator("dialog input").first.fill("Einmal")
    page.locator("dialog").get_by_role("button", name="Epic anlegen").dblclick()
    page.wait_for_timeout(500)
    assert len(api.state()["epics"]) == 1


def test_doppelklick_auf_pfeil_verschiebt_nur_diese_karte(api, open_page):
    sprint(api)
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    for title in ("A", "B", "C"):
        api.call("POST", "stories", {"epic_id": epic, "title": title, "in_sprint": True})
    page = open_page("sprint")
    page.get_by_role("button", name="A nach In Arbeit").dblclick(delay=20)
    page.wait_for_timeout(600)
    assert by_title(api, "B")["status"] == "todo"


def test_doppelklick_auf_papierkorb_loescht_nur_eine_unteraufgabe(api, open_page):
    story = api.new_story()
    for title in ("a", "b", "c"):
        api.call("POST", "subtasks", {"story_id": story, "title": title})
    page = open_page("epic/1")
    page.goto(page.url.split("#")[0] + f"#/epic/{api.state()['epics'][0]['id']}")
    page.locator("#main .issue .title").click()
    page.get_by_role("button", name="a löschen").dblclick(delay=20)
    page.wait_for_timeout(600)
    assert [sub["title"] for sub in api.state()["subtasks"]] == ["b", "c"]


def test_rueckgaengig_ist_im_story_dialog_bedienbar(api, open_page):
    story = api.new_story()
    page = open_page("epic/0", PHONE)
    page.goto(page.url.split("#")[0] + f"#/epic/{api.state()['epics'][0]['id']}")
    page.locator("#main .issue .title").click()
    page.locator("dialog select.lozenge").select_option(label="In Arbeit")
    button = page.locator("#toast button")
    expect(button).to_be_visible()
    box = button.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    settle(page, 400)
    assert api.story(story)["status"] == "todo"


def test_doppelklick_auf_sprint_pfeil_nimmt_nur_eine_story(api, open_page):
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    sprint(api)
    for title in "ABC":
        api.call("POST", "stories", {"epic_id": epic, "title": title})
    page = open_page("backlog")
    page.get_by_role("button", name="A in den Sprint").dblclick(delay=20)
    page.wait_for_timeout(500)
    assert [story["title"] for story in api.state()["stories"] if story["sprint_id"]] == ["A"]
    page.goto(page.url.split("#")[0] + f"#/epic/{epic}")
    # Hier bleibt die Zeile stehen, der zweite Klick nähme die Story sonst gleich wieder heraus
    page.get_by_role("button", name="B in den Sprint").dblclick(delay=20)
    page.wait_for_timeout(500)
    assert by_title(api, "B")["sprint_id"]


def test_karte_laesst_sich_zuegig_zweimal_weiterschieben(api, open_page):
    board(api, "A", "B")
    page = open_page("sprint")
    page.get_by_role("button", name="A nach In Arbeit").click()
    page.get_by_role("button", name="A nach Fertig").click()
    settle(page, 300)
    assert (by_title(api, "A")["status"], by_title(api, "B")["status"]) == ("done", "todo")


def test_pfeil_per_tastatur(api, open_page):
    board(api, "A", "B")
    page = open_page("sprint")
    for name in ("A nach In Arbeit", "B nach In Arbeit", "A nach Fertig"):
        page.get_by_role("button", name=name).focus()
        with page.expect_response("**/api/stories/*"):
            page.keyboard.press("Enter")
        expect(page.get_by_role("button", name=name)).to_have_count(0)
    assert (by_title(api, "A")["status"], by_title(api, "B")["status"]) == ("done", "doing")


@pytest.mark.parametrize("pause", [0, 600])
def test_zwei_papierkoerbe_nacheinander(api, open_page, pause):
    with_subs(api, "a", "b", "c", "d")
    page = open_story(api, open_page)
    for name in ("a", "b", "d"):
        page.get_by_role("button", name=f"{name} löschen").click()
        if pause:  # zählt ab dem Neuzeichnen, kurz danach gilt ein Klick als Versehen
            settle(page, 0)
            page.wait_for_timeout(pause)
    settle(page, 300)
    assert subs(api) == [("c", 0)]


def test_ungeduldiger_zweiter_klick_bei_langsamem_server(api, open_page):
    """Der zweite Klick kommt erst nach der späten Antwort und trifft die gerade nachgerückte Unteraufgabe."""
    with_subs(api, "a", "b", "c")
    page = open_story(api, open_page)
    slow(page, "**/api/subtasks/*")
    page.get_by_role("button", name="a löschen").click()
    page.get_by_role("button", name="a löschen").click()
    box = page.get_by_role("button", name="a löschen").bounding_box()
    page.evaluate("""async () => {
        while (document.querySelector('[aria-label="a löschen"]')) await new Promise(requestAnimationFrame);
    }""")
    page.mouse.click(box["x"] + 8, box["y"] + 8)
    page.wait_for_timeout(700)
    assert [title for title, _ in subs(api)] == ["b", "c"]
    expect(page.locator("#toast")).to_contain_text("„a“ gelöscht")


def test_doppeltipp_auf_dem_handy(api, open_page):
    with_subs(api, "a", "b", "c")
    page = open_page(f"epic/{api.state()['epics'][0]['id']}", PHONE, has_touch=True, is_mobile=True)
    page.locator("#main .issue .title").tap()
    box = page.get_by_role("button", name="a löschen").bounding_box()
    for _ in range(3):
        page.touchscreen.tap(box["x"] + 15, box["y"] + 15)
        page.wait_for_timeout(120)
    page.wait_for_timeout(400)
    assert [title for title, _ in subs(api)] == ["b", "c"]


@pytest.mark.parametrize("what", ["Epic", "Spalte"])
def test_doppelklick_auf_loeschen_ueberspringt_die_rueckfrage_nicht(api, open_page, what):
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    if what == "Epic":
        page = open_page(f"epic/{epic}")
        page.get_by_role("button", name="Epic bearbeiten").click()
    else:
        page = open_page("settings")
        page.get_by_role("button", name="Spalte In Arbeit bearbeiten").click()
    button = page.get_by_role("button", name=f"{what} löschen")
    box = button.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    button.click()
    # Die Rückfrage liegt woanders als der Knopf davor. Hier geht es um den Fall, dass sie genau darunter aufgeht.
    page.evaluate("""([x, y]) => {
        const node = document.querySelector("dialog .danger");
        const box = node.getBoundingClientRect();
        node.style.position = "relative";
        node.style.top = `${y - box.top - box.height / 2}px`;
    }""", [x, y])
    page.mouse.down(click_count=2)
    page.mouse.up(click_count=2)
    page.wait_for_timeout(300)
    assert len(api.state()["epics"]) == 1 and len(api.state()["columns"]) == 3
    expect(page.locator("dialog")).to_have_count(1)


# Formulare


def dialog_cases():
    def story(page):
        page.keyboard.press("c")
        page.locator("dialog input").first.fill("Neu")
        return "Story anlegen", "**/api/stories"

    def column(page):
        page.goto(page.url.split("#")[0] + "#/settings")
        page.get_by_role("button", name="Spalte", exact=True).click()
        page.locator("dialog input").first.fill("Neu")
        return "Spalte anlegen", "**/api/columns"

    def epic(page):
        page.get_by_role("button", name="Epic", exact=True).click()
        page.locator("dialog input").first.fill("Neu")
        return "Epic anlegen", "**/api/epics"

    def plan(page):
        page.goto(page.url.split("#")[0] + "#/backlog")
        page.get_by_role("button", name="Sprint anlegen").click()
        page.locator("dialog input").first.fill("Neu")
        return "Sprint anlegen", "**/api/sprints"

    return [story, column, epic, plan]


@pytest.mark.parametrize("fill", dialog_cases(), ids=lambda case: case.__name__)
@pytest.mark.parametrize("enter", [False, True])
def test_formular_ist_waehrend_der_anfrage_gesperrt(api, open_page, fill, enter):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    label, path = fill(page)
    sent = slow(page, path)
    if enter:
        page.locator("dialog input").first.press("Enter")
        page.keyboard.press("Enter")
    else:
        page.locator("dialog").get_by_role("button", name=label).dblclick()
        page.wait_for_timeout(100)
    expect(page.locator("dialog")).to_have_count(0)
    assert sent == ["POST"]


@pytest.mark.parametrize("fill", dialog_cases(), ids=lambda case: case.__name__)
def test_formular_ist_nach_einem_fehler_wieder_frei(api, open_page, fill):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    label, path = fill(page)
    page.route(path, lambda route: route.abort())
    page.locator("dialog input").first.press("Enter")
    expect(page.locator("#toast")).to_contain_text("nicht erreichbar")
    expect(page.locator("dialog input").first).to_be_focused()
    page.unroute(path)
    page.locator("dialog").get_by_role("button", name=label).click()
    expect(page.locator("dialog")).to_have_count(0)


def test_weitere_anlegen_geht_nach_jeder_story_weiter(api, open_page):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    page.keyboard.press("c")
    page.get_by_label("Danach gleich die nächste anlegen").check()
    title = page.locator("dialog input").first
    title.fill("Eins")
    page.get_by_role("button", name="Story anlegen").dblclick()
    expect(title).to_be_focused()
    page.keyboard.type("Zwei")
    page.keyboard.press("Enter")
    expect(title).to_have_value("")
    assert [story["title"] for story in api.state()["stories"]] == ["Eins", "Zwei"]


def test_sitzungsende_gibt_das_formular_wieder_frei(api, open_page):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    page.keyboard.press("c")
    page.locator("dialog input").first.fill("Bleibt")
    page.context.clear_cookies()
    page.get_by_role("button", name="Story anlegen").dblclick()
    page.fill("input[autocomplete=username]", "eins")
    page.fill("input[type=password]", PASSWORD)
    page.keyboard.press("Enter")
    page.locator("dialog").get_by_role("button", name="Story anlegen").click()
    expect(page.locator("dialog")).to_have_count(0)
    assert [story["title"] for story in api.state()["stories"]] == ["Bleibt"]


def test_rueckfrage_bleibt_nach_einem_fehler_offen(api, open_page):
    api.new_story()
    page = open_story(api, open_page)
    page.get_by_role("button", name="Story löschen").click()
    page.route("**/api/stories/*", lambda route: route.abort())
    confirm = page.locator("dialog").get_by_role("button", name="Story löschen")
    confirm.click()
    expect(page.locator("#toast")).to_contain_text("nicht erreichbar")
    page.unroute("**/api/stories/*")
    sent = slow(page, "**/api/stories/*")
    confirm.dblclick()
    expect(page.locator("dialog")).to_have_count(0)
    assert (sent, api.state()["stories"]) == (["DELETE"], [])


def test_passwort_wird_nur_einmal_gesendet(api, open_page):
    page = open_page("settings")
    sent = slow(page, "**/api/password")
    page.get_by_label("Aktuelles Passwort").fill(PASSWORD)
    page.get_by_label("Neues Passwort").fill(PASSWORD + "-neu")
    page.get_by_role("button", name="Passwort ändern").dblclick()
    expect(page.locator("#toast")).to_contain_text("Passwort geändert")
    assert sent == ["POST"]


def test_erneut_versuchen_doppelt_legt_nur_eine_story_an(api, open_page):
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    page = open_page(f"epic/{epic}")
    page.route("**/api/stories", lambda route: route.abort())
    page.fill("#quick-story", "Einmal")
    page.keyboard.press("Enter")
    page.fill("#quick-story", "Nächste")
    page.wait_for_timeout(100)
    page.unroute("**/api/stories")
    page.keyboard.press("Enter")
    settle(page, 300)
    assert [story["title"] for story in api.state()["stories"]] == ["Nächste"]


# Rückgängig


def test_rueckgaengig_stellt_das_fertig_datum_wieder_her(api, open_page):
    story = api.new_story(column_id=api.columns()["Fertig"]["id"])
    sql("UPDATE stories SET done_at = '2026-01-05' WHERE id = ?", story)
    page = open_page()
    page.goto(page.url.split("#")[0] + f"#/epic/{api.state()['epics'][0]['id']}")
    page.locator("#main select.lozenge").last.select_option(label="In Arbeit")
    page.locator("#toast button").click()
    settle(page, 400)
    assert (api.story(story)["status"], api.story(story)["done_at"]) == ("done", "2026-01-05")


def test_rueckgaengig_stellt_den_platz_im_board_wieder_her(api, open_page):
    sprint(api)
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    for title in ("A", "B", "C"):
        api.call("POST", "stories", {"epic_id": epic, "title": title, "in_sprint": True})
    page = open_page("sprint")
    page.get_by_role("button", name="A nach In Arbeit").click()
    page.locator("#toast button").click()
    settle(page, 400)
    assert page.locator(".col").first.locator(".card .title").all_inner_texts() == ["A", "B", "C"]


def test_meldung_verdeckt_story_knopf_nicht(api, open_page):
    sprint(api)
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    api.call("POST", "stories", {"epic_id": epic, "title": "A", "in_sprint": True})
    page = open_page("sprint")
    page.get_by_role("button", name="A nach In Arbeit").click()
    expect(page.locator("#toast button")).to_be_visible()
    frei = page.locator(".quick-open").evaluate_all("""nodes => nodes.map((node) => {
        const a = node.getBoundingClientRect(), b = document.getElementById("toast").getBoundingClientRect();
        return a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom;
    })""")
    assert frei == [True, True, True]


def test_rueckgaengig_stellt_die_unteraufgabe_wieder_her(api, open_page):
    story = with_subs(api, "a", "b", "c")
    second = api.state()["subtasks"][1]["id"]
    api.call("PATCH", f"subtasks/{second}", {"done": True})
    page = open_story(api, open_page)
    page.get_by_role("button", name="b löschen").click()
    expect(page.locator("#toast")).to_contain_text("„b“ gelöscht")
    api.call("POST", "subtasks", {"story_id": story, "title": "von anderswo"})
    page.locator(undo).click()
    expect(page.locator("#aside .subs li")).to_have_count(4)
    assert subs(api) == [("a", 0), ("b", 1), ("c", 0), ("von anderswo", 0)]


@pytest.mark.parametrize("title", ["a", "c"])
def test_rueckgaengig_am_rand_der_unteraufgaben(api, open_page, title):
    with_subs(api, "a", "b", "c")
    page = open_story(api, open_page)
    page.get_by_role("button", name=f"{title} löschen").click()
    page.locator(undo).click()
    expect(page.locator("#aside .subs li")).to_have_count(3)
    assert subs(api) == [("a", 0), ("b", 0), ("c", 0)]


def test_rueckgaengig_kennt_den_zuletzt_getippten_titel(api, open_page):
    with_subs(api, "a", "b")
    page = open_story(api, open_page)
    slow(page, "**/api/subtasks/*", 0.2)
    page.get_by_role("checkbox", name="a").last.click()
    page.get_by_label("Unteraufgabe", exact=True).first.fill("Neu benannt")
    page.locator("#aside .subs li").first.locator("button").last.click()
    page.locator(undo).click()
    expect(page.locator("#aside .subs li")).to_have_count(2)
    assert subs(api) == [("Neu benannt", 1), ("b", 0)]


def test_unteraufgabe_geht_auch_ohne_server_nicht_verloren(api, open_page):
    with_subs(api, "a", "b")
    page = open_story(api, open_page)
    page.get_by_role("button", name="a löschen").click()
    page.route("**/api/**", lambda route: route.abort())
    page.locator(undo).click()
    note = page.locator("#aside .unsaved")
    expect(note).to_contain_text("„a“ nicht gespeichert")
    page.unroute("**/api/**")
    note.get_by_role("button", name="Erneut versuchen").dblclick()
    expect(note).to_be_hidden()
    settle(page, 0)
    assert subs(api) == [("a", 0), ("b", 0)]


def test_rueckgaengig_nach_dem_ziehen(api, open_page):
    stories = board(api, "A", "B", "C", column_id=api.columns()["Fertig"]["id"])
    sql("UPDATE stories SET done_at = '2026-01-05' WHERE id = ?", stories[1])
    page = open_page("sprint")
    card = page.locator(".card", has_text="B").first.bounding_box()
    goal = page.locator(".board .col").nth(1).bounding_box()
    page.mouse.move(card["x"] + 40, card["y"] + 40)
    page.mouse.down()
    page.mouse.move(goal["x"] + 60, goal["y"] + 80, steps=12)
    page.wait_for_timeout(200)
    page.mouse.up()
    expect(page.locator(undo)).to_be_visible()
    assert by_title(api, "B")["status"] == "doing"
    page.locator(undo).click()
    settle(page, 300)
    assert by_title(api, "B")["done_at"] == "2026-01-05"
    assert cards(page, 2) == ["A", "B", "C"]


def test_rueckgaengig_mit_filter_und_fremder_aenderung(api, open_page):
    """Ausgeblendete Karten zählen beim Platz mit, eine Änderung aus einem anderen Tab bleibt."""
    a, b, c, d = board(api, "A", "B passt", "C", "D passt")
    page = open_page("sprint")
    page.fill("#filter-text", "passt")
    page.get_by_role("button", name="B passt nach In Arbeit").click()
    api.call("PATCH", f"stories/{a}", {"title": "A neu"})
    api.call("PATCH", f"stories/{b}", {"title": "B passt neu", "points": 5})
    page.locator(undo).click()
    settle(page, 300)
    page.fill("#filter-text", "")
    assert cards(page) == ["A neu", "B passt neu", "C", "D passt"]
    assert api.story(b)["points"] == 5


def test_rueckgaengig_nach_umsortieren_der_uebrigen(api, open_page):
    a, b, c, d = board(api, "A", "B", "C", "D")
    page = open_page("sprint")
    page.get_by_role("button", name="B nach In Arbeit").click()
    expect(page.locator(undo)).to_be_visible()
    api.call("POST", "order", {"kind": "board", "ids": [d, c, a]})
    page.evaluate("load()")
    page.wait_for_timeout(200)
    page.locator(undo).click()
    settle(page, 300)
    assert cards(page) == ["D", "C", "A", "B"]


def test_sprint_liste_und_spalte_nach_rueckgaengig(api, open_page):
    """Im Backlog mischt die Sprint-Liste die Spalten. Auch dort kommt die Story an ihren alten Platz."""
    a, b, c, d = board(api, "A", "B", "C", "D")
    api.call("PATCH", f"stories/{b}", {"column_id": api.columns()["In Arbeit"]["id"]})
    api.call("POST", "order", {"kind": "board", "ids": [a, b, c, d]})
    page = open_page("backlog")
    listed = page.locator(".group").first.locator(".issue .title")
    page.get_by_role("button", name="C aus dem Sprint nehmen").click()
    expect(listed).to_have_text(["A", "B", "D"])
    page.locator(undo).click()
    expect(listed).to_have_text(["A", "B", "C", "D"])
    page.goto(page.url.split("#")[0] + "#/sprint")
    assert cards(page) == ["A", "C", "D"]


def test_platz_in_der_spalte_geht_vor(api, open_page):
    """Ziehen nummeriert nur eine Spalte neu. Danach passt der Platz in der ganzen Sprint-Liste nicht mehr."""
    page_ids = board(api, "D1", "D2", "D3", "A", "X", "B")
    doing = api.columns()["In Arbeit"]["id"]
    for story in page_ids[:3]:
        api.call("PATCH", f"stories/{story}", {"column_id": doing})
    d1, d2, d3, a, x, b = page_ids
    api.call("POST", "order", {"kind": "board", "ids": [d1, d2, a, d3, x, b]})
    page = open_page("sprint")
    before = page.evaluate("id => placeOf(storyOf(id))", x)
    api.call("POST", "order", {"kind": "board", "ids": [d1, d2, d3, x], "moved": x, "column_id": doing})
    page.evaluate("load()")
    page.wait_for_timeout(200)
    page.evaluate("([before, column]) => takeBack(before, { column_id: column })", [before, before["column_id"]])
    page.wait_for_timeout(300)
    assert (cards(page), cards(page, 1)) == (["A", "X", "B"], ["D1", "D2", "D3"])


def test_rueckgaengig_nach_dem_ziehen_ins_backlog(api, open_page):
    """Platz im Sprint und Platz im Epic kommen mit einer einzigen Anfrage zurück."""
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    sprint(api)
    for title in "ABCDE":
        api.call("POST", "stories", {"epic_id": epic, "title": title, "in_sprint": title in "ABC"})
    page = open_page("backlog")
    row = page.locator(".group").first.locator(".issue").nth(1).bounding_box()
    goal = page.locator(".group").nth(1).locator(".issue").last.bounding_box()
    page.mouse.move(row["x"] + 120, row["y"] + 15)
    page.mouse.down()
    page.mouse.move(goal["x"] + 120, goal["y"] + goal["height"] - 4, steps=15)
    page.wait_for_timeout(200)
    page.mouse.up()
    expect(page.locator("#toast")).to_contain_text("im Backlog")
    assert [story["title"] for story in api.state()["stories"]] != list("ABCDE")
    sent = slow(page, "**/api/**", 0)
    page.locator(undo).click()
    expect(page.locator(".group").first.locator(".issue .title")).to_have_text(["A", "B", "C"])
    assert [story["title"] for story in api.state()["stories"]] == list("ABCDE")
    assert sent == ["POST"]


def test_rueckgaengig_ohne_server_aendert_nichts_und_bleibt_moeglich(api, open_page):
    stories = board(api, "A", "B", "C", column_id=api.columns()["Fertig"]["id"])
    sql("UPDATE stories SET done_at = '2026-01-05'")
    page = open_page("sprint")
    page.locator(".card", has_text="A").first.locator(".title").click()
    page.locator("#aside select.lozenge").select_option(label="To do")
    expect(page.locator("#toast")).to_contain_text("ist jetzt in „To do“")
    page.route("**/api/**", lambda route: route.abort())
    page.locator(undo).click()
    expect(page.locator("#toast")).to_contain_text("nicht erreichbar")
    assert api.story(stories[0])["status"] == "todo"
    page.unroute("**/api/**")
    page.locator(undo).click()
    settle(page, 300)
    assert (cards(page, 2), api.story(stories[0])["done_at"]) == (["A", "B", "C"], "2026-01-05")


# Meldung über Dialogen


@pytest.mark.parametrize("size", [PHONE, WIDE], ids=["390", "1440"])
def test_meldung_zieht_mit_den_dialogen_um(api, open_page, size):
    story = api.new_story()
    sprint(api)
    page = open_page(f"epic/{api.state()['epics'][0]['id']}", size)
    page.locator("#main select.lozenge").last.select_option(label="In Arbeit")
    toast = page.locator("#toast")

    def usable(inside):
        expect(toast).to_be_visible()
        assert page.locator("dialog #toast").count() == (1 if inside else 0)
        assert page.locator(undo).evaluate("""node => {
            const box = node.getBoundingClientRect();
            return document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2) === node;
        }""")

    usable(False)
    page.keyboard.press("c")
    usable(True)
    page.locator("dialog input").first.fill("Etwas")
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_have_count(2)
    usable(True)
    box = toast.bounding_box()
    page.mouse.click(box["x"] + 5, box["y"] + 5)
    expect(page.locator("dialog")).to_have_count(2)
    page.get_by_role("button", name="Weiter bearbeiten").click()
    expect(page.locator("dialog")).to_have_count(1)
    usable(True)
    page.locator("dialog input").first.fill("")
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_have_count(0)
    usable(False)
    page.locator(undo).click()
    settle(page, 300)
    assert api.story(story)["status"] == "todo"


def test_meldung_ist_im_dialog_per_tastatur_erreichbar_und_wird_angesagt(api, open_page):
    story = api.new_story()
    page = open_story(api, open_page, PHONE)
    page.locator("dialog select.lozenge").select_option(label="In Arbeit")
    expect(page.locator("dialog").get_by_role("status")).to_have_text(
        f"ET-{story} ist jetzt in „In Arbeit“. Rückgängig möglich.")
    page.locator("dialog select.lozenge").focus()
    for _ in range(3):
        page.keyboard.press("Shift+Tab")
    expect(page.locator(undo)).to_be_focused()
    page.wait_for_timeout(7300)
    page.keyboard.press("Enter")
    settle(page, 300)
    assert api.story(story)["status"] == "todo"
    expect(page.locator("#toast")).to_be_hidden()


# Platz der Meldung

OVERLAPS = """selector => [...document.querySelectorAll(selector)].filter((node) => {
    const a = node.getBoundingClientRect(), b = document.getElementById("toast").getBoundingClientRect();
    return a.height && a.right > b.left && a.left < b.right && a.bottom > b.top && a.top < b.bottom;
}).map((node) => node.textContent || node.className)"""


@pytest.mark.parametrize("width", [320, 390, 700, 900, 1000, 1440])
@pytest.mark.parametrize("name", ["In Arbeit", "Wartet auf Rückmeldung aus der Abteilung"])
def test_meldung_verdeckt_nirgends_eine_hauptaktion(api, open_page, width, name):
    board(api, "A", "B", "C")
    column = api.columns()["In Arbeit"]["id"]
    api.call("PATCH", f"columns/{column}", {"name": name})
    page = open_page("sprint", {"width": width, "height": 800})
    page.get_by_role("button", name=f"A nach {name}").click()
    expect(page.locator(undo)).to_be_visible()
    for top in range(0, page.evaluate("document.documentElement.scrollHeight - innerHeight") + 50, 50):
        page.evaluate("async top => { scrollTo(0, top); await new Promise((done) => setTimeout(done, 40)); }", top)
        assert page.evaluate(OVERLAPS, "#main .quick-open, #main .btn, .nav a, .nav .add, .topbar button") == []
        box = page.locator("#toast").bounding_box()
        assert box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= width


@pytest.mark.parametrize("width", [390, 700, 1000, 1440])
def test_meldung_verdeckt_im_dialog_nichts(api, open_page, width):
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    story = api.call("POST", "stories", {"epic_id": epic, "title": "A", "notes": "Zeile\n" * 40})["id"]
    for number in range(12):
        api.call("POST", "subtasks", {"story_id": story, "title": f"Schritt {number}"})
    page = open_page(f"epic/{epic}", {"width": width, "height": 844})
    page.locator("#main select.lozenge").last.select_option(label="In Arbeit")
    if width < 1200:
        page.locator("#main .issue .title").first.click()
    else:
        page.keyboard.press("c")
    expect(page.locator("dialog #toast")).to_be_visible()
    assert page.evaluate(OVERLAPS, "dialog, dialog .btn, dialog .icon") == []


def test_meldung_verdeckt_die_schnelleingabe_im_epic_nicht(api, open_page):
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    for number in range(9):
        api.call("POST", "stories", {"epic_id": epic, "title": f"S{number}"})
    page = open_page(f"epic/{epic}", PHONE)
    page.locator("#main .issue select.lozenge").first.select_option(label="In Arbeit")
    expect(page.locator(undo)).to_be_visible()
    for top in range(0, 900, 60):
        page.evaluate("async top => { scrollTo(0, top); await new Promise((done) => setTimeout(done, 40)); }", top)
        assert page.evaluate(OVERLAPS, "#main .quick") == []
