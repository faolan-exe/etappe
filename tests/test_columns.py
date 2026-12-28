from datetime import date

TODAY = date.today().isoformat()
SPRINT = {"name": "S", "goal": "", "start_date": "2026-01-01", "end_date": "2026-01-14"}


def names(api):
    return [column["name"] for column in api.state()["columns"]]


def test_new_user_starts_with_three_columns(api):
    assert names(api) == ["To do", "In Arbeit", "Fertig"]


def test_new_column_is_sorted_in_by_category(api):
    api.call("POST", "columns", {"name": "Test", "category": "doing"})
    api.call("POST", "columns", {"name": "Bereit", "category": "todo"})
    api.call("POST", "columns", {"name": "Archiv", "category": "done"})
    assert names(api) == ["To do", "Bereit", "In Arbeit", "Test", "Fertig", "Archiv"]


def test_story_takes_status_from_column(api):
    story = api.new_story()
    columns = api.columns()
    assert api.story(story)["column_id"] == columns["To do"]["id"]
    api.call("PATCH", f"stories/{story}", {"column_id": columns["Fertig"]["id"]})
    assert (api.story(story)["status"], api.story(story)["done_at"]) == ("done", TODAY)
    api.call("PATCH", f"stories/{story}", {"column_id": columns["In Arbeit"]["id"]})
    assert (api.story(story)["status"], api.story(story)["done_at"]) == ("doing", None)


def test_done_date_survives_move_between_done_columns(api):
    story = api.new_story(column_id=api.columns()["Fertig"]["id"])
    import db
    connection = db.connect()
    with connection:
        connection.execute("UPDATE stories SET done_at = '2026-01-05' WHERE id = ?", (story,))
    connection.close()
    archive = api.call("POST", "columns", {"name": "Archiv", "category": "done"})["id"]
    api.call("PATCH", f"stories/{story}", {"column_id": archive})
    assert api.story(story)["done_at"] == "2026-01-05"


def test_category_change_updates_stories(api):
    doing = api.columns()["In Arbeit"]["id"]
    story = api.new_story(column_id=doing)
    api.call("PATCH", f"columns/{doing}", {"category": "done"})
    assert (api.story(story)["status"], api.story(story)["done_at"]) == ("done", TODAY)


def test_last_open_and_done_column_are_kept(api):
    columns = api.columns()
    for name in ("To do", "Fertig"):
        path = f"columns/{columns[name]['id']}"
        api.call("DELETE", path, {"move_to": columns["In Arbeit"]["id"]}, expect=400)
        api.call("PATCH", path, {"category": "doing"}, expect=400)
    api.call("DELETE", f"columns/{columns['In Arbeit']['id']}", {"move_to": columns["To do"]["id"]})
    assert names(api) == ["To do", "Fertig"]


def test_delete_moves_stories(api):
    columns = api.columns()
    doing = columns["In Arbeit"]["id"]
    story = api.new_story(column_id=doing)
    api.call("DELETE", f"columns/{doing}", {}, expect=400)
    api.call("DELETE", f"columns/{doing}", {"move_to": doing}, expect=400)
    api.call("DELETE", f"columns/{doing}", {"move_to": columns["Fertig"]["id"]})
    assert api.story(story)["status"] == "done"


def test_limits(api):
    for limit, expect in ((0, 400), (1, 200), (99, 200), (100, 400), ("3", 400), (True, 400), (None, 200)):
        api.call("PATCH", f"columns/{api.columns()['In Arbeit']['id']}", {"wip_limit": limit}, expect=expect)
    api.call("POST", "columns", {"name": " ", "category": "doing"}, expect=400)
    api.call("POST", "columns", {"name": "x", "category": "quatsch"}, expect=400)
    for index in range(9):
        api.call("POST", "columns", {"name": str(index), "category": "doing"})
    api.call("POST", "columns", {"name": "zu viel", "category": "doing"}, expect=400)


def test_order_columns(api):
    ids = [column["id"] for column in api.state()["columns"]]
    api.call("POST", "order", {"kind": "columns", "ids": ids[::-1]})
    assert names(api) == ["Fertig", "In Arbeit", "To do"]


def test_drag_changes_column_and_sprint(api):
    story = api.new_story()
    doing = api.columns()["In Arbeit"]["id"]
    drop = {"kind": "board", "ids": [story], "moved": story}
    api.call("POST", "order", {**drop, "in_sprint": True}, expect=400)
    api.call("POST", "sprints", SPRINT)
    api.call("POST", "order", {**drop, "in_sprint": True, "column_id": doing})
    assert api.story(story)["sprint_id"] and api.story(story)["status"] == "doing"
    api.call("POST", "order", {**drop, "kind": "stories", "in_sprint": False})
    assert api.story(story)["sprint_id"] is None and api.story(story)["status"] == "doing"


def test_close_sprint_counts_every_done_column(api):
    archive = api.call("POST", "columns", {"name": "Archiv", "category": "done"})["id"]
    test = api.call("POST", "columns", {"name": "Test", "category": "doing"})["id"]
    api.call("POST", "sprints", SPRINT)
    api.new_story(column_id=archive, in_sprint=True)
    api.new_story(column_id=api.columns()["Fertig"]["id"], in_sprint=True)
    waiting = api.new_story(column_id=test, in_sprint=True)
    sprint = api.state()["sprints"][0]["id"]
    api.call("POST", f"sprints/{sprint}/close", {"carry": False})
    closed = api.state()["sprints"][0]
    assert (closed["done_count"], closed["total_count"]) == (2, 3)
    assert api.story(waiting)["sprint_id"] is None and api.story(waiting)["column_id"] == test


def test_columns_of_other_users_are_out_of_reach(api, other):
    foreign = other.columns()["Fertig"]["id"]
    own = api.columns()["In Arbeit"]["id"]
    story = api.new_story()
    api.call("PATCH", f"stories/{story}", {"column_id": foreign}, expect=404)
    api.call("POST", "order", {"kind": "board", "ids": [story], "moved": story, "column_id": foreign}, expect=404)
    api.call("PATCH", f"columns/{foreign}", {"name": "x"}, expect=404)
    api.call("DELETE", f"columns/{own}", {"move_to": foreign}, expect=404)
    assert api.story(story)["status"] == "todo"
