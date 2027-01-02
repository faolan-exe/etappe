"""Zählt eine Spalte nicht mehr als fertig, verlieren ihre Stories das Fertig-Datum. Davor kommt eine Rückfrage."""

import pytest
from conftest import iso, settle, sql
from playwright.sync_api import expect

OLD = "2026-01-05"
CLOSED = "abgeschlossen"


@pytest.fixture
def archive(api):
    """Zweite fertige Spalte, denn die letzte lässt sich weder umstellen noch löschen."""
    return api.call("POST", "columns", {"name": "Archiv", "category": "done"})["id"]


def done_stories(api, column, count):
    stories = [api.new_story(column_id=column) for _ in range(count)]
    sql("UPDATE stories SET done_at = ? WHERE column_id = ?", OLD, column)
    return stories


def close_sprint_with(api, story):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": iso(-5), "end_date": iso(8)})
    sprint = api.state()["sprints"][0]["id"]
    api.call("PATCH", f"stories/{story}", {"sprint_id": sprint})
    api.call("POST", f"sprints/{sprint}/close", {"carry": False})
    assert api.story(story)["sprint_id"] == sprint


def dates(api, stories):
    return [(api.story(story)["status"], api.story(story)["done_at"]) for story in stories]


def edit(open_page, name="Archiv"):
    page = open_page("settings")
    page.get_by_role("button", name=f"Spalte {name} bearbeiten").click()
    return page, page.get_by_role("dialog", name="Spalte bearbeiten")


def delete(open_page, target, name="Archiv"):
    page, dialog = edit(open_page, name)
    dialog.get_by_role("button", name="Spalte löschen").click()
    dialog = page.get_by_role("dialog", name="Spalte löschen?")
    if target:
        dialog.get_by_label("Stories verschieben nach").select_option(label=target)
    return page, dialog


def question(page):
    return page.get_by_role("dialog", name="Fertig-Datum löschen?")


def done_without_question(page):
    """Nach dem Absenden ist alles zu. Eine Rückfrage bliebe stehen."""
    expect(page.locator("dialog")).to_have_count(0)
    settle(page, 0)


# Umstellen

@pytest.mark.parametrize(("count", "label", "status", "message"), [
    (1, "Offen", "todo", "1 Story verliert ihr Fertig-Datum und zählt wieder als offen."),
    (2, "In Arbeit", "doing", "2 Stories verlieren ihr Fertig-Datum und zählen wieder als in Arbeit.")])
def test_umstellen_bestaetigen(api, open_page, archive, count, label, status, message):
    stories = done_stories(api, archive, count)
    page, dialog = edit(open_page)
    dialog.get_by_role("button", name=label).click()
    dialog.get_by_role("button", name="Speichern").click()
    expect(question(page).locator("form p")).to_have_text(message)
    assert dates(api, stories) == [("done", OLD)] * count
    question(page).get_by_role("button", name="Trotzdem speichern").click()
    expect(page.locator("dialog")).to_have_count(0)
    assert dates(api, stories) == [(status, None)] * count


@pytest.mark.parametrize("how", ["Abbrechen", "Schließen", "Escape"])
def test_umstellen_abbrechen_behaelt_die_eingaben(api, open_page, archive, how):
    stories = done_stories(api, archive, 1)
    before = api.state()["columns"]
    page, dialog = edit(open_page)
    dialog.get_by_label("Name").fill("Neu")
    dialog.get_by_label("Limit für Stories").fill("7")
    dialog.get_by_label("Position").select_option("1")
    dialog.get_by_role("button", name="In Arbeit").click()
    dialog.get_by_role("button", name="Speichern").click()
    expect(question(page)).to_be_visible()
    if how == "Escape":
        page.keyboard.press("Escape")
    else:
        question(page).get_by_role("button", name=how).click()
    expect(page.locator("dialog")).to_have_count(1)
    expect(dialog.get_by_label("Name")).to_have_value("Neu")
    expect(dialog.get_by_label("Limit für Stories")).to_have_value("7")
    expect(dialog.get_by_label("Position")).to_have_value("1")
    expect(dialog.get_by_role("button", name="In Arbeit")).to_have_attribute("aria-pressed", "true")
    settle(page, 0)
    assert (api.state()["columns"], dates(api, stories)) == (before, [("done", OLD)])
    # Danach geht es normal weiter, auch ohne Umstellen
    dialog.get_by_role("button", name="Fertig").click()
    dialog.get_by_role("button", name="Speichern").click()
    done_without_question(page)
    assert (api.columns()["Neu"]["wip_limit"], dates(api, stories)) == (7, [("done", OLD)])


@pytest.mark.parametrize(("count", "message"), [
    (1, "Sie stammt aus einem abgeschlossenen Sprint."), (2, "Das betrifft auch Stories aus abgeschlossenen Sprints.")])
def test_rueckfrage_nennt_abgeschlossene_sprints(api, open_page, archive, count, message):
    close_sprint_with(api, done_stories(api, archive, count)[0])
    page, dialog = edit(open_page)
    dialog.get_by_role("button", name="Offen").click()
    dialog.get_by_role("button", name="Speichern").click()
    expect(question(page).locator("form p")).to_contain_text(message)


def test_laufender_sprint_gilt_nicht_als_abgeschlossen(api, open_page, archive):
    api.call("POST", "sprints", {"name": "S1", "goal": "", "start_date": iso(-5), "end_date": iso(8)})
    api.new_story(column_id=archive, in_sprint=True)
    page, dialog = edit(open_page)
    dialog.get_by_role("button", name="Offen").click()
    dialog.get_by_role("button", name="Speichern").click()
    expect(question(page)).to_be_visible()
    expect(question(page)).not_to_contain_text(CLOSED)


def test_umstellen_einer_leeren_spalte(api, open_page, archive):
    done_stories(api, api.columns()["Fertig"]["id"], 1)
    page, dialog = edit(open_page)
    dialog.get_by_role("button", name="Offen").click()
    dialog.get_by_role("button", name="Speichern").click()
    done_without_question(page)
    assert api.columns()["Archiv"]["category"] == "todo"


@pytest.mark.parametrize(("name", "label", "status"), [
    ("Archiv", None, "done"), ("In Arbeit", "Fertig", "done"), ("In Arbeit", "Offen", "todo")])
def test_andere_aenderungen_fragen_nicht(api, open_page, archive, name, label, status):
    story = api.new_story(column_id=api.columns()[name]["id"])
    page, dialog = edit(open_page, name)
    dialog.get_by_label("Name").fill("Neu")
    if label:
        dialog.get_by_role("button", name=label).click()
    dialog.get_by_role("button", name="Speichern").click()
    done_without_question(page)
    assert (api.columns()["Neu"]["category"], api.story(story)["status"]) == (status, status)


def test_letzte_fertige_spalte_zeigt_gleich_den_fehler(api, open_page):
    """Der Server lehnt das Umstellen ab. Eine Rückfrage zu Daten, die gar nicht verloren gehen, wäre falsch."""
    stories = done_stories(api, api.columns()["Fertig"]["id"], 1)
    page, dialog = edit(open_page, "Fertig")
    dialog.get_by_role("button", name="Offen").click()
    dialog.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast")).to_contain_text("mindestens eine offene und eine fertige Spalte")
    expect(page.locator("dialog")).to_have_count(1)
    assert dates(api, stories) == [("done", OLD)]


def test_umstellen_ohne_server_laesst_sich_wiederholen(api, open_page, archive):
    stories = done_stories(api, archive, 1)
    page, dialog = edit(open_page)
    dialog.get_by_role("button", name="Offen").click()
    dialog.get_by_role("button", name="Speichern").click()
    page.route("**/api/columns/*", lambda route: route.abort())
    question(page).get_by_role("button", name="Trotzdem speichern").click()
    expect(page.locator("#toast")).to_contain_text("nicht erreichbar")
    expect(page.locator("dialog")).to_have_count(2)
    page.unroute("**/api/columns/*")
    question(page).get_by_role("button", name="Trotzdem speichern").click()
    expect(page.locator("dialog")).to_have_count(0)
    assert dates(api, stories) == [("todo", None)]


# Löschen

@pytest.mark.parametrize(("count", "target", "status", "message"), [
    (1, "To do", "todo", "1 Story verliert ihr Fertig-Datum und zählt wieder als offen."),
    (2, "In Arbeit", "doing", "2 Stories verlieren ihr Fertig-Datum und zählen wieder als in Arbeit.")])
def test_loeschen_bestaetigen(api, open_page, archive, count, target, status, message):
    stories = done_stories(api, archive, count)
    page, dialog = delete(open_page, target)
    dialog.get_by_role("button", name="Spalte löschen").click()
    expect(question(page).locator("form p")).to_have_text(message)
    assert "Archiv" in api.columns()
    question(page).get_by_role("button", name="Spalte löschen").click()
    expect(page.locator("dialog")).to_have_count(0)
    assert "Archiv" not in api.columns()
    assert dates(api, stories) == [(status, None)] * count


def test_loeschen_abbrechen_behaelt_die_auswahl(api, open_page, archive):
    stories = done_stories(api, archive, 1)
    page, dialog = delete(open_page, "In Arbeit")
    dialog.get_by_role("button", name="Spalte löschen").click()
    question(page).get_by_role("button", name="Abbrechen").click()
    expect(page.locator("dialog")).to_have_count(1)
    expect(dialog.get_by_label("Stories verschieben nach")).to_have_value(str(api.columns()["In Arbeit"]["id"]))
    settle(page, 0)
    assert "Archiv" in api.columns()
    assert dates(api, stories) == [("done", OLD)]


def test_loeschen_von_fertig_nach_fertig(api, open_page, archive):
    stories = done_stories(api, archive, 1)
    page, dialog = delete(open_page, "Fertig")
    dialog.get_by_role("button", name="Spalte löschen").click()
    done_without_question(page)
    assert "Archiv" not in api.columns()
    assert dates(api, stories) == [("done", OLD)]


def test_loeschen_einer_leeren_spalte(api, open_page, archive):
    page, dialog = delete(open_page, None)
    dialog.get_by_role("button", name="Spalte löschen").click()
    done_without_question(page)
    assert "Archiv" not in api.columns()


def test_loeschen_einer_offenen_spalte(api, open_page):
    story = api.new_story(column_id=api.columns()["In Arbeit"]["id"])
    page, dialog = delete(open_page, "To do", "In Arbeit")
    dialog.get_by_role("button", name="Spalte löschen").click()
    done_without_question(page)
    assert dates(api, [story]) == [("todo", None)]
