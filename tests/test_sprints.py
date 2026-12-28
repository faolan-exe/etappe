import threading

import pytest
from conftest import SPRINT, sql

import main


@pytest.mark.parametrize("carry", [True, False])
def test_abschluss_nimmt_nur_offene_mit(api, carry):
    api.call("POST", "sprints", SPRINT)
    old = api.state()["sprints"][0]["id"]
    waiting = api.new_story(in_sprint=True)
    done = api.new_story(in_sprint=True, column_id=api.columns()["Fertig"]["id"])
    api.call("POST", f"sprints/{old}/close", {"carry": True}, expect=400)
    api.call("POST", f"sprints/{old}/close", {"carry": carry, "next": {**SPRINT, "name": "N"}})
    following = api.state()["sprints"][0]
    assert (following["name"], following["state"]) == ("N", "active")
    assert api.story(waiting)["sprint_id"] == (following["id"] if carry else None)
    assert api.story(done)["sprint_id"] == old
    api.call("POST", f"sprints/{old}/close", {}, expect=400)


def test_sprint_grenzen(api):
    api.call("POST", "sprints", {**SPRINT, "end_date": "2025-12-31"}, expect=400)
    api.call("POST", "sprints", {**SPRINT, "end_date": "2026-01-01"})
    api.call("POST", "sprints", SPRINT, expect=400)


def second_client(api):
    client = main.app.test_client()
    client.set_cookie("etappe", api.client.get_cookie("etappe").value)
    return lambda path, data: client.post(f"/api/{path}", json=data, headers={"X-Etappe": "1"})


def test_gleichzeitige_sprints_ergeben_400(api, monkeypatch):
    barrier = threading.Barrier(2, timeout=5)
    original = main.active_sprint

    def slow():
        found = original()
        barrier.wait()
        return found

    monkeypatch.setattr(main, "active_sprint", slow)
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(second_client(api)("sprints", SPRINT)))
               for _ in range(2)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    accepted, refused = sorted(answers, key=lambda answer: answer.status_code)
    assert (accepted.status_code, refused.status_code) == (200, 400)
    assert refused.get_json()["error"] == "Es läuft schon ein Sprint."


def test_andere_verstoesse_bleiben_serverfehler(api, monkeypatch):
    monkeypatch.setattr(main, "sprint_fields", lambda data: {**data, "name": None})
    api.call("POST", "sprints", SPRINT, expect=500)


@pytest.mark.parametrize("following", [{}, {"carry": True, "next": {**SPRINT, "name": "Zweiter"}}])
def test_gleichzeitiger_abschluss_ergibt_400(api, monkeypatch, following):
    """Der zweite Abschluss kommt dazwischen, während der erste noch seine Eingaben prüft."""
    api.call("POST", "sprints", SPRINT)
    sprint = api.state()["sprints"][0]["id"]
    api.new_story(in_sprint=True)
    original, post, codes = main.boolean, second_client(api), []

    def overtaken(value):
        monkeypatch.setattr(main, "boolean", original)
        other = threading.Thread(target=lambda: codes.append(post(f"sprints/{sprint}/close", {}).status_code))
        other.start()
        other.join()
        return original(value)

    monkeypatch.setattr(main, "boolean", overtaken)
    answer = api.call("POST", f"sprints/{sprint}/close", following, expect=400)
    assert codes == [200]
    assert answer["error"] == "Der Sprint ist schon abgeschlossen."
    [closed] = api.state()["sprints"]
    assert (closed["state"], closed["total_count"]) == ("closed", 1)


@pytest.mark.parametrize("start, end, expect", [
    ("1999-12-31", "2026-01-14", 400), ("2000-01-01", "2026-01-14", 200),
    ("2026-01-01", "2100-12-31", 200), ("2026-01-01", "2101-01-01", 400),
    ("1999-12-01", "1999-12-31", 400), ("2000-01-01", "2000-01-01", 200),
    ("2100-12-31", "2100-12-31", 200), ("2101-01-01", "2101-01-01", 400),
    ("0026-01-01", "2026-01-14", 400), ("2026-01-01", "9999-12-31", 400),
])
def test_sprint_jahre(api, start, end, expect):
    dates = {"start_date": start, "end_date": end}
    api.call("POST", "sprints", {**SPRINT, **dates}, expect=expect)
    if expect == 400:
        api.call("POST", "sprints", SPRINT)
    sprint = api.state()["sprints"][0]["id"]
    api.call("PATCH", f"sprints/{sprint}", {**SPRINT, **dates}, expect=expect)
    api.call("POST", f"sprints/{sprint}/close", {"next": {**SPRINT, **dates}}, expect=expect)


def test_sprint_mit_altem_kaputtem_datum_bleibt_bedienbar(api):
    api.call("POST", "sprints", SPRINT)
    sprint = api.state()["sprints"][0]["id"]
    broken = "UPDATE sprints SET start_date = '0026-01-01' WHERE id = ?"
    sql(broken, sprint)
    api.call("PATCH", f"sprints/{sprint}", SPRINT)
    assert api.state()["sprints"][0]["start_date"] == SPRINT["start_date"]
    sql(broken, sprint)
    api.call("POST", f"sprints/{sprint}/close", {"carry": True, "next": SPRINT})
