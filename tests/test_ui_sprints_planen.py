import re

import pytest
from conftest import iso
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}
UNDO = "#toast button"
SPRINT_CHOICE = re.compile("^Sprint")  # zum Text des Labels gehören für Playwright auch die Optionen


def sprint(api, name, start, end, planned=True):
    api.call("POST", "sprints", {"name": name, "goal": "", "start_date": iso(start), "end_date": iso(end),
                                 "planned": planned})
    return api.state()["sprints"][0]["id"]


@pytest.fixture
def plan(api):
    """Ein laufender Sprint, zwei geplante und Stories in allen Gruppen. Der übernächste ist zuerst angelegt."""
    later = sprint(api, "Übernächster", 15, 28)
    following = sprint(api, "Nächster", 8, 14)
    running = sprint(api, "Läuft", -6, 7, planned=False)
    epic = api.call("POST", "epics", {"title": "Epic"})["id"]
    place = {"L": running, "N": following, "B": None}
    ids = {title: api.call("POST", "stories", {"epic_id": epic, "title": title, "sprint_id": place[title[0]]})["id"]
           for title in ("L1", "L2", "N1", "N2", "N3", "B1", "B2", "B3")}
    return {"running": running, "following": following, "later": later, **ids}


def group(page, name):
    return page.locator(".group", has=page.locator(f"summary b:text-is('{name}')"))


def titles(page, name):
    return group(page, name).locator(".issue .title")


def sprint_of(api, title):
    return next(story for story in api.state()["stories"] if story["title"] == title)["sprint_id"]


def drag(page, title, name, onto=None):
    """Zieht eine Story auf eine andere oder in die Mitte der Liste. Lässt erst los, wenn sie dort liegt."""
    row = page.locator(f".issue:has(.title:text-is('{title}'))")
    target = group(page, name).locator(".list")
    goal = target.locator(f".issue:has(.title:text-is('{onto}'))") if onto else target
    start, end = row.bounding_box(), goal.bounding_box()
    page.mouse.move(start["x"] + 150, start["y"] + start["height"] / 2)
    page.mouse.down()
    page.mouse.move(end["x"] + 150, end["y"] + end["height"] / 2, steps=15)
    expect(target.locator(f".issue:has(.title:text-is('{title}'))")).to_be_visible()
    page.mouse.up()


def test_backlog_zeigt_sprints_in_ihrer_reihenfolge(api, plan, open_page):
    page = open_page("backlog")
    expect(page.locator(".group summary b")).to_have_text(["Läuft", "Nächster", "Übernächster", "Epic"])
    expect(titles(page, "Nächster")).to_have_text(["N1", "N2", "N3"])
    expect(titles(page, "Epic")).to_have_text(["B1", "B2", "B3"])
    expect(group(page, "Übernächster").locator(".list")).to_have_attribute("data-empty", "Stories hierher ziehen")
    expect(page.locator(".head p")).to_have_text("3 offene Stories ohne Sprint")
    expect(group(page, "Läuft").locator(".tools")).to_have_count(0)


def test_sprint_anlegen_schliesst_an_den_letzten_an(api, plan, open_page):
    page = open_page("backlog")
    page.get_by_role("button", name="Sprint anlegen").click()
    dialog = page.locator("dialog")
    name, start, end = (dialog.get_by_label(label, exact=True) for label in ("Name", "Start", "Ende"))
    assert (name.input_value(), start.input_value(), end.input_value()) == ("Sprint 4", iso(29), iso(42))
    # Der Start zieht das Ende mit, die Länge bleibt
    start.fill(iso(31))
    start.blur()
    expect(end).to_have_value(iso(44))
    dialog.get_by_role("button", name="Sprint anlegen").click()
    expect(page.locator(".group summary b")).to_have_text(["Läuft", "Nächster", "Übernächster", "Sprint 4", "Epic"])
    created = api.state()["sprints"][0]
    assert (created["state"], created["start_date"], created["end_date"]) == ("planned", iso(31), iso(44))


def test_name_eines_neuen_sprints_ist_noch_frei(api, open_page):
    first = sprint(api, "Sprint 1", 0, 6)
    sprint(api, "Sprint 2", 7, 13)
    api.call("DELETE", f"sprints/{first}")
    page = open_page("backlog")
    page.get_by_role("button", name="Sprint anlegen").click()
    dialog = page.locator("dialog")
    expect(dialog.get_by_label("Name", exact=True)).to_have_value("Sprint 3")
    expect(dialog.get_by_label("Ende", exact=True)).to_have_value(iso(20))


def test_geplanten_sprint_bearbeiten(api, plan, open_page):
    page = open_page("backlog")
    page.get_by_role("button", name="Nächster bearbeiten", exact=True).click()
    dialog = page.locator("dialog")
    dialog.get_by_label("Name", exact=True).fill("Später")
    dialog.get_by_label("Start", exact=True).fill(iso(40))
    dialog.get_by_label("Start", exact=True).blur()
    expect(dialog.get_by_label("Ende", exact=True)).to_have_value(iso(46))
    dialog.get_by_role("button", name="Speichern").click()
    expect(page.locator(".group summary b")).to_have_text(["Läuft", "Übernächster", "Später", "Epic"])


def test_ziehen_in_einen_leeren_sprint_und_zurueck(api, plan, open_page):
    page = open_page("backlog")
    drag(page, "B2", "Übernächster")
    expect(page.locator("#toast")).to_contain_text("ist jetzt in „Übernächster“")
    expect(titles(page, "Übernächster")).to_have_text(["B2"])
    assert sprint_of(api, "B2") == plan["later"]
    page.locator(UNDO).click()
    expect(titles(page, "Übernächster")).to_have_count(0)
    expect(titles(page, "Epic")).to_have_text(["B1", "B2", "B3"])
    assert sprint_of(api, "B2") is None


def test_ziehen_zwischen_sprints_und_zurueck(api, plan, open_page):
    page = open_page("backlog")
    drag(page, "N2", "Läuft", onto="L1")
    expect(page.locator("#toast")).to_contain_text("ist jetzt im Sprint")
    expect(titles(page, "Nächster")).to_have_text(["N1", "N3"])
    assert sprint_of(api, "N2") == plan["running"]
    page.locator(UNDO).click()
    expect(titles(page, "Nächster")).to_have_text(["N1", "N2", "N3"])
    expect(titles(page, "Läuft")).to_have_text(["L1", "L2"])
    assert sprint_of(api, "N2") == plan["following"]


def test_ziehen_aus_dem_geplanten_sprint_ins_backlog_und_zurueck(api, plan, open_page):
    page = open_page("backlog")
    drag(page, "N2", "Epic", onto="B1")
    expect(page.locator("#toast")).to_contain_text("ist jetzt im Backlog")
    expect(titles(page, "Epic")).to_have_count(4)
    page.locator(UNDO).click()
    expect(titles(page, "Nächster")).to_have_text(["N1", "N2", "N3"])
    expect(titles(page, "Epic")).to_have_text(["B1", "B2", "B3"])


def test_im_geplanten_sprint_sortieren(api, plan, open_page):
    page = open_page("backlog")
    with page.expect_response("**/api/order"):
        drag(page, "N3", "Nächster", onto="N1")
    expect(titles(page, "Nächster")).to_have_text(["N3", "N1", "N2"])
    page.reload()
    expect(titles(page, "Nächster")).to_have_text(["N3", "N1", "N2"])


@pytest.mark.parametrize("size", [None, PHONE])
def test_sprint_in_der_story_waehlen(api, plan, open_page, size):
    page = open_page("backlog", **({"size": size} if size else {}))
    titles(page, "Nächster").nth(1).click()
    choice = page.locator(".detail").get_by_label(SPRINT_CHOICE)
    expect(choice.locator("option")).to_have_text(["Kein Sprint", "Läuft (läuft)", "Nächster", "Übernächster"])
    expect(choice).to_have_value(str(plan["following"]))
    for value, place in ((plan["later"], "in „Übernächster“"), (plan["running"], "im Sprint"), ("", "im Backlog")):
        choice.select_option(str(value))
        expect(page.locator("#toast")).to_contain_text(f"ist jetzt {place}")
        expect(choice).to_have_value(str(value))
        assert sprint_of(api, "N2") == (value or None)
        page.locator(UNDO).click()
        expect(choice).to_have_value(str(plan["following"]))
        expect(titles(page, "Nächster")).to_have_text(["N1", "N2", "N3"])


def test_sprint_in_der_eigenen_ansicht_waehlen(api, plan, open_page):
    page = open_page(f"story/{plan['B2']}")
    choice = page.locator("#main > .detail").get_by_label(SPRINT_CHOICE)
    choice.select_option("Übernächster")
    expect(page.locator("#toast")).to_contain_text("ist jetzt in „Übernächster“")
    expect(choice).to_have_value(str(plan["later"]))
    assert sprint_of(api, "B2") == plan["later"]
    page.locator(UNDO).click()
    expect(choice).to_have_value("")
    assert sprint_of(api, "B2") is None


def test_auswahl_springt_nach_einem_fehler_zurueck(api, plan, open_page):
    page = open_page("backlog")
    titles(page, "Epic").first.click()
    api.call("DELETE", f"sprints/{plan['later']}")
    choice = page.locator(".detail").get_by_label(SPRINT_CHOICE)
    choice.select_option(str(plan["later"]))
    expect(page.locator("#toast")).to_contain_text("nicht gefunden")
    expect(choice).to_have_value("")


def test_abgeschlossener_sprint_steht_nur_bei_seinen_stories(api, open_page):
    old = sprint(api, "Alt", -20, -7, planned=False)
    api.new_story(title="Erledigt", sprint_id=old, column_id=api.columns()["Fertig"]["id"])
    api.new_story(title="Offen", sprint_id=old)
    api.call("POST", f"sprints/{old}/close", {})
    page = open_page()
    choice = page.locator(".detail").get_by_label(SPRINT_CHOICE)
    page.evaluate("openStory(state.stories.find((story) => story.title === 'Erledigt').id)")
    expect(choice.locator("option:checked")).to_have_text("Alt (abgeschlossen)")
    page.evaluate("openStory(state.stories.find((story) => story.title === 'Offen').id)")
    expect(choice).to_be_hidden()


def test_neue_story_gleich_einplanen(api, plan, open_page):
    page = open_page("backlog")
    page.keyboard.press("c")
    dialog = page.locator("dialog")
    dialog.get_by_label("Titel").fill("N4")
    expect(dialog.get_by_label(SPRINT_CHOICE)).to_have_value("")
    dialog.get_by_label(SPRINT_CHOICE).select_option("Nächster")
    dialog.get_by_role("button", name="Story anlegen").click()
    expect(titles(page, "Nächster")).to_have_text(["N1", "N2", "N3", "N4"])
    expect(dialog).to_have_count(0)
    # Im Sprint-Tab ist der laufende vorausgewählt
    page.keyboard.press("2")
    page.keyboard.press("c")
    expect(dialog.get_by_label(SPRINT_CHOICE)).to_have_value(str(plan["running"]))


def test_pfeil_geht_ohne_laufenden_sprint_in_den_naechsten(api, open_page):
    sprint(api, "Zwei", 8, 14)
    first = sprint(api, "Eins", 1, 7)
    api.new_story(title="A")
    page = open_page("backlog")
    page.get_by_role("button", name="A in „Eins“").click()
    expect(titles(page, "Eins")).to_have_text(["A"])
    assert sprint_of(api, "A") == first
    page.get_by_role("button", name="A aus dem Sprint nehmen").click()
    expect(titles(page, "Eins")).to_have_count(0)


def test_starten_ist_gesperrt_solange_ein_sprint_laeuft(api, plan, open_page):
    page = open_page("backlog")
    start = page.get_by_role("button", name="Nächster starten", exact=True)
    expect(start).to_have_attribute("aria-disabled", "true")
    start.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#toast")).to_contain_text("Erst „Läuft“ abschließen")
    expect(page.locator("dialog")).to_have_count(0)


def test_naechsten_sprint_im_sprint_tab_starten(api, open_page):
    sprint(api, "Später", 8, 14)
    first = sprint(api, "Bald", 1, 7)
    api.new_story(title="A", sprint_id=first)
    page = open_page("sprint")
    expect(page.locator(".empty")).to_contain_text("Als Nächstes geplant: Bald")
    page.get_by_role("button", name="Bald starten").click()
    dialog = page.locator("dialog")
    dialog.get_by_label("Ziel").fill("Fertig werden")
    dialog.get_by_label("Start", exact=True).fill(iso(0))
    dialog.get_by_label("Start", exact=True).blur()
    expect(dialog.get_by_label("Ende", exact=True)).to_have_value(iso(6))
    dialog.get_by_role("button", name="Sprint starten").click()
    expect(page.locator("#main h1")).to_have_text("Bald")
    expect(page.locator(".card .title")).to_have_text(["A"])
    running = next(item for item in api.state()["sprints"] if item["id"] == first)
    assert (running["state"], running["goal"], running["start_date"]) == ("active", "Fertig werden", iso(0))
    assert [item["state"] for item in api.state()["sprints"]].count("planned") == 1


def test_ohne_geplante_startet_ein_neuer_sprint_sofort(api, open_page):
    page = open_page("sprint")
    page.get_by_role("button", name="Sprint starten").click()
    page.locator("dialog").get_by_role("button", name="Sprint starten").click()
    expect(page.locator("#main h1")).to_have_text("Sprint 1")
    assert api.state()["sprints"][0]["state"] == "active"


def close(page):
    page.get_by_role("button", name="Sprint abschließen").click()
    dialog = page.locator("dialog")
    submit = dialog.get_by_role("button", name="Sprint abschließen")
    return dialog, dialog.get_by_label("Wohin mit den 2 offenen Stories?"), submit


def test_abschliessen_in_den_naechsten_geplanten(api, plan, open_page):
    page = open_page("sprint")
    dialog, target, submit = close(page)
    expect(target.locator("option:checked")).to_have_text("In „Nächster“")
    submit.click()
    expect(page.locator(".empty")).to_contain_text("Als Nächstes geplant: Nächster")
    page.get_by_role("link", name="Zum Backlog").click()
    expect(titles(page, "Nächster")).to_have_text(["N1", "N2", "N3", "L1", "L2"])
    assert {item["name"]: item["state"] for item in api.state()["sprints"]} == {
        "Läuft": "closed", "Nächster": "planned", "Übernächster": "planned"}


@pytest.mark.parametrize("choice", ["backlog", "next"])
def test_abschliessen_ins_backlog_oder_in_einen_neuen(api, plan, open_page, choice):
    page = open_page("sprint")
    dialog, target, submit = close(page)
    expect(dialog.get_by_label("Name", exact=True)).to_be_hidden()
    target.select_option(choice)
    if choice == "next":
        dialog.get_by_label("Name", exact=True).fill("Neu")
        expect(dialog.get_by_label("Start", exact=True)).to_have_value(iso(8))
    submit.click()
    expect(page.locator("#main h1")).to_have_text("Neu" if choice == "next" else "Sprint")
    newest = api.state()["sprints"][0]
    assert sprint_of(api, "L1") == (newest["id"] if choice == "next" else None)
    assert (newest["name"], newest["state"]) == (("Neu", "active") if choice == "next" else ("Läuft", "closed"))


def test_loeschen_fragt_nach_und_behaelt_die_stories(api, plan, open_page):
    page = open_page("backlog")
    remove = page.get_by_role("button", name="Nächster löschen", exact=True)
    remove.click()
    expect(page.locator("dialog")).to_contain_text("Die 3 Stories darin gehen zurück ins Backlog.")
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_have_count(0)
    expect(titles(page, "Nächster")).to_have_count(3)
    remove.click()
    page.locator("dialog").get_by_role("button", name="Sprint löschen").click()
    expect(page.locator(".group summary b")).to_have_text(["Läuft", "Übernächster", "Epic"])
    expect(titles(page, "Epic")).to_have_text(["N1", "N2", "N3", "B1", "B2", "B3"])
    assert len(api.state()["stories"]) == 8


def test_knoepfe_im_kopf_klappen_die_gruppe_nicht_zu(api, plan, open_page):
    page = open_page("backlog")
    page.get_by_role("button", name="Nächster bearbeiten", exact=True).click()
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_have_count(0)
    expect(group(page, "Nächster")).to_have_attribute("open", "")


def test_board_und_infoleiste_zeigen_nur_den_laufenden(api, plan, open_page):
    todo = api.columns()["To do"]
    api.call("PATCH", f"columns/{todo['id']}", {"wip_limit": 2})
    page = open_page("sprint")
    expect(page.locator(".card .title")).to_have_text(["L1", "L2"])
    expect(page.locator(".board .count").first).to_have_text("2 / 2")
    expect(page.locator(".col.over")).to_have_count(0)
    expect(page.locator("#aside .stack")).to_have_attribute("aria-label", "Fertig 0, In Arbeit 0, Offen 2")
    expect(page.locator("#aside .burndown")).to_have_attribute(
        "aria-label", "Burndown: 2 von 2 Aufgaben offen, noch 7 Tage")


def test_fruehere_sprints_nach_abschluss_sortiert(api, open_page):
    """Der zuerst angelegte läuft hier zuletzt."""
    late, early = sprint(api, "Spät", -6, 0), sprint(api, "Früh", -20, -7)
    for item, name, start, end in ((early, "Früh", -20, -7), (late, "Spät", -6, 0)):
        api.call("POST", f"sprints/{item}/start", {"name": name, "start_date": iso(start), "end_date": iso(end)})
        api.call("POST", f"sprints/{item}/close", {})
    page = open_page("sprint")
    expect(page.locator("#aside .shares li .share > span:first-child")).to_contain_text(["Spät", "Früh"])
