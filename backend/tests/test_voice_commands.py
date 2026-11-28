import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from drishti.agent import providers
from drishti.agent.orchestrator import run_turn, tool_definitions
from drishti.config import settings
from drishti.main import create_app


def test_required_tool_arguments_exist_in_schema():
    def verify(schema):
        if isinstance(schema, list):
            for item in schema:
                verify(item)
        elif isinstance(schema, dict):
            assert set(schema.get("required", [])) <= schema.get("properties", {}).keys()
            for child in schema.values():
                verify(child)

    for tool in tool_definitions():
        verify(tool["input_schema"])
    task = next(t for t in tool_definitions() if t["name"] == "create_task")
    assert task["input_schema"]["properties"]["title"]["type"] == "string"


@pytest.fixture
def local(db, monkeypatch):
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(settings, "llm_provider", "")
    monkeypatch.setattr(providers, "_provider", None)
    with TestClient(create_app(db, run_scheduler=False, access_token="")) as client:
        assert client.get("/api/health").json()["ai"]["provider"] == "local"
        yield client


def test_keyless_voice_over_websocket(local):
    with local.websocket_connect("/ws") as ws:
        ws.send_json({"type": "utterance", "text": "काम जोड़ो दूध लाना", "turn_ref": "spoken"})
        while (event := ws.receive_json())["type"] != "reply":
            pass
    assert event["language"] == "hi" and "दूध लाना" in event["text"]
    assert event["actions"][0]["status"] == "succeeded"
    assert local.get("/api/state").json()["data"]["tasks"][0]["title"] == "दूध लाना"


@pytest.mark.parametrize("text,tool", [
    ("Open contacts.", "navigate"), ("સંપર્કો ખોલો", "navigate"),
    ("नोंद लिहा दूध आणायचे आहे", "create_note"),
    ("Remind me in 10 minutes to drink water", "create_reminder"),
    ("१० मिनट बाद पानी पीने की याद दिलाओ", "create_reminder"),
])
def test_keyless_rest_turn(local, text, tool):
    reply = local.post("/api/agent/turn", json={"text": text}).json()["reply"]
    assert [(a["tool"], a["status"]) for a in reply["actions"]] == [(tool, "succeeded")]


def test_unknown_command_gives_examples(local):
    reply = local.post("/api/agent/turn", json={"text": "Tell me a story"}).json()["reply"]
    assert not reply["actions"] and "open contacts" in reply["text"]


def test_initial_cloud_failure_can_still_complete_command(db):
    class Unreachable(providers.Session):
        async def send_user(self, text):
            raise providers.ProviderError("Unavailable")

    class Provider(providers.Provider):
        def session(self, system, tools):
            return Unreachable()

    async def turn():
        return [event async for event in run_turn(db, "Add a task buy milk", provider=Provider())]

    reply = asyncio.run(turn())[-1]
    assert reply["actions"][0]["status"] == "succeeded"
    assert db.query("SELECT title FROM tasks") == [{"title": "buy milk"}]


def test_gemini_rechecks_unexecuted_action_without_replaying_tools():
    context = {"user": {"preferred_language": "Hindi"}}
    request = "काम जोड़ो दूध लाना"
    promise = providers.LLMResponse(text="मैं काम जोड़ रही हूँ।")
    action = providers.LLMResponse(tool_calls=[providers.ToolCall("t", "create_task", {"title": "दूध लाना"})])
    session = providers.GeminiSession.__new__(providers.GeminiSession)

    session.send_user = AsyncMock(side_effect=[promise, action])
    assert asyncio.run(session.begin_turn(context, request)) == action
    assert session.send_user.await_count == 2

    session.send_user = AsyncMock(return_value=promise)
    assert "नहीं कर पाई" in asyncio.run(session.begin_turn(context, request)).text

    session.send_user = AsyncMock(return_value=action)
    assert asyncio.run(session.begin_turn(context, request)) == action
    session.send_user.assert_awaited_once()
