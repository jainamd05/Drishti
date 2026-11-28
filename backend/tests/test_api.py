from fastapi.testclient import TestClient

from drishti.db import Database
from drishti.main import create_app


def client(db):
    return TestClient(create_app(db, run_scheduler=False))


def test_onboarding_builds_personalised_home(db):
    c = client(db)
    r = c.post("/api/onboarding", json={"name": "Kamla", "language": "hi", "simple_mode": True, "larger_text": True,
                                        "contacts": [{"name": "Rahul", "relationship": "son", "phone": "9876543210"}],
                                        "followup_rule": True, "morning_briefing": "08:00"})
    assert r.status_code == 200, r.text
    s = c.get("/api/state").json()
    assert s["user"]["onboarded"] and s["user"]["language"] == "hi"
    assert s["ui"]["config"]["navigation"]["mode"] == "simple"
    assert s["ui"]["config"]["appearance"]["button_scale"] >= 1.25
    assert s["data"]["contacts"][0]["pinned"] is True
    assert len(s["data"]["automation_rules"]) == 2


def test_touch_actions_confirm_and_history(db):
    c = client(db)
    r = c.post("/api/actions", json={"tool": "create_task", "args": {"title": "Water plants"}}).json()
    assert r["status"] == "succeeded"
    d = c.post("/api/actions", json={"tool": "delete_task", "args": {"id": r["data"]["id"]}}).json()
    assert d["status"] == "needs_confirmation"
    assert c.get("/api/state").json()["pending"][0]["operation_id"] == d["operation_id"]
    assert c.post(f"/api/actions/{d['operation_id']}/confirm", json={}).json()["status"] == "succeeded"
    hist = c.get("/api/history").json()
    assert [h["tool"] for h in hist][:2] == ["delete_task", "create_task"]
    u = c.post("/api/actions", json={"tool": "undo_last_action", "args": {}}).json()
    assert u["status"] == "succeeded"
    assert c.get("/api/state").json()["data"]["tasks"][0]["title"] == "Water plants"


def test_notification_actions(db):
    from drishti.scheduler import tick
    from datetime import datetime
    c = client(db)
    c.post("/api/actions", json={"tool": "create_reminder", "args": {"title": "Pills", "due_at": "2099-01-01T08:00"}})
    n = tick(db, datetime(2099, 1, 1, 8, 0))[0]
    r = c.post(f"/api/notifications/{n['id']}/act", json={"action": "done"}).json()
    assert r["status"] == "succeeded"
    assert db.get("notifications", n["id"])["status"] == "done"


def test_persistence_across_restart(tmp_path):
    path = str(tmp_path / "d.db")
    db1 = Database(path)
    c = client(db1)
    c.post("/api/onboarding", json={"name": "Kamla", "language": "gu"})
    c.post("/api/actions", json={"tool": "create_contact", "args": {"name": "Rahul", "relationship": "son"}})
    c.post("/api/actions", json={"tool": "update_interface", "args": {"preset": "simple"}})
    db1.close()
    s = client(Database(path)).get("/api/state").json()
    assert s["user"]["language"] == "gu"
    assert s["data"]["contacts"][0]["name"] == "Rahul"
    assert s["data"]["memories"][0]["kind"] == "relationship"
    assert s["ui"]["config"]["navigation"]["mode"] == "simple"


def test_static_app_served(db):
    c = client(db)
    assert c.get("/").status_code == 200
    assert c.get("/js/app.js").status_code == 200
    assert c.get("/api/tools").json()


def test_access_token_protects_api_and_ws(db):
    from starlette.websockets import WebSocketDisconnect
    c = TestClient(create_app(db, run_scheduler=False, access_token="s3cret"))
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/state").status_code == 401
    assert c.get("/api/state", headers={"X-Drishti-Token": "s3cret"}).status_code == 200
    assert c.get("/").status_code == 200  # the page itself loads and asks for the key
    try:
        with c.websocket_connect("/ws?key=wrong") as ws:
            ws.receive_text()
        raise AssertionError("expected rejection")
    except WebSocketDisconnect:
        pass
    with c.websocket_connect("/ws?key=s3cret") as ws:
        ws.send_text('{"type":"ping"}')
        assert '"pong"' in ws.receive_text()
