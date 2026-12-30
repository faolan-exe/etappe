import pytest

HUGE = [2**63, -2**63 - 1, 10**30]
UNKNOWN = [2**63 - 1, -2**63, 0, -1, *HUGE]


@pytest.mark.parametrize("item_id", [2**63 - 1, 2**63, 10**30])
@pytest.mark.parametrize("method, path, data", [
    ("PATCH", "epics/{}", {"title": "x"}),
    ("PATCH", "stories/{}", {"title": "x"}),
    ("PATCH", "subtasks/{}", {"title": "x"}),
    ("PATCH", "columns/{}", {"name": "x"}),
    ("PATCH", "sprints/{}", {"name": "x"}),
    ("DELETE", "epics/{}", None),
    ("DELETE", "stories/{}", None),
    ("DELETE", "subtasks/{}", None),
    ("DELETE", "columns/{}", {"move_to": 1}),
    ("POST", "sprints/{}/close", {}),
    ("POST", "sprints/{}/start", {}),
    ("DELETE", "sprints/{}", None),
])
def test_unbekannte_id_im_pfad(api, method, path, data, item_id):
    api.call(method, path.format(item_id), data, expect=404)


@pytest.mark.parametrize("item_id", UNKNOWN)
def test_unbekannte_id_im_body(api, item_id):
    story = api.new_story()
    epic = api.state()["epics"][0]["id"]
    before = api.state()
    for method, path, data in [
        ("POST", "stories", {"title": "x", "epic_id": item_id}),
        ("POST", "stories", {"title": "x", "epic_id": epic, "column_id": item_id}),
        ("PATCH", f"stories/{story}", {"epic_id": item_id}),
        ("PATCH", f"stories/{story}", {"column_id": item_id}),
        ("POST", "stories", {"title": "x", "epic_id": epic, "sprint_id": item_id}),
        ("PATCH", f"stories/{story}", {"sprint_id": item_id}),
        ("POST", "order", {"kind": "board", "ids": [story], "moved": story, "sprint_id": item_id}),
        ("POST", "subtasks", {"title": "x", "story_id": item_id}),
        ("DELETE", f"columns/{api.columns()['In Arbeit']['id']}", {"move_to": item_id}),
        ("POST", "order", {"kind": "board", "ids": [story], "moved": story, "column_id": item_id}),
        *(("POST", "order", {"kind": kind, "ids": [], "moved": item_id})
          for kind in ("epics", "stories", "board", "subtasks", "columns")),
    ]:
        api.call(method, path, data, expect=404)
    assert api.state() == before


def test_reihenfolge_uebergeht_unbekannte_ids(api):
    first, second = api.new_story(), api.new_story()
    api.call("POST", "order", {"kind": "stories", "ids": [second, *UNKNOWN, first]})
    assert [story["id"] for story in api.state()["stories"]] == [second, first]


@pytest.mark.parametrize("value", HUGE)
def test_zu_grosse_zahl_in_anderen_feldern(api, value):
    story = api.new_story()
    epic = api.state()["epics"][0]["id"]
    api.call("PATCH", f"stories/{story}", {"points": value}, expect=400)
    api.call("PATCH", f"stories/{story}", {"priority": value}, expect=400)
    api.call("PATCH", f"epics/{epic}", {"color": value}, expect=400)
    api.call("PATCH", f"columns/{api.columns()['To do']['id']}", {"wip_limit": value}, expect=400)
