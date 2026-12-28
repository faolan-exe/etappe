from conftest import iso


def test_heute_faellig_ist_nicht_ueberfaellig(api, open_page):
    api.new_story(due_date=iso(0))
    api.new_story(due_date=iso(-1))
    page = open_page()
    assert page.evaluate("state.stories.map(isOverdue)") == [False, True]


def test_ausgeblendete_behalten_ihren_platz(api, open_page):
    page = open_page()
    assert page.evaluate("mergeOrder([1, 2, 3, 4, 5], [1, 5, 3], 5)") == [1, 5, 2, 3, 4]
    assert page.evaluate("mergeOrder([1, 2, 3], [3, 1], 3)") == [3, 1, 2]
    assert page.evaluate("mergeOrder([1, 2], [9], 9)") == [1, 2, 9]


def test_burndown_zaehlt_am_tag_der_fertigstellung(api, open_page):
    page = open_page()
    points = page.evaluate("""burndownPoints({ start_date: "2026-01-01", end_date: "2026-01-03" },
        [{ done_at: "2026-01-02" }, { done_at: null }], "2026-01-10").map((point) => point.left)""")
    assert points == [2, 2, 1, 1]


def test_epic_ziehen_oeffnet_es_nicht(api, open_page):
    api.call("POST", "epics", {"title": "E"})
    page = open_page()
    card = page.locator(".card.epic").bounding_box()
    goal = page.locator(".col").first.bounding_box()
    page.mouse.move(card["x"] + 80, card["y"] + 60)
    page.mouse.down()
    page.mouse.move(goal["x"] + 80, goal["y"] + 80, steps=12)
    page.wait_for_timeout(200)
    with page.expect_response("**/api/order"):
        page.mouse.up()
    page.wait_for_timeout(400)
    assert api.state()["epics"][0]["status"] == "focus"
    assert not page.url.endswith(f"/epic/{api.state()['epics'][0]['id']}")
