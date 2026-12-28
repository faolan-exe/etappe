from conftest import sql


def test_reihenfolge_im_board_und_im_epic_sind_unabhaengig(api):
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    a, b, c = (api.call("POST", "stories", {"epic_id": epic, "title": t})["id"] for t in "abc")
    api.call("POST", "order", {"kind": "board", "ids": [c, a, b]})
    board = [s["id"] for s in sorted(api.state()["stories"], key=lambda s: s["board_position"])]
    assert (board, [s["id"] for s in api.state()["stories"]]) == ([c, a, b], [a, b, c])
    api.call("PATCH", f"stories/{c}", {"column_id": api.columns()["In Arbeit"]["id"]})
    assert max(api.state()["stories"], key=lambda s: s["board_position"])["id"] == c


def test_ziehen_zwischen_fertig_spalten_behaelt_datum(api):
    story = api.new_story(column_id=api.columns()["Fertig"]["id"])
    sql("UPDATE stories SET done_at = '2026-01-05' WHERE id = ?", story)
    archive = api.call("POST", "columns", {"name": "Archiv", "category": "done"})["id"]
    api.call("POST", "order", {"kind": "board", "ids": [story], "moved": story, "column_id": archive})
    assert api.story(story)["done_at"] == "2026-01-05"


def test_epic_ziehen_aendert_status(api):
    epic = api.call("POST", "epics", {"title": "E"})["id"]
    api.call("POST", "order", {"kind": "epics", "ids": [epic], "moved": epic, "status": "focus"})
    assert api.state()["epics"][0]["status"] == "focus"
