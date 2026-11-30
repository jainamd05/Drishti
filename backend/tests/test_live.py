"""The /live relay, driven against a fake Gemini Live session."""
import asyncio
from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from drishti.config import settings
from drishti.main import create_app


def message(**content):
    return types.LiveServerMessage(server_content=types.LiveServerContent(**content))


def call(name, args, cid="c1"):
    return types.LiveServerMessage(tool_call=types.LiveServerToolCall(
        function_calls=[types.FunctionCall(id=cid, name=name, args=args)]))


def done():
    return message(turn_complete=True)


class FakeSession:
    """Plays one scripted turn for every text the client sends."""

    def __init__(self, turns):
        self.turns, self.queue = list(turns), asyncio.Queue()
        self.audio, self.responses, self.system, self.tools = [], [], "", []

    async def send_realtime_input(self, *, audio=None, text=None, audio_stream_end=None):
        if audio:
            self.audio.append(audio)
        if text:
            for step in self.turns.pop(0):
                self.queue.put_nowait(step)

    async def send_tool_response(self, *, function_responses):
        self.responses.extend(function_responses)

    async def receive(self):
        while True:
            step = await self.queue.get()
            item = step(self) if callable(step) else step
            yield item
            if item.server_content and item.server_content.turn_complete:
                return


def client_for(db, session):
    app = create_app(db, run_scheduler=False, access_token="")

    @asynccontextmanager
    async def connect(system, tools):
        session.system, session.tools = system, tools
        yield session

    app.state.live_connect = connect
    return TestClient(app)


def until(ws, kind):
    """Collect messages up to and including the first one of this type; audio is kept as bytes."""
    seen = []
    while True:
        raw = ws.receive()
        assert raw["type"] == "websocket.send", raw
        if raw.get("bytes") is not None:
            seen.append(raw["bytes"])
            continue
        import json
        seen.append(json.loads(raw["text"]))
        if seen[-1]["type"] == kind:
            return seen


def test_audio_tools_and_transcripts_are_relayed(db):
    session = FakeSession([[
        call("create_task", {"title": "Buy milk"}),
        message(model_turn=types.Content(parts=[types.Part(inline_data=types.Blob(data=b"\x01\x02", mime_type="audio/pcm"))])),
        message(output_transcription=types.Transcription(text="Added.")),
        done(),
    ]])
    with client_for(db, session).websocket_connect("/live") as ws:
        conversation = until(ws, "ready")[-1]["conversation_id"]
        ws.send_bytes(b"\x00\x00" * 160)
        ws.send_json({"type": "text", "text": "add buy milk"})
        seen = until(ws, "turn_complete")

    assert b"\x01\x02" in seen
    assert any(isinstance(m, dict) and m.get("type") == "action" and m["status"] == "succeeded" for m in seen)
    assert session.audio[0].mime_type == "audio/pcm;rate=16000"
    assert session.responses[0].id == "c1" and session.responses[0].response["status"] == "succeeded"
    assert [t["title"] for t in db.query("SELECT title FROM tasks")] == ["Buy milk"]
    turns = db.query("SELECT role, text FROM conversation_turns WHERE conversation_id=? ORDER BY rowid", (conversation,))
    assert [(t["role"], t["text"]) for t in turns] == [("user", "add buy milk"), ("assistant", "Added.")]
    assert "<app_context>" in session.system
    assert "get_current_time" in [t["name"] for t in session.tools]


def test_confirmation_waits_for_the_users_next_turn(db):
    contact = {"name": "Ravi", "phone": "9876543210"}

    def confirm(cid):
        return lambda s: call("confirm_pending_action", {"operation_id": s.responses[0].response["operation_id"]}, cid)

    session = FakeSession([[call("create_contact", contact, "make"), done()]])
    with client_for(db, session).websocket_connect("/live") as ws:
        until(ws, "ready")
        ws.send_json({"type": "text", "text": "save Ravi"})
        until(ws, "turn_complete")
        contact_id = db.one("SELECT id FROM contacts")["id"]
        session.responses.clear()

        # Model tries to ask and confirm inside the same turn: refused.
        session.turns.append([call("delete_contact", {"id": contact_id}, "ask")])
        ws.send_json({"type": "text", "text": "delete Ravi"})
        pending = until(ws, "pending")[-1]["pending"]
        assert [p["tool"] for p in pending] == ["delete_contact"]
        session.queue.put_nowait(confirm("early")(session))
        until(ws, "pending")
        assert session.responses[-1].response["status"] == "failed"
        assert db.one("SELECT id FROM contacts")
        session.queue.put_nowait(done())
        until(ws, "turn_complete")

        # After the user answers, the same confirmation goes through.
        session.turns.append([confirm("late"), done()])
        ws.send_json({"type": "text", "text": "yes"})
        until(ws, "turn_complete")
    assert session.responses[-1].response["status"] == "succeeded"
    assert not db.query("SELECT id FROM contacts")


def test_clock_tool(db):
    session = FakeSession([[call("get_current_time", {}), done()]])
    with client_for(db, session).websocket_connect("/live") as ws:
        until(ws, "ready")
        ws.send_json({"type": "text", "text": "time?"})
        until(ws, "turn_complete")
    assert session.responses[0].response["now"].startswith("20")


def test_quiet_session_is_closed(db, monkeypatch):
    monkeypatch.setattr(settings, "live_idle_seconds", 0.2)
    with client_for(db, FakeSession([])).websocket_connect("/live") as ws:
        until(ws, "ready")
        assert until(ws, "ended")[-1]["reason"] == "idle"


def test_unavailable_without_gemini(db, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "local")
    with TestClient(create_app(db, run_scheduler=False, access_token="")).websocket_connect("/live") as ws:
        assert ws.receive_json()["type"] == "error"


@pytest.mark.parametrize("text, expected", [("429 RESOURCE_EXHAUSTED", "usage limit"), ("boom", "stopped")])
def test_connection_failure_is_reported(db, text, expected):
    app = create_app(db, run_scheduler=False, access_token="")

    @asynccontextmanager
    async def connect(system, tools):
        raise RuntimeError(text)
        yield

    app.state.live_connect = connect
    with TestClient(app).websocket_connect("/live") as ws:
        assert expected in ws.receive_json()["error"]
