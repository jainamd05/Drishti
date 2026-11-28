"""Turns one user utterance into executed actions and a spoken reply.

Pipeline: context assembly → LLM (intent, decomposition, tool selection) → executor
(validation, permissions, confirmation, idempotency, execution, verification, memory) →
reply. Read-only tool calls from one model step run in parallel; changes run in order.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import datetime, timedelta
from typing import Any, AsyncIterator
from zoneinfo import ZoneInfo

from .. import executor
from ..config import settings
from ..db import Database, local_now, new_id, now_iso
from ..memory import relevant_memories
from ..tools import registry
from ..tools.builtin import norm
from ..uiconfig import current_ui
from .prompts import META_TOOLS, SYSTEM_PROMPT
from .commands import CommandSession
from .providers import Provider, ProviderError, ToolCall, get_provider

MAX_STEPS = 8
LANG_NAMES = {"en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati"}
FAILED = ("failed", "invalid", "forbidden", "unknown_tool")


_TOOL_DEFS: list[dict[str, Any]] | None = None


def tool_definitions() -> list[dict[str, Any]]:
    """Built once: a stable, deterministic tool list also keeps the prompt cache warm."""
    global _TOOL_DEFS
    if _TOOL_DEFS is not None:
        return _TOOL_DEFS
    tools = [{"name": t.name, "description": t.description + (" [Needs user confirmation.]" if t.requires_confirmation else ""),
              "input_schema": t.json_schema()} for t in registry.all()]
    _TOOL_DEFS = tools + META_TOOLS
    return _TOOL_DEFS


def detect_language(text: str, preferred: str) -> str:
    if re.search(r"[઀-૿]", text):
        return "gu"
    if re.search(r"[ऀ-ॿ]", text):
        return "mr" if preferred == "mr" else "hi"
    return "en"


# ---- conversation records (short-term only) ---------------------------------

def ensure_conversation(db: Database, conversation_id: str | None, language: str) -> str:
    if conversation_id and db.get("conversations", conversation_id):
        db.update("conversations", conversation_id, {"last_active_at": now_iso()})
        return conversation_id
    cid = conversation_id or new_id()
    db.insert("conversations", {"id": cid, "language": language, "started_at": now_iso(), "last_active_at": now_iso()})
    return cid


def recent_turns(db: Database, conversation_id: str, limit: int = 10) -> list[dict[str, Any]]:
    rows = db.query("SELECT role, text, created_at FROM conversation_turns WHERE conversation_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?",
                    (conversation_id, limit))
    return list(reversed(rows))


def purge_old_turns(db: Database) -> None:
    """Conversation text is short-term context, not memory: it is dropped after 24 hours."""
    cutoff = (local_now() - timedelta(hours=24)).isoformat()
    db.execute("DELETE FROM conversation_turns WHERE created_at < ?", (cutoff,))


# ---- context -----------------------------------------------------------------

def build_context(db: Database, utterance: str, client_ctx: dict[str, Any], conversation_id: str,
                  turn_time: str) -> dict[str, Any]:
    user = db.user()
    # Anchor relative reminders to the original utterance even if its transcript is retried.
    now = datetime.fromisoformat(turn_time).replace(tzinfo=ZoneInfo(settings.timezone)).astimezone(ZoneInfo(user["timezone"]))
    pending = [{"operation_id": p["operation_id"], "tool": p["tool"], "summary": p["summary"], "args": p["args"]}
               for p in executor.pending_actions(db)]
    ui = current_ui(db)
    contacts = db.query("SELECT id, name, name_local, relationship, nicknames, pinned, phone != '' AS has_phone FROM contacts ORDER BY pinned DESC, name LIMIT 40")
    return {
        "now": now.strftime("%Y-%m-%dT%H:%M") + f" ({now.strftime('%A')})",
        "timezone": user["timezone"],
        "user": {"name": user["name"], "preferred_language": LANG_NAMES.get(user["language"], "English"),
                 "city": user["prefs"].get("city"), "quiet_hours": user["prefs"].get("quiet_hours")},
        "screen": {
            "current": client_ctx.get("screen", "home"),
            "selected_ids": client_ctx.get("selected_ids", []),
            "visible_items": client_ctx.get("visible_items", [])[:30],
            "open_dialog": client_ctx.get("dialog"),
            "available_screens": ui["config"]["navigation"]["items"],
        },
        "pending_actions_awaiting_confirmation": pending,
        "contacts_overview": contacts,
        "relevant_memories": [{"id": m["id"], "kind": m["kind"], "content": m["content"]} for m in relevant_memories(db, utterance)],
        "interface": {"version": ui["version"], "home_components": [c["type"] for c in ui["config"]["home"]],
                      "appearance": ui["config"]["appearance"], "navigation_mode": ui["config"]["navigation"]["mode"]},
        "recent_conversation": [{"role": t["role"], "text": t["text"]} for t in recent_turns(db, conversation_id)],
    }


def operation_id_for(turn_id: str, call: ToolCall) -> str:
    """Same turn + same tool + same arguments → same operation id, so a retried request
    (network hiccup, repeated voice result) can never perform an action twice."""
    payload = json.dumps({"turn": turn_id, "tool": call.name, "args": call.input}, sort_keys=True, ensure_ascii=False, default=str)
    return "v" + hashlib.sha1(payload.encode()).hexdigest()[:20]


# ---- the turn ----------------------------------------------------------------

async def run_turn(db: Database, utterance: str, *, client_ctx: dict[str, Any] | None = None,
                   conversation_id: str | None = None, turn_id: str | None = None,
                   provider: Provider | None = None) -> AsyncIterator[dict[str, Any]]:
    client_ctx = client_ctx or {}
    utterance = utterance.strip()[:2000]
    user = db.user()
    lang = detect_language(utterance, user["language"])
    conversation_id = ensure_conversation(db, conversation_id, user["language"])

    # Repeated identical utterance within 20s (e.g. a speech engine sending a final result twice)
    # reuses the previous turn id, so its actions dedupe instead of running again.
    last = db.one("SELECT * FROM conversation_turns WHERE conversation_id=? AND role='user' ORDER BY created_at DESC, rowid DESC LIMIT 1", (conversation_id,))
    if last and norm(last["text"]) == norm(utterance) and datetime.fromisoformat(last["created_at"]) > local_now() - timedelta(seconds=20):
        turn_id = last["id"]
    elif not turn_id:
        turn_id = new_id()

    provider = provider or get_provider()
    yield {"type": "state", "state": "processing", "conversation_id": conversation_id, "turn_id": turn_id}

    if provider is None:
        from .providers import provider_status
        yield {"type": "reply", "text": "", "error": provider_status()["error"], "offline": True,
               "conversation_id": conversation_id, "language": lang, "actions": [], "pending": []}
        return

    previous = db.get("conversation_turns", turn_id)
    turn_time = previous["created_at"] if previous else now_iso()
    context = build_context(db, utterance, client_ctx, conversation_id, turn_time)
    if not previous:
        db.insert("conversation_turns", {"id": turn_id, "conversation_id": conversation_id, "role": "user", "text": utterance, "created_at": turn_time})
    purge_old_turns(db)

    actions: list[dict[str, Any]] = []
    client_actions: list[dict[str, Any]] = []
    reply = ""
    try:
        session = provider.session(SYSTEM_PROMPT, tool_definitions())
        try:
            resp = await session.begin_turn(context, utterance)
        except ProviderError:
            # Only switch before any tools have run. Never replay a partial cloud turn.
            session = CommandSession()
            resp = await session.begin_turn(context, utterance)
            if not resp.tool_calls:
                raise
        for _ in range(MAX_STEPS):
            if resp.text and resp.tool_calls:
                yield {"type": "partial", "text": resp.text}
            if not resp.tool_calls:
                reply = resp.text
                if resp.stop == "refusal":
                    reply = reply or "I can't help with that one."
                break
            results = []
            async for ev, call, res in _run_calls(db, resp.tool_calls, turn_id, conversation_id):
                if ev:
                    yield ev
                if res is not None:
                    results.append((call, res))
                    actions.append({"tool": call.name, **{k: res.get(k) for k in ("status", "summary", "operation_id", "error", "risk")}})
                    client_actions.extend(res.get("client_actions") or [])
            resp = await session.send_tool_results(results)
        else:
            reply = resp.text or "I've done what I could. " + _outcome_text(actions)
    except ProviderError as exc:
        reply = ""
        yield {"type": "reply", "text": _outcome_text(actions), "error": str(exc), "conversation_id": conversation_id,
               "language": lang, "actions": actions, "client_actions": client_actions,
               "pending": [_pending_view(p) for p in executor.pending_actions(db)]}
        return

    if not reply:
        reply = _outcome_text(actions) or "Okay."
    db.insert("conversation_turns", {"conversation_id": conversation_id, "role": "assistant", "text": reply, "created_at": now_iso()})
    yield {"type": "reply", "text": reply, "conversation_id": conversation_id, "turn_id": turn_id,
           "language": detect_language(reply, db.user()["language"]), "actions": actions, "client_actions": client_actions,
           "pending": [_pending_view(p) for p in executor.pending_actions(db)]}


def _pending_view(p: dict[str, Any]) -> dict[str, Any]:
    return {"operation_id": p["operation_id"], "tool": p["tool"], "summary": p["summary"], "risk": p["risk"], "args": p["args"]}


def _outcome_text(actions: list[dict[str, Any]]) -> str:
    done = [a["summary"] for a in actions if a.get("status") == "succeeded" and a.get("summary")]
    failed = [a.get("error") or a.get("summary") for a in actions if a.get("status") in FAILED]
    parts = []
    if done:
        parts.append("Done: " + "; ".join(done) + ".")
    if failed:
        parts.append("Not done: " + "; ".join(str(f) for f in failed) + ".")
    return " ".join(parts)


async def _run_calls(db: Database, calls: list[ToolCall], turn_id: str, conversation_id: str):
    """Read-only lookups run concurrently; anything that changes data runs in order."""
    read_only = [c for c in calls if (t := registry.get(c.name)) and t.read_only]
    rest = [c for c in calls if c not in read_only]
    if read_only:
        yield {"type": "state", "state": "executing", "detail": ", ".join(c.name for c in read_only)}, None, None
        outs = await asyncio.gather(*[asyncio.to_thread(_call_one, db, c, turn_id, conversation_id) for c in read_only])
        for c, res in zip(read_only, outs):
            yield None, c, res
    for c in rest:
        tool = registry.get(c.name)
        yield {"type": "state", "state": "executing", "detail": c.name}, None, None
        res = await asyncio.to_thread(_call_one, db, c, turn_id, conversation_id)
        if res.get("status") == "needs_confirmation":
            yield {"type": "state", "state": "awaiting_confirmation", "pending": {
                "operation_id": res["operation_id"], "tool": c.name, "summary": res.get("summary"),
                "risk": tool.risk if tool else "high", "args": res.get("args")}}, None, None
        else:
            yield {"type": "action", "tool": c.name, "status": res.get("status"), "summary": res.get("summary"),
                   "error": res.get("error"), "operation_id": res.get("operation_id"),
                   "client_actions": res.get("client_actions") or []}, None, None
        yield None, c, res


def _call_one(db: Database, call: ToolCall, turn_id: str, conversation_id: str) -> dict[str, Any]:
    args = call.input or {}
    if call.name == "confirm_pending_action":
        return executor.confirm_pending(db, str(args.get("operation_id", "")), source="voice")
    if call.name == "cancel_pending_action":
        return executor.cancel_pending(db, str(args.get("operation_id", "")))
    if call.name == "amend_pending_action":
        changes = args.get("changes") if isinstance(args.get("changes"), dict) else {}
        return executor.amend_pending(db, str(args.get("operation_id", "")), changes)
    return executor.execute(db, call.name, args, source="voice", operation_id=operation_id_for(turn_id, call),
                            conversation_id=conversation_id)
