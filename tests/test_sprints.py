import pytest
from conftest import SPRINT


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
