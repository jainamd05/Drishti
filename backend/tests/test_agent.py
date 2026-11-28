"""Integration tests of the voice pipeline with a scripted stand-in for the LLM.

The script decides which tools are called (as a model would); everything after that — context,
validation, confirmation, idempotency, execution, memory, reply — is the real code path.
"""
import asyncio
import json

from fastapi.testclient import TestClient

from drishti import executor
from drishti.agent.orchestrator import run_turn
from drishti.agent.providers import LLMResponse, ScriptedProvider, ToolCall, set_provider
from drishti.main import create_app


def say(text):
    return lambda log: LLMResponse(text=text)


def call(*calls):
    return lambda log: LLMResponse(tool_calls=[ToolCall(f"c{i}", n, a) for i, (n, a) in enumerate(calls)], stop="tool_use")


def dyn(fn):
    """A step computed from earlier tool results (like a model reading them)."""
    return lambda log: fn(log)


def results(log):
    return [res for kind, payload in log if kind == "tool_results" for _, res in payload]


def turn(db, text, script, **kw):
    provider = ScriptedProvider(script)
    events = asyncio.run(_collect(db, text, provider, **kw))
    return events, provider


async def _collect(db, text, provider, **kw):
    return [e async for e in run_turn(db, text, provider=provider, **kw)]


def test_multi_intent_with_missing_detail(db):
    text = "मेरे बेटे राहुल का नंबर 98765 43210 सेव करो, रोज़ सुबह 8 बजे दवाई की याद दिलाना, और डॉक्टर की अपॉइंटमेंट लगाओ"
    events, p = turn(db, text, [
        call(("create_contact", {"name": "Rahul", "name_local": "राहुल", "phone": "98765 43210", "relationship": "son"}),
             ("create_reminder", {"title": "दवाई", "due_at": "2099-01-01T08:00", "recurrence": {"freq": "daily"}})),
        say("राहुल का नंबर सेव हो गया और रोज़ सुबह 8 बजे दवाई की याद दिलाऊँगी। डॉक्टर की अपॉइंटमेंट किस दिन और किस समय है?"),
    ])
    reply = events[-1]
    assert reply["type"] == "reply" and "किस दिन" in reply["text"]
    assert [a["status"] for a in reply["actions"]] == ["succeeded", "succeeded"]
    assert db.query("SELECT relationship FROM contacts") == [{"relationship": "son"}]
    assert db.query("SELECT content FROM memories") == [{"content": "Rahul is the user's son"}]
    assert db.one("SELECT recurrence FROM reminders")["recurrence"]["freq"] == "daily"
    # the model received structured app context with the current time
    first_user = p.log[0][1]
    assert "<app_context>" in first_user and '"now"' in first_user


def test_context_reference_to_selected_contact(db):
    c = executor.execute(db, "create_contact", {"name": "Rahul", "phone": "9876543210", "relationship": "son"})["data"]
    ctx = {"screen": "contacts", "selected_ids": [c["id"]], "visible_items": [{"n": 1, "type": "contact", "id": c["id"], "title": "Rahul"}]}
    seen = {}

    def step(log):
        msg = log[0][1]
        seen["ctx"] = json.loads(msg.split("<app_context>\n")[1].split("\n</app_context>")[0])
        cid = seen["ctx"]["screen"]["selected_ids"][0]
        return LLMResponse(tool_calls=[ToolCall("1", "update_contact", {"contact_id": cid, "nicknames": ["Rahu"]})], stop="tool_use")

    events, _ = turn(db, "इस कॉन्टैक्ट का निकनेम राहु रखो", [step, say("ठीक है।")], client_ctx=ctx)
    assert seen["ctx"]["screen"]["current"] == "contacts"
    assert db.get("contacts", c["id"])["nicknames"] == ["Rahu"]


def test_confirmation_then_spoken_correction_then_yes(db):
    c = executor.execute(db, "create_contact", {"name": "Rahul", "phone": "9876543210"})["data"]
    events, _ = turn(db, "Rahul ko message bhejo ki main 5 baje aaungi", [
        call(("contact_person", {"contact_id": c["id"], "channel": "whatsapp", "message": "Main 5 baje aaungi"})),
        say("Rahul ko WhatsApp par 'Main 5 baje aaungi' bhejun?"),
    ], conversation_id="conv1")
    pending = events[-1]["pending"]
    assert len(pending) == 1 and pending[0]["tool"] == "contact_person"
    op = pending[0]["operation_id"]
    assert any(e.get("state") == "awaiting_confirmation" for e in events)

    turn(db, "nahi, 6 baje", [call(("amend_pending_action", {"operation_id": op, "changes": {"message": "Main 6 baje aaungi"}})),
                              say("6 baje kar diya. Bhejun?")], conversation_id="conv1")
    assert "6 baje" in executor.pending_actions(db)[0]["summary"]

    events, _ = turn(db, "haan", [call(("confirm_pending_action", {"operation_id": op})), say("WhatsApp khul raha hai, wahan send dabaiye.")],
                     conversation_id="conv1")
    action = events[-1]["actions"][0]
    assert action["status"] == "succeeded"
    assert "6%20baje" in events[-1]["client_actions"][0]["url"]
    assert executor.pending_actions(db) == []


def test_correction_updates_instead_of_duplicating(db):
    def fix(log):
        rid = results(log)[0]["data"]["id"]
        return LLMResponse(tool_calls=[ToolCall("2", "update_reminder", {"reminder_id": rid, "due_at": "2099-01-01T09:00"})], stop="tool_use")
    turn(db, "remind me at 8, no wait, 9", [call(("create_reminder", {"title": "walk", "due_at": "2099-01-01T08:00"})), fix, say("Done, 9 o'clock.")])
    assert db.query("SELECT due_at FROM reminders") == [{"due_at": "2099-01-01T09:00"}]


def test_retried_turn_does_not_duplicate(db):
    script = lambda: [call(("create_task", {"title": "Call plumber"})), say("Added.")]
    turn(db, "add a task to call the plumber", script(), turn_id="t-1", conversation_id="c")
    events, _ = turn(db, "add a task to call the plumber", script(), turn_id="t-1", conversation_id="c")
    assert len(db.query("SELECT * FROM tasks")) == 1
    assert events[-1]["actions"][0]["status"] == "duplicate"


def test_repeated_identical_utterance_is_deduplicated(db):
    script = lambda: [call(("create_task", {"title": "Buy milk"})), say("Added.")]
    turn(db, "add buy milk", script(), conversation_id="c2")
    turn(db, "add buy milk", script(), conversation_id="c2")  # speech engine repeated the final result
    assert len(db.query("SELECT * FROM tasks")) == 1


def test_partial_failure_is_reported_honestly(db):
    events, p = turn(db, "add task pay rent and call Suresh", [
        call(("create_task", {"title": "Pay rent"}), ("contact_person", {"contact_id": "nobody", "channel": "call"})),
        say("I added 'Pay rent'. I couldn't find Suresh in your contacts."),
    ])
    statuses = [a["status"] for a in events[-1]["actions"]]
    assert statuses == ["succeeded", "failed"]  # nothing impossible is left waiting for confirmation
    assert executor.pending_actions(db) == []
    assert db.query("SELECT title FROM tasks") == [{"title": "Pay rent"}]
    # the failed lookup never produced a dial action
    assert not events[-1]["client_actions"]


def test_failed_tool_result_is_marked_error_for_model(db):
    events, p = turn(db, "remind me tomorrow", [call(("create_reminder", {"title": "x", "due_at": "2099-01-02"})), say("What time?")])
    res = results(p.log)[0]
    assert res["status"] == "failed" and "time is needed" in res["error"]
    assert db.query("SELECT * FROM reminders") == []


def test_interface_language_change_by_voice(db):
    turn(db, "Marathi madhe bol", [call(("update_preferences", {"language": "mr"})), say("आता मी मराठीत बोलेन.")])
    assert db.user()["language"] == "mr"


def test_no_provider_is_explicit(db):
    set_provider(None)
    from drishti.agent import providers
    providers._provider = None
    events = asyncio.run(_collect_none(db))
    assert events[-1]["offline"] is True and events[-1]["error"]


async def _collect_none(db):
    from drishti.config import settings
    old = settings.llm_provider
    settings.llm_provider = "none"
    try:
        return [e async for e in run_turn(db, "hello")]
    finally:
        settings.llm_provider = old


def test_websocket_turn_and_events(db):
    set_provider(ScriptedProvider([call(("navigate", {"screen": "contacts"})), say("Opening contacts.")]))
    try:
        with TestClient(create_app(db, run_scheduler=False)) as client, client.websocket_connect("/ws") as ws:
            ws.send_text(json.dumps({"type": "utterance", "text": "open contacts", "turn_ref": "r1", "context": {"screen": "home"}}))
            seen = []
            while True:
                msg = json.loads(ws.receive_text())
                seen.append(msg)
                if msg["type"] == "reply":
                    break
            assert seen[-1]["text"] == "Opening contacts."
            assert seen[-1]["client_actions"] == [{"type": "navigate", "screen": "contacts", "select_id": None}]
            assert any(m.get("state") == "processing" for m in seen)
    finally:
        set_provider(None)


def test_same_text_with_new_turn_ids_is_deduplicated(db):
    # The browser sends a fresh turn id with every submit; a speech engine repeating its final
    # result must still not create the task twice.
    script = lambda: [call(("create_task", {"title": "Buy milk"})), say("Added.")]
    turn(db, "add buy milk", script(), conversation_id="c3", turn_id="client-a")
    turn(db, "add buy milk", script(), conversation_id="c3", turn_id="client-b")
    assert len(db.query("SELECT * FROM tasks")) == 1
