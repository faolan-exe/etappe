import pytest
from conftest import WIDE, iso, sql
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}
NO_HIT = "Keine Story passt zum Filter."


def sprint(api, start=-5, end=8):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": iso(start), "end_date": iso(end)})


def by_title(api, title):
    return next(story for story in api.state()["stories"] if story["title"] == title)


def open_story(api, open_page, size=WIDE):
    page = open_page(f"epic/{api.state()['epics'][0]['id']}", size)
    page.locator("#main .issue .title").click()
    return page


def set_today(page, day):
    """Stellt die Uhr des Browsers, hier zählt nur das Datum."""
    page.clock.set_fixed_time(f"{day}T12:00:00")
    page.evaluate("render()")


def writes(page):
    sent = []
    page.on("request", lambda request: sent.append(request.post_data_json) if request.method == "PATCH" else None)
    return sent


# Backlog

def test_backlog_zeigt_jede_gezaehlte_offene_story(api, open_page):
    epic = api.call("POST", "epics", {"title": "E", "status": "done"})["id"]
    api.call("POST", "stories", {"epic_id": epic, "title": "Vergessen"})
    page = open_page("backlog")
    expect(page.locator("#main .head")).to_contain_text("1 offene Story")
    assert page.locator("#main .issue").count() == 1


def test_backlog_nennt_den_status_fertiger_epics(api, open_page):
    done = api.call("POST", "epics", {"title": "Altes Epic", "status": "done"})["id"]
    api.call("POST", "epics", {"title": "Leeres fertiges Epic", "status": "done"})
    api.call("POST", "stories", {"epic_id": done, "title": "Vergessen"})
    page = open_page("backlog")
    expect(page.locator(".group summary")).to_have_count(1)
    expect(page.locator(".group summary")).to_contain_text("Altes Epic")
    expect(page.locator(".group summary")).to_contain_text("Fertig")


def test_fertiges_epic_steht_nur_mit_offener_arbeit_im_backlog(api, open_page):
    sprint(api)
    fertig = api.columns()["Fertig"]["id"]
    for name, fields in {"Alles erledigt": {"column_id": fertig}, "Rest im Sprint": {}}.items():
        epic = api.call("POST", "epics", {"title": name, "status": "done"})["id"]
        api.call("POST", "stories", {"epic_id": epic, "title": name, "in_sprint": True, **fields})
    page = open_page("backlog")
    expect(page.locator(".group summary b")).to_have_text(["S1", "Rest im Sprint"])


@pytest.mark.parametrize("status", ["focus", "backlog", "paused", "done"])
def test_filter_zaehlt_genau_die_sichtbaren_stories(api, open_page, status):
    """Auch in zugeklappten Gruppen: Pausierte Epics gehen beim Filtern auf und danach wieder zu."""
    sprint(api)
    epic = api.call("POST", "epics", {"title": "E", "status": status})["id"]
    for title in ("Rot", "Rot und Blau", "Blau"):
        api.call("POST", "stories", {"epic_id": epic, "title": title})
    api.call("POST", "stories", {"epic_id": epic, "title": "Rot im Sprint", "in_sprint": True})
    page = open_page("backlog")
    group = page.locator(".group").last
    before = group.get_attribute("open") is not None
    assert before == (status != "paused")
    page.fill("#filter-text", "rot")
    expect(page.locator(".filters")).to_contain_text("3 von 4")
    expect(page.locator("#main .issue:visible")).to_have_count(3)
    expect(group.locator(".count")).to_have_text("2 von 3")
    page.wait_for_timeout(100)
    page.fill("#filter-text", "")
    expect(group.locator(".count")).to_have_text("3")
    assert (group.get_attribute("open") is not None) == before


# Leerer Sprint

def test_versehentlich_angelegter_leerer_sprint_laesst_sich_beenden(api, open_page):
    sprint(api)
    page = open_page("sprint")
    assert page.get_by_role("button", name="Sprint abschließen").count() == 1


def test_leerer_sprint_abschliessen(api, open_page):
    sprint(api)
    page = open_page("sprint")
    primary = page.locator("#main .head .primary")
    expect(primary).to_have_text("Stories aussuchen")
    page.get_by_role("button", name="Sprint abschließen").click()
    dialog = page.locator("dialog")
    expect(dialog).to_contain_text("keine Stories")
    expect(dialog).not_to_contain_text("0 von 0")
    dialog.get_by_role("button", name="Sprint abschließen").click()
    expect(dialog).to_have_count(0)
    assert [item["state"] for item in api.state()["sprints"]] == ["closed"]


# Jahr

def test_faelligkeit_in_einem_anderen_jahr_nennt_das_jahr(api, open_page):
    api.new_story(due_date="2062-01-05")
    page = open_page()
    page.goto(page.url.split("#")[0] + f"#/epic/{api.state()['epics'][0]['id']}")
    assert "2062" in page.locator("#main .issue .facts").inner_text()


def test_sprint_mit_vertipptem_jahr_faellt_auf(api, open_page):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": "2062-12-23", "end_date": "2063-01-05"})
    page = open_page("sprint")
    assert "2062" in page.locator("#main .head").inner_text()


def test_datum_nennt_nur_fremde_jahre(api, open_page):
    page = open_page()
    set_today(page, "2026-12-28")
    days = ["2026-01-01", "2026-12-31", "2027-01-01", "2025-12-31"]
    expected = ["1. Jan.", "31. Dez.", "1. Jan. 2027", "31. Dez. 2025"]
    assert page.evaluate("days => days.map(shortDate)", days) == expected


@pytest.mark.parametrize(("start", "end", "expected"), [
    ("2026-03-01", "2026-03-14", "1. März bis 14. März"),
    ("2025-03-01", "2025-03-14", "1. März bis 14. März 2025"),
    ("2026-12-23", "2027-01-05", "23. Dez. 2026 bis 5. Jan. 2027"),
    ("2025-12-23", "2026-01-05", "23. Dez. 2025 bis 5. Jan. 2026"),
])
def test_zeitraum_bleibt_ueber_den_jahreswechsel_lesbar(api, open_page, start, end, expected):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": start, "end_date": end})
    api.new_story(in_sprint=True)
    page = open_page("sprint")
    set_today(page, "2026-12-28")
    expect(page.locator("#main .head")).to_contain_text(f"{expected},")
    first, last = expected.split(" bis ")
    labels = page.locator(".burndown text").all_text_contents()
    assert labels[-2:] == [first, last]
    api.call("POST", f"sprints/{api.state()['sprints'][0]['id']}/close", {"carry": False})
    page.evaluate("load()")
    expect(page.locator(".shares", has_text="S1")).to_contain_text(expected)


def test_infoleiste_und_details_nennen_fremde_jahre(api, open_page):
    story = api.new_story(column_id=api.columns()["Fertig"]["id"])
    sql("UPDATE stories SET done_at = '2025-03-02', created_at = '2024-02-01 10:00:00' WHERE id = ?", story)
    page = open_page(f"epic/{api.state()['epics'][0]['id']}")
    expect(page.locator(".box", has_text="Zuletzt fertig")).to_contain_text("2. März 2025")
    page.locator("#main .issue .title").click()
    expect(page.locator("#aside")).to_contain_text("Angelegt am 1. Feb. 2024, fertig seit 2. März 2025")


def test_angelegt_am_ist_der_ortstag(api, open_page):
    story = api.new_story()
    sql("UPDATE stories SET created_at = '2026-06-01 22:30:00' WHERE id = ?", story)  # 2. Juni, 0:30 in Berlin
    page = open_page()
    page.goto(page.url.split("#")[0] + f"#/epic/{api.state()['epics'][0]['id']}")
    page.locator("#main .issue .title").click()
    expect(page.locator("#aside")).to_contain_text("Angelegt am 2. Juni")


@pytest.mark.parametrize(("created", "expected"), [
    ("2026-01-10 22:59:59", "10. Jan."), ("2026-01-10 23:00:00", "11. Jan."),
    ("2026-06-01 21:59:59", "1. Juni"), ("2026-06-01 22:00:00", "2. Juni"), ("2025-12-31 23:30:00", "1. Jan."),
])
def test_angelegt_am_um_mitternacht(api, open_page, created, expected):
    page = open_page()
    set_today(page, "2026-06-15")
    assert page.evaluate("value => shortDate(localDay(value))", created) == expected


# Datum tippen

def test_jahr_mit_zwei_ziffern_wird_nicht_als_jahr_27_gespeichert(api, open_page):
    story = api.new_story()
    page = open_page()
    page.goto(page.url.split("#")[0] + f"#/epic/{api.state()['epics'][0]['id']}")
    page.locator("#main .issue .title").click()
    page.locator("#aside input[type=date]").focus()
    page.keyboard.type("050127", delay=60)
    page.keyboard.press("Tab")
    page.wait_for_timeout(400)
    assert api.story(story)["due_date"] in (None, "2027-01-05")


@pytest.mark.parametrize(("typed", "saved"), [
    ("05012027", "2027-01-05"), ("050127", "2027-01-05"), ("15122031", "2031-12-15")])
@pytest.mark.parametrize("leave", ["Tab", "Enter", "Escape"])
def test_getipptes_datum_wird_einmal_gesendet(api, open_page, typed, saved, leave):
    story = api.new_story(due_date="2026-10-20")
    page = open_story(api, open_page)
    sent = writes(page)
    due = page.locator("#aside input[type=date]")
    due.focus()
    page.keyboard.type(typed, delay=30)
    page.wait_for_timeout(200)
    assert sent == []
    if leave == "Tab":
        page.locator("#main .issue .title").focus()
    else:
        page.keyboard.press(leave)
    page.wait_for_timeout(300)
    assert sent == [{"due_date": saved}]
    assert (api.story(story)["due_date"], due.input_value()) == (saved, saved)
    expect(page.locator("#toast")).to_be_hidden()


def test_datum_aus_dem_kalender_und_loeschen_speichern_sofort(api, open_page):
    story = api.new_story()
    page = open_story(api, open_page)
    due = page.locator("#aside input[type=date]")
    sent = writes(page)
    # So meldet sich auch der Kalender: ein neuer Wert ohne Tastendruck, der Fokus bleibt im Feld
    due.click(position={"x": 5, "y": 5})
    due.fill("2027-03-04")
    expect(due).to_be_focused()
    page.wait_for_timeout(200)
    assert api.story(story)["due_date"] == "2027-03-04"
    due.fill("")
    page.wait_for_timeout(200)
    assert api.story(story)["due_date"] is None
    assert sent == [{"due_date": "2027-03-04"}, {"due_date": None}]


def test_datum_per_tastatur_loeschen_speichert_sofort(api, open_page):
    story = api.new_story(due_date="2026-10-20")
    page = open_story(api, open_page)
    sent = writes(page)
    page.locator("#aside input[type=date]").focus()
    for _ in range(3):
        page.keyboard.press("Backspace")
        page.keyboard.press("ArrowRight")
    page.wait_for_timeout(200)
    assert sent == [{"due_date": None}]
    assert api.story(story)["due_date"] is None


def test_jahr_mit_zwei_ziffern_in_den_dialogen(api, open_page):
    api.call("POST", "epics", {"title": "E"})
    page = open_page("sprint")
    page.keyboard.press("c")
    page.locator("dialog input").first.fill("Neu")
    page.get_by_label("Fällig am").focus()
    page.keyboard.type("050127", delay=30)
    page.keyboard.press("Enter")
    expect(page.locator("dialog")).to_have_count(0)
    assert by_title(api, "Neu")["due_date"] == "2027-01-05"
    page.get_by_role("button", name="Sprint planen").click()
    start, end = (page.get_by_label(name, exact=True) for name in ("Start", "Ende"))
    start.focus()
    page.keyboard.type("050127", delay=30)
    page.get_by_label("Name", exact=True).focus()
    assert (start.input_value(), end.input_value()) == ("2027-01-05", "2027-01-18")
    page.get_by_role("button", name="Sprint anlegen").click()
    expect(page.locator("dialog")).to_have_count(0)
    assert api.state()["sprints"][0]["start_date"] == "2027-01-05"


# Filter

def test_backlog_filter_ohne_treffer_sagt_das(api, open_page):
    api.new_story()
    page = open_page("backlog")
    page.fill("#filter-text", "xyz")
    assert page.get_by_text("Keine Story passt").count() == 1


@pytest.mark.parametrize("view", ["backlog", "sprint", "lanes"])
def test_filter_ohne_treffer_laesst_sich_zuruecksetzen(api, open_page, view):
    sprint(api)
    api.new_story(in_sprint=True)
    page = open_page("sprint" if view == "lanes" else view)
    if view == "lanes":
        page.locator("#lanes").click()
    expect(page.get_by_text(NO_HIT)).to_have_count(0)
    page.fill("#filter-text", "xyz")
    expect(page.get_by_text(NO_HIT)).to_have_count(1)
    page.get_by_role("button", name="Filter zurücksetzen").click()
    expect(page.get_by_text(NO_HIT)).to_have_count(0)
    expect(page.locator("#main .title", has_text="Story")).to_have_count(1)


@pytest.mark.parametrize("view", ["backlog", "sprint"])
def test_leere_liste_ist_kein_filterhinweis(api, open_page, view):
    sprint(api)
    page = open_page(view)
    page.fill("#filter-text", "xyz")
    expect(page.locator(".filters")).to_contain_text("0 von 0")
    expect(page.get_by_text(NO_HIT)).to_have_count(0)


def test_leere_sprintliste_nennt_den_grund(api, open_page):
    sprint(api)
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    api.call("POST", "stories", {"epic_id": epic, "title": "Rot"})
    page = open_page("backlog")
    listed = page.locator(".group").first.locator(".list")
    assert listed.get_attribute("data-empty") == "Stories hierher ziehen"
    api.call("POST", "stories", {"epic_id": epic, "title": "Blau", "in_sprint": True})
    page.evaluate("load()")
    expect(page.locator("#main .issue")).to_have_count(2)
    page.fill("#filter-text", "rot")
    assert "Filter" in listed.get_attribute("data-empty")
    expect(page.get_by_text(NO_HIT)).to_have_count(0)


def test_ablegen_in_eine_leergefilterte_spalte(api, open_page):
    sprint(api)
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    doing = api.columns()["In Arbeit"]["id"]
    api.call("POST", "stories", {"epic_id": epic, "title": "Rot", "in_sprint": True})
    api.call("POST", "stories", {"epic_id": epic, "title": "Blau", "in_sprint": True, "column_id": doing})
    page = open_page("sprint")
    page.fill("#filter-text", "rot")
    card = page.locator(".card").bounding_box()
    goal = page.locator(".board .col").nth(1).locator(".cards").bounding_box()
    page.mouse.move(card["x"] + 40, card["y"] + 40)
    page.mouse.down()
    page.mouse.move(goal["x"] + 60, goal["y"] + 30, steps=12)
    page.wait_for_timeout(200)
    with page.expect_response("**/api/order"):
        page.mouse.up()
    assert by_title(api, "Rot")["column_id"] == doing


def test_neue_story_trotz_filter_sichtbar_oder_gemeldet(api, open_page):
    sprint(api)
    api.new_story(in_sprint=True)
    page = open_page("sprint")
    page.fill("#filter-text", "xyz")
    page.locator(".quick-open").first.click()
    page.fill("#quick-column", "Neu dabei")
    page.keyboard.press("Enter")
    page.wait_for_timeout(400)
    assert by_title(api, "Neu dabei")
    assert "Neu dabei" in page.locator("#main").inner_text() or page.locator("#toast").is_visible()


@pytest.mark.parametrize("size", [PHONE, WIDE], ids=["390", "1440"])
@pytest.mark.parametrize("way", ["Schnelleingabe", "Dialog"])
def test_ausgeblendete_neue_story_wird_gemeldet(api, open_page, way, size):
    sprint(api)
    api.new_story(in_sprint=True)
    page = open_page("sprint", size)
    page.fill("#filter-text", "xyz")
    if way == "Dialog":
        page.locator("#main h1").click()
        page.keyboard.press("c")
        page.locator("dialog input").first.fill("Neu dabei")
    else:
        page.locator(".quick-open").first.click()
        page.fill("#quick-column", "Neu dabei")
    page.keyboard.press("Enter")
    expect(page.locator("#toast")).to_contain_text("Filter")
    key = f"ET-{by_title(api, 'Neu dabei')['id']}"
    expect(page.get_by_role("status")).to_have_text(
        f"{key} angelegt, aber vom Filter ausgeblendet. Filter zurücksetzen möglich.")
    page.locator("#toast button", has_text="Filter zurücksetzen").click()
    expect(page.locator("#main .title", has_text="Neu dabei")).to_have_count(1)
    assert page.locator("#filter-text").input_value() == ""


def test_sichtbare_neue_story_nennt_keinen_filter(api, open_page):
    sprint(api)
    api.new_story(in_sprint=True)
    page = open_page("sprint")
    page.fill("#filter-text", "neu")
    page.locator(".quick-open").first.click()
    page.fill("#quick-column", "Neu dabei")
    page.keyboard.press("Enter")
    expect(page.locator(".card", has_text="Neu dabei")).to_have_count(1)
    expect(page.locator("#toast")).to_be_hidden()


def test_filter_gilt_nicht_im_epic(api, open_page):
    """Dort ist die neue Story zu sehen, ein Hinweis auf den Filter wäre falsch."""
    api.new_story()
    page = open_page("backlog")
    page.fill("#filter-text", "xyz")
    page.goto(page.url.split("#")[0] + f"#/epic/{api.state()['epics'][0]['id']}")
    page.fill("#quick-story", "Neu dabei")
    page.keyboard.press("Enter")
    expect(page.locator("#main .issue")).to_have_count(2)
    expect(page.locator("#toast")).to_be_hidden()
