import threading

import pytest
from conftest import SPRINT, sql

import main


def sprint(api, name="P", planned=True, **fields):
    api.call("POST", "sprints", {**SPRINT, "name": name, "planned": planned, **fields})
    return api.state()["sprints"][0]["id"]


def states(api):
    return {item["name"]: item["state"] for item in api.state()["sprints"]}


def in_order(api, sprint_id):
    found = [story for story in api.state()["stories"] if story["sprint_id"] == sprint_id]
    return [story["id"] for story in sorted(found, key=lambda story: (story["board_position"], story["id"]))]


def test_geplante_sprints_neben_dem_laufenden(api):
    sprint(api, "P1")
    sprint(api, "S", planned=False)
    sprint(api, "P2")  # gleicher Zeitraum: Überlappen ist erlaubt
    assert states(api) == {"P1": "planned", "S": "active", "P2": "planned"}
    api.call("POST", "sprints", SPRINT, expect=400)
    api.call("POST", "sprints", {**SPRINT, "planned": "ja"}, expect=400)
    api.call("POST", "sprints", {**SPRINT, "planned": True, "end_date": "2025-12-31"}, expect=400)
    api.call("POST", "sprints", {**SPRINT, "planned": True, "end_date": "2101-01-01"}, expect=400)
    assert len(states(api)) == 3


def test_story_einplanen_behaelt_die_spalte(api):
    planned, running = sprint(api), sprint(api, "S", planned=False)
    doing, done = (api.columns()[name]["id"] for name in ("In Arbeit", "Fertig"))
    story = api.new_story(column_id=doing, sprint_id=planned)
    finished = api.new_story(column_id=done)
    sql("UPDATE stories SET done_at = '2026-01-05' WHERE id = ?", finished)
    for target in (running, None, planned):
        for item in (story, finished):
            api.call("PATCH", f"stories/{item}", {"sprint_id": target})
            assert api.story(item)["sprint_id"] == target
        assert (api.story(story)["column_id"], api.story(story)["status"]) == (doing, "doing")
        assert (api.story(finished)["status"], api.story(finished)["done_at"]) == ("done", "2026-01-05")
    assert in_order(api, planned) == [story, finished]


def test_in_sprint_meint_nur_den_laufenden(api):
    planned = sprint(api)
    story = api.new_story(sprint_id=planned)
    api.call("PATCH", f"stories/{story}", {"in_sprint": True}, expect=400)
    assert api.story(story)["sprint_id"] == planned
    running = sprint(api, "S", planned=False)
    api.call("PATCH", f"stories/{story}", {"in_sprint": True})
    assert api.story(story)["sprint_id"] == running
    # Ohne Angabe bleibt der Sprint
    api.call("PATCH", f"stories/{story}", {"title": "Neu"})
    assert api.story(story)["sprint_id"] == running


def test_ziehen_zwischen_sprints(api):
    first, second = sprint(api, "P1"), sprint(api, "P2")
    a, b = api.new_story(sprint_id=first), api.new_story(sprint_id=first)
    c, d = api.new_story(sprint_id=second), api.new_story(sprint_id=second)
    api.call("POST", "order", {"kind": "board", "ids": [c, a, d], "moved": a, "sprint_id": second})
    assert (in_order(api, first), in_order(api, second)) == ([b], [c, a, d])
    api.call("POST", "order", {"kind": "board", "ids": [a, b], "moved": a, "sprint_id": first})
    assert (in_order(api, first), in_order(api, second)) == ([a, b], [c, d])


@pytest.mark.parametrize("value", ["1", True, 1.5, [], {}])
def test_unsinniger_sprint(api, value):
    story = api.new_story()
    epic = api.state()["epics"][0]["id"]
    api.call("PATCH", f"stories/{story}", {"sprint_id": value}, expect=400)
    api.call("POST", "stories", {"title": "x", "epic_id": epic, "sprint_id": value}, expect=400)
    api.call("POST", "order", {"kind": "board", "ids": [story], "moved": story, "sprint_id": value}, expect=400)
    assert len(api.state()["stories"]) == 1


def test_abgeschlossener_sprint_nimmt_nichts_an(api):
    old = sprint(api, "S", planned=False)
    api.call("POST", f"sprints/{old}/close", {})
    story = api.new_story()
    other, epic = api.new_story(), api.state()["epics"][0]["id"]
    before = api.state()
    api.call("PATCH", f"stories/{story}", {"title": "x", "sprint_id": old}, expect=400)
    api.call("POST", "stories", {"title": "x", "epic_id": epic, "sprint_id": old}, expect=400)
    api.call("POST", "order", {"kind": "board", "ids": [other, story], "moved": story, "sprint_id": old}, expect=400)
    assert api.state() == before


def test_fremde_sprints_gibt_es_nicht(api, other):
    foreign, running = sprint(other), sprint(api, "S", planned=False)
    story = api.new_story(sprint_id=running)
    epic = api.state()["epics"][0]["id"]
    before = api.state(), other.state()
    for method, path, data in [
        ("PATCH", f"stories/{story}", {"sprint_id": foreign}),
        ("POST", "stories", {"title": "x", "epic_id": epic, "sprint_id": foreign}),
        ("POST", "order", {"kind": "board", "ids": [story], "moved": story, "sprint_id": foreign}),
        ("POST", f"sprints/{running}/close", {"move_to": foreign}),
        ("PATCH", f"sprints/{foreign}", SPRINT),
        ("POST", f"sprints/{foreign}/start", SPRINT),
        ("DELETE", f"sprints/{foreign}", None),
    ]:
        api.call(method, path, data, expect=404)
    assert (api.state(), other.state()) == before


def test_starten_nur_ohne_laufenden_sprint(api):
    first, second = sprint(api, "P1"), sprint(api, "P2")
    story = api.new_story(sprint_id=first)
    changed = {"name": "Los", "goal": "Ziel", "start_date": "2026-02-01", "end_date": "2026-02-07"}
    api.call("POST", f"sprints/{first}/start", {**changed, "end_date": "2026-01-31"}, expect=400)
    api.call("POST", f"sprints/{first}/start", {**changed, "start_date": "1999-12-31"}, expect=400)
    api.call("POST", f"sprints/{first}/start", changed)
    found = next(item for item in api.state()["sprints"] if item["id"] == first)
    assert {key: found[key] for key in changed} == changed and found["state"] == "active"
    assert api.story(story)["sprint_id"] == first
    answer = api.call("POST", f"sprints/{second}/start", SPRINT, expect=400)
    assert answer["error"] == "Es läuft schon ein Sprint. Schließ ihn zuerst ab."
    api.call("POST", f"sprints/{first}/start", changed, expect=400)
    api.call("POST", f"sprints/{first}/close", {})
    api.call("POST", f"sprints/{first}/start", changed, expect=400)
    api.call("POST", f"sprints/{second}/start", {**SPRINT, "name": "P2"})
    assert states(api) == {"Los": "closed", "P2": "active"}


def test_ein_anderer_benutzer_stoert_das_starten_nicht(api, other):
    sprint(other, "Fremd", planned=False)
    api.call("POST", f"sprints/{sprint(api)}/start", {**SPRINT, "name": "P"})
    assert states(api) == {"P": "active"}


def test_sprint_wird_unter_der_schreibsperre_geprueft(api, monkeypatch):
    """Sonst könnte er zwischen Prüfen und Speichern abgeschlossen oder gelöscht werden."""
    planned, original, locked = sprint(api), main.sprint_target, []

    def checked(data):
        locked.append(main.g.db.in_transaction)
        return original(data)

    monkeypatch.setattr(main, "sprint_target", checked)
    story = api.new_story(sprint_id=planned)
    api.call("PATCH", f"stories/{story}", {"sprint_id": None})
    api.call("POST", "order", {"kind": "board", "ids": [story], "moved": story, "sprint_id": planned})
    assert locked == [True] * 3


@pytest.mark.parametrize("second_path", ["start", "create"])
def test_gleichzeitige_starts_ergeben_nur_einen(api, second_path):
    ids = [sprint(api, f"P{number}") for number in range(8)]
    cookie = api.client.get_cookie("etappe").value
    barrier, codes = threading.Barrier(len(ids), timeout=5), []

    def run(index, item_id):
        client = main.app.test_client()
        client.set_cookie("etappe", cookie)
        path = "sprints" if second_path == "create" and index % 2 else f"sprints/{item_id}/start"
        barrier.wait()
        codes.append(client.post(f"/api/{path}", json=SPRINT, headers={"X-Etappe": "1"}).status_code)

    threads = [threading.Thread(target=run, args=pair) for pair in enumerate(ids)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    assert sorted(codes) == [200] + [400] * (len(ids) - 1)
    assert [item["state"] for item in api.state()["sprints"]].count("active") == 1


def test_loeschen_legt_stories_ins_backlog(api):
    planned, running = sprint(api), sprint(api, "S", planned=False)
    done = api.columns()["Fertig"]["id"]
    a, b, c = (api.new_story(sprint_id=planned), api.new_story(sprint_id=planned, column_id=done),
               api.new_story(sprint_id=running))
    before = {item: api.story(item) for item in (a, b, c)}
    api.call("DELETE", f"sprints/{running}", expect=400)
    api.call("DELETE", f"sprints/{planned}")
    assert states(api) == {"S": "active"}
    assert [api.story(item) for item in (a, b)] == [{**before[item], "sprint_id": None} for item in (a, b)]
    assert api.story(c) == before[c]
    api.call("DELETE", f"sprints/{planned}", expect=404)
    api.call("POST", f"sprints/{running}/close", {})
    api.call("DELETE", f"sprints/{running}", expect=400)
    assert states(api) == {"S": "closed"}


def test_abschluss_in_einen_geplanten_sprint(api):
    planned, running = sprint(api), sprint(api, "S", planned=False)
    a, waiting, b = api.new_story(sprint_id=running), api.new_story(sprint_id=planned), api.new_story(sprint_id=running)
    done = api.new_story(sprint_id=running, column_id=api.columns()["Fertig"]["id"])
    api.call("POST", "order", {"kind": "board", "ids": [b, a, done]})
    api.call("POST", f"sprints/{running}/close", {"move_to": planned})
    assert states(api) == {"P": "planned", "S": "closed"}
    # Die übernommenen kommen in ihrer Reihenfolge hinter die schon eingeplanten
    assert in_order(api, planned) == [waiting, b, a]
    assert api.story(done)["sprint_id"] == running
    closed = next(item for item in api.state()["sprints"] if item["id"] == running)
    assert (closed["done_count"], closed["total_count"]) == (1, 3)


def test_abschluss_lehnt_falsche_ziele_ab(api):
    old = sprint(api, "Alt", planned=False)
    api.call("POST", f"sprints/{old}/close", {})
    planned, running = sprint(api), sprint(api, "S", planned=False)
    story = api.new_story(sprint_id=running)
    before = api.state()
    for data in ({"move_to": old}, {"move_to": running}, {"move_to": "1"}, {"move_to": planned, "next": SPRINT},
                 {"move_to": planned, "next": SPRINT, "carry": True}):
        api.call("POST", f"sprints/{running}/close", data, expect=400)
    api.call("POST", f"sprints/{planned}/close", {}, expect=400)
    api.call("POST", f"sprints/{running}/close", {"move_to": 0}, expect=404)
    assert api.state() == before
    # Ohne Ziel wie bisher ins Backlog, geplante Sprints bleiben geplant
    api.call("POST", f"sprints/{running}/close", {})
    assert api.story(story)["sprint_id"] is None and states(api)["P"] == "planned"


def test_abschluss_mit_neuem_sprint_neben_geplanten(api):
    sprint(api)
    running = sprint(api, "S", planned=False)
    story = api.new_story(sprint_id=running)
    api.call("POST", f"sprints/{running}/close", {"carry": True, "next": {**SPRINT, "name": "N"}})
    assert states(api) == {"P": "planned", "S": "closed", "N": "active"}
    assert api.story(story)["sprint_id"] == api.state()["sprints"][0]["id"]
