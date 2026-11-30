"""Multi-device mode (drishti.tenants): every device gets its own private data, live events and
reminders, and nothing leaks between devices."""
import hashlib
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from drishti.config import settings
from drishti.tenants import DeviceRouter
from drishti.timeutil import now_local

A = "device-aaaaaaaaaaaaaaaaaaaaaaaa"
B = "device-bbbbbbbbbbbbbbbbbbbbbbbb"


def hdr(key):
    return {"X-Drishti-Token": key}


@pytest.fixture
def router(tmp_path):
    return DeviceRouter(str(tmp_path / "devices"), run_scheduler=False)


def drain(ws, rounds=3):
    """Collect everything the server pushes, using ping/pong as a marker (never blocks forever)."""
    got = []
    for _ in range(rounds):
        time.sleep(0.15)
        ws.send_json({"type": "ping"})
        while True:
            msg = ws.receive_json()
            if msg.get("type") == "pong":
                break
            got.append(msg)
    return got


def test_devices_do_not_see_each_others_data(router):
    with TestClient(router) as c:
        r = c.post("/api/actions", headers=hdr(A), json={"tool": "create_contact", "args": {"name": "Rahul", "relationship": "son"}})
        assert r.status_code == 200 and r.json()["status"] == "succeeded"
        c.post("/api/onboarding", headers=hdr(A), json={"name": "Kamla", "language": "hi"})

        a = c.get("/api/state", headers=hdr(A)).json()
        b = c.get("/api/state", headers=hdr(B)).json()
        assert [x["name"] for x in a["data"]["contacts"]] == ["Rahul"]
        assert b["data"]["contacts"] == []
        assert a["user"]["name"] == "Kamla" and b["user"]["name"] == ""

        # Wiping one device leaves the other untouched.
        c.post("/api/data/wipe", headers=hdr(B), json={"confirm": "DELETE"})
        assert len(c.get("/api/state", headers=hdr(A)).json()["data"]["contacts"]) == 1


def test_missing_or_bad_keys_are_rejected_without_touching_disk(router, tmp_path):
    with TestClient(router) as c:
        assert c.get("/api/state").status_code == 401
        for bad in ["short", "../../etc/passwd-xxxxxxxxxxxx", "a" * 65, "has space xxxxxxxxxxxxxxxxxx"]:
            assert c.get("/api/state", headers=hdr(bad)).status_code == 401
        assert c.get("/api/health").status_code == 200  # health stays public
        with pytest.raises(Exception):
            with c.websocket_connect("/ws") as ws:
                ws.receive_json()
    assert not (tmp_path / "devices").exists() or list((tmp_path / "devices").iterdir()) == []


def test_live_events_only_reach_the_same_device(router):
    with TestClient(router) as c:
        with c.websocket_connect(f"/ws?key={A}") as wa, c.websocket_connect(f"/ws?key={B}") as wb:
            c.post("/api/actions", headers=hdr(A), json={"tool": "create_task", "args": {"title": "Water plants"}})
            got_a, got_b = drain(wa), drain(wb)
        assert any(m.get("type") == "changed" for m in got_a)
        assert got_b == []


def test_reminders_fire_only_on_their_own_device(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "scheduler_interval", 0.2)
    router = DeviceRouter(str(tmp_path / "devices"), run_scheduler=True)
    with TestClient(router) as c:
        with c.websocket_connect(f"/ws?key={A}") as wa, c.websocket_connect(f"/ws?key={B}") as wb:
            r = c.post("/api/actions", headers=hdr(A), json={"tool": "create_reminder", "args": {"title": "Pills", "due_at": "2099-01-01T08:00"}})
            assert r.json()["status"] == "succeeded", r.json()
            # Reminders cannot be created in the past, so make A's reminder due now, directly in A's database.
            db_a = router.devices[hashlib.sha256(A.encode()).hexdigest()[:32]].db
            past = (now_local(settings.timezone) - timedelta(minutes=1)).isoformat(timespec="seconds")
            db_a.execute("UPDATE reminders SET due_at = ?", (past,))
            deadline = time.time() + 5
            while time.time() < deadline and not c.get("/api/state", headers=hdr(A)).json()["data"]["notifications"]:
                time.sleep(0.1)
            assert c.get("/api/state", headers=hdr(A)).json()["data"]["notifications"], "scheduler did not fire"
            got_a, got_b = drain(wa), drain(wb)
        assert any(m.get("type") == "notification" for m in got_a)
        assert not any(m.get("type") in ("notification", "changed") for m in got_b)
        assert c.get("/api/state", headers=hdr(B)).json()["data"]["notifications"] == []


def test_devices_persist_across_restart(tmp_path):
    data = str(tmp_path / "devices")
    with TestClient(DeviceRouter(data, run_scheduler=False)) as c:
        c.post("/api/actions", headers=hdr(A), json={"tool": "create_note", "args": {"body": "Buy milk"}})
    with TestClient(DeviceRouter(data, run_scheduler=False)) as c:
        notes = c.get("/api/state", headers=hdr(A)).json()["data"]["notes"]
        assert len(notes) == 1
        assert c.get("/api/state", headers=hdr(B)).json()["data"]["notes"] == []


def test_device_limit(tmp_path):
    router = DeviceRouter(str(tmp_path / "devices"), max_devices=1, run_scheduler=False)
    with TestClient(router) as c:
        assert c.get("/api/state", headers=hdr(A)).status_code == 200
        assert c.get("/api/state", headers=hdr(B)).status_code == 503
        assert c.get("/api/state", headers=hdr(A)).status_code == 200  # existing device keeps working


def test_default_user_creation_survives_a_race():
    """A new device's first request and its scheduler's first tick can both create the default
    user at once. Simulate the other thread winning between the check and the insert."""
    from drishti.db import Database
    d = Database(":memory:")
    d.user()  # the "other thread" created the row
    real_one, calls = d.one, []

    def one_racing(sql, params=()):
        calls.append(sql)
        return None if len(calls) == 1 else real_one(sql, params)  # first check misses the row

    d.one = one_racing
    assert d.user()["id"] == 1
    d.close()
