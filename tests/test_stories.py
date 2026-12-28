import pytest
from conftest import sql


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


@pytest.mark.parametrize("value, expect", [
    ("1999-12-31", 400), ("2000-01-01", 200), ("2100-12-31", 200), ("2101-01-01", 400),
    ("0027-01-05", 400), ("9999-12-31", 400)])
def test_faelligkeit_jahre(api, value, expect):
    story = api.new_story()
    api.call("PATCH", f"stories/{story}", {"due_date": value}, expect=expect)
    assert api.story(story)["due_date"] == (value if expect == 200 else None)
    epic = api.state()["epics"][0]["id"]
    api.call("POST", "stories", {"title": "S", "epic_id": epic, "due_date": value}, expect=expect)


@pytest.mark.parametrize("corrected", ["2027-01-05", None])
def test_story_mit_altem_kaputtem_datum_bleibt_bearbeitbar(api, corrected):
    story = api.new_story()
    sql("UPDATE stories SET due_date = '0027-01-05' WHERE id = ?", story)
    api.call("PATCH", f"stories/{story}", {"title": "Neu", "points": 3})
    api.call("PATCH", f"stories/{story}", {"column_id": api.columns()["Fertig"]["id"]})
    api.call("POST", "order", {"kind": "board", "ids": [story], "moved": story,
                               "column_id": api.columns()["To do"]["id"]})
    assert (api.story(story)["title"], api.story(story)["due_date"]) == ("Neu", "0027-01-05")
    api.call("PATCH", f"stories/{story}", {"due_date": corrected})
    assert api.story(story)["due_date"] == corrected


def test_unteraufgabe_mit_haken_und_platz_anlegen(api, other):
    """So nimmt die Oberfläche ein Löschen zurück."""
    story, neighbour = api.new_story(), api.new_story()
    first, second = (api.call("POST", "subtasks", {"story_id": story, "title": title})["id"] for title in "ab")
    beside = api.call("POST", "subtasks", {"story_id": neighbour, "title": "c"})["id"]
    foreign = other.call("POST", "subtasks", {"story_id": other.new_story(), "title": "d"})["id"]

    def add(expect=200, **fields):
        return api.call("POST", "subtasks", {"story_id": story, "title": "neu", **fields}, expect=expect).get("id")

    middle = add(after=first, done=True)
    front = add(after=None)
    end = add(after=second)
    last = add()
    assert subtask_ids(api, story) == [front, first, middle, second, end, last]
    assert [sub["id"] for sub in api.state()["subtasks"] if sub["done"]] == [middle]
    for after, expect in ((beside, 400), (foreign, 404), (999999, 404), ("x", 400), (True, 400)):
        add(expect, after=after)
    add(400, done=1)
    assert subtask_ids(api, story) == [front, first, middle, second, end, last]
    assert subtask_ids(api, neighbour) == [beside]
