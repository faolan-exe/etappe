def test_defaults(api):
    story = api.story(api.new_story())
    assert (story["priority"], story["due_date"], story["points"]) == (3, None, None)


def test_details_at_their_limits(api):
    story = api.new_story(priority=1, due_date="2026-02-28", points=0)
    assert api.story(story)["points"] == 0
    cases = [("priority", 4, 200), ("priority", 0, 400), ("priority", 5, 400), ("priority", None, 400),
             ("points", 100, 200), ("points", 101, 400), ("points", -1, 400), ("points", None, 200),
             ("due_date", "2026-02-29", 400), ("due_date", "", 400), ("due_date", 5, 400), ("due_date", None, 200)]
    for key, value, expect in cases:
        api.call("PATCH", f"stories/{story}", {key: value}, expect=expect)
        if expect == 200:
            assert api.story(story)[key] == value


def subtask_ids(api, story):
    return [sub["id"] for sub in api.state()["subtasks"] if sub["story_id"] == story]


def test_order_subtasks(api, other):
    story, neighbour = api.new_story(), api.new_story()
    first, second, third = (api.call("POST", "subtasks", {"story_id": story, "title": title})["id"] for title in "abc")
    beside = [api.call("POST", "subtasks", {"story_id": neighbour, "title": title})["id"] for title in "de"]
    api.call("POST", "order", {"kind": "subtasks", "ids": [third, first, second], "moved": third})
    assert subtask_ids(api, story) == [third, first, second]
    assert subtask_ids(api, neighbour) == beside
    added = api.call("POST", "subtasks", {"story_id": story, "title": "neu"})["id"]
    assert subtask_ids(api, story) == [third, first, second, added]
    other.call("POST", "order", {"kind": "subtasks", "ids": [first, third], "moved": first}, expect=404)
    other.call("POST", "order", {"kind": "subtasks", "ids": [first, third]})
    assert subtask_ids(api, story) == [third, first, second, added]


def test_unteraufgaben_und_loeschen(api):
    story = api.new_story()
    sub = api.call("POST", "subtasks", {"story_id": story, "title": "a"})["id"]
    assert api.call("PATCH", f"subtasks/{sub}", {"done": True})["subtasks"][0]["done"] == 1
    assert api.call("PATCH", f"subtasks/{sub}", {"done": False})["subtasks"][0]["done"] == 0
    found = api.call("DELETE", f"epics/{api.state()['epics'][0]['id']}")
    assert not (found["epics"] or found["stories"] or found["subtasks"])


def test_titel_grenze(api):
    api.call("POST", "epics", {"title": "x" * 200})
    api.call("POST", "epics", {"title": "x" * 201}, expect=400)


def test_story_nicht_in_fremdes_epic(api, other):
    story = api.new_story()
    other.new_story()
    api.call("PATCH", f"stories/{story}", {"epic_id": other.state()["epics"][0]["id"]}, expect=404)
