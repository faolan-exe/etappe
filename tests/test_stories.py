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
