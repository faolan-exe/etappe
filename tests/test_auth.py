import time

from conftest import PASSWORD, SPRINT, sql

import main

HEAD = {"X-Etappe": "1"}


def login(password=PASSWORD, name="eins", ip="10.0.0.1"):
    client = main.app.test_client()
    answer = client.post("/api/login", json={"username": name, "password": password}, headers=HEAD,
                         environ_overrides={"REMOTE_ADDR": ip})
    return client, answer.status_code


def test_ohne_header_oder_mit_fremder_herkunft_abgelehnt(api):
    send = api.client.post
    assert send("/api/epics", json={"title": "x"}).status_code == 403
    assert send("/api/epics", json={"title": "x"}, headers={**HEAD, "Origin": "http://boese.test"}).status_code == 403
    assert send("/api/epics", json={"title": "x"}, headers={**HEAD, "Origin": "http://localhost"}).status_code == 200


def test_ohne_anmeldung_401(api):
    client = main.app.test_client()
    assert client.get("/api/state").status_code == 401
    assert client.get("/api/export").status_code == 401


def test_zustand_und_export_zeigen_nur_eigenes(api, other):
    story = other.new_story()
    other.call("POST", "subtasks", {"story_id": story, "title": "geheim"})
    other.call("POST", "sprints", SPRINT)
    for path in ("state", "export"):
        found = api.call("GET", path)
        assert not any(found[key] for key in ("epics", "stories", "subtasks", "sprints"))
        assert len(found["columns"]) == 3


def test_sperre_genau_nach_acht_fehlversuchen(api):
    assert [login("falsch-falsch")[1] for _ in range(9)] == [401] * 8 + [429]
    assert login()[1] == 429
    assert login(ip="10.0.0.2")[1] == 200


def test_abgelaufene_sitzung_gilt_nicht(api):
    sql("UPDATE sessions SET expires_at = ?", int(time.time()) - 1)
    api.call("GET", "state", expect=401)


def test_abmelden_beendet_die_sitzung_auf_dem_server(api):
    cookie = api.client.get_cookie("etappe").value
    api.call("POST", "logout", {})
    api.client.set_cookie("etappe", cookie)
    api.call("GET", "state", expect=401)


def test_passwortwechsel(api):
    second, _ = login()
    api.call("POST", "password", {"current": "falsch-falsch", "new": "x" * 12}, expect=400)
    api.call("POST", "password", {"current": PASSWORD, "new": "x" * 11}, expect=400)
    api.call("POST", "password", {"current": PASSWORD, "new": "x" * 12})
    assert second.get("/api/state").status_code == 401
    api.call("GET", "state")
    assert login("x" * 12)[1] == 200
