"""The real Claude adapter, exercised against a mocked HTTP transport (no network, no key)."""
import asyncio
import json

import anthropic
import httpx2

from drishti.agent import providers
from drishti.agent.orchestrator import tool_definitions
from drishti.agent.prompts import SYSTEM_PROMPT


def _provider(handler, use_fallbacks=True):
    p = providers.AnthropicProvider.__new__(providers.AnthropicProvider)
    p.client = anthropic.AsyncAnthropic(api_key="test", max_retries=0,
                                        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler)))
    p.use_fallbacks = use_fallbacks
    return p


def _message(content, stop):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": content,
            "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 5}}


def test_claude_request_shape_and_tool_loop():
    sent = []

    def handler(req):
        sent.append((req.headers, json.loads(req.content)))
        if len(sent) == 1:
            return httpx2.Response(200, json=_message([{"type": "thinking", "thinking": "", "signature": "sig"},
                                                      {"type": "tool_use", "id": "tu1", "name": "create_task", "input": {"title": "Buy milk"}}], "tool_use"))
        return httpx2.Response(200, json=_message([{"type": "text", "text": "Added buy milk."}], "end_turn"))

    async def go():
        s = _provider(handler).session(SYSTEM_PROMPT, tool_definitions())
        r = await s.send_user("add buy milk")
        assert r.stop == "tool_use" and r.tool_calls[0].name == "create_task" and r.tool_calls[0].input == {"title": "Buy milk"}
        r2 = await s.send_tool_results([(r.tool_calls[0], {"status": "failed", "error": "x"})])
        assert r2.text == "Added buy milk."

    asyncio.run(go())
    headers, body = sent[0]
    assert headers["anthropic-beta"] == "server-side-fallback-2026-07-01" and body["fallbacks"] == "default"
    assert body["thinking"] == {"type": "adaptive"} and body["output_config"]["effort"] in ("low", "medium", "high", "xhigh", "max")
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert {t["name"] for t in body["tools"]} >= {"create_contact", "confirm_pending_action", "update_interface"}
    follow = sent[1][1]["messages"]
    assert [m["role"] for m in follow] == ["user", "assistant", "user"]
    assert [b["type"] for b in follow[1]["content"]] == ["thinking", "tool_use"]  # thinking passed back unchanged
    assert follow[2]["content"][0]["is_error"] is True


def test_refusal_and_fallback_rejection_and_auth_error():
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        if "fallbacks" in calls[-1]:
            return httpx2.Response(400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "fallbacks not supported"}})
        return httpx2.Response(200, json=_message([], "refusal"))

    p = _provider(handler)
    r = asyncio.run(p.session("s", []).send_user("x"))
    assert r.stop == "refusal" and p.use_fallbacks is False and "fallbacks" not in calls[-1]

    def denied(req):
        return httpx2.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "bad key"}})

    try:
        asyncio.run(_provider(denied).session("s", []).send_user("x"))
        raise AssertionError("expected ProviderError")
    except providers.ProviderError as exc:
        assert "ANTHROPIC_API_KEY" in str(exc)
