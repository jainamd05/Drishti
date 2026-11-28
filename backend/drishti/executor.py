"""The single gate every action passes through, from voice or touch.

validate → permission check → confirmation → idempotency → execute in a transaction →
record (with undo snapshot) → publish changes. A result says "succeeded" only after the
handler returned without raising.
"""
from __future__ import annotations

import json
import traceback
from datetime import datetime, timedelta
from typing import Any

from pydantic import ValidationError

from .db import Database, local_now, new_id, now_iso
from .events import hub
from .tools import registry
from .tools.base import Tool, ToolContext, ToolError

PENDING_TTL = timedelta(minutes=15)


def _validation_message(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err["loc"]) or "input"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


def _permission_error(tool: Tool, user: dict, source: str) -> str | None:
    perms = user["prefs"].get("permissions", {})
    for p in tool.permissions:
        if p == "device" and not perms.get("device", True):
            return "Opening phone apps is turned off in Settings → Permissions."
        if p == "network" and not perms.get("network", True):
            return "Internet services are turned off in Settings → Permissions."
        if p == "data.delete" and source == "voice" and not perms.get("delete_by_voice", True):
            return "Deleting by voice is turned off in Settings → Permissions. Use the delete button instead."
    return None


def _result(status: str, op: str, tool: str, **kw: Any) -> dict[str, Any]:
    return {"status": status, "operation_id": op, "tool": tool, "summary": kw.pop("summary", ""), **kw}


def execute(db: Database, tool_name: str, args: dict[str, Any] | None, *, source: str = "touch",
            operation_id: str | None = None, confirmed: bool = False, conversation_id: str | None = None,
            publish: bool = True) -> dict[str, Any]:
    op = operation_id or new_id()
    args = args or {}
    tool = registry.get(tool_name)
    if tool is None:
        return _result("unknown_tool", op, tool_name, error=f"There is no tool called {tool_name}.")

    # Idempotency: a repeated operation id never runs twice.
    prior = db.one("SELECT * FROM tool_executions WHERE operation_id = ?", (op,))
    if prior and prior["status"] in ("succeeded", "undone"):
        return _result("duplicate", op, tool_name, summary=prior["summary"], data=(prior["result"] or {}).get("data"),
                       note="This action was already done; it was not repeated.")
    if prior and prior["status"] in ("cancelled", "expired"):
        return _result("failed", op, tool_name, summary=prior["summary"], error=f"This action was {prior['status']}.",
                       code=prior["status"])
    if prior and prior["status"] == "pending_confirmation" and not confirmed:
        return _result("needs_confirmation", op, tool_name, summary=prior["summary"], args=prior["args"])

    try:
        parsed = tool.input_model.model_validate(args)
    except ValidationError as exc:
        return _result("invalid", op, tool_name, error=_validation_message(exc))

    user = db.user()
    denied = _permission_error(tool, user, source)
    if denied:
        return _result("forbidden", op, tool_name, error=denied)

    ctx = ToolContext(db=db, user=user, source=source, conversation_id=conversation_id)
    summary = tool.summary(parsed, ctx)
    clean_args = parsed.model_dump(exclude_none=True)

    if tool.requires_confirmation and not confirmed:
        if tool.precheck:
            try:
                tool.precheck(parsed, ctx)
            except ToolError as exc:
                return _result("failed", op, tool_name, summary=summary, error=str(exc), code=exc.code)
        if not prior:
            db.insert("tool_executions", {"operation_id": op, "tool": tool_name, "args": clean_args, "source": source,
                                          "status": "pending_confirmation", "risk": tool.risk, "summary": summary,
                                          "conversation_id": conversation_id})
        if publish:
            hub.publish({"type": "pending", "operation_id": op, "tool": tool_name, "summary": summary, "risk": tool.risk, "args": clean_args})
        return _result("needs_confirmation", op, tool_name, summary=summary, args=clean_args, risk=tool.risk)

    try:
        with db.tx():
            out = tool.handler(ctx, parsed)
            if not tool.read_only:
                record = {"tool": tool_name, "args": clean_args, "source": source, "status": "succeeded",
                          "risk": tool.risk, "summary": out.get("summary", summary),
                          "result": {"data": out.get("data")}, "conversation_id": conversation_id,
                          "undo": ctx.snapshots if (tool.undoable and ctx.snapshots) else None,
                          "completed_at": now_iso()}
                if prior:
                    db.update("tool_executions", prior["id"], record)
                else:
                    db.insert("tool_executions", {"operation_id": op, **record})
    except ToolError as exc:
        _record_failure(db, prior, op, tool, clean_args, source, summary, str(exc), conversation_id)
        return _result("failed", op, tool_name, summary=summary, error=str(exc), code=exc.code,
                       data=json.loads(json.dumps(exc.data, default=str)) if exc.data is not None else None)
    except Exception as exc:  # noqa: BLE001 - never let a bug look like success
        traceback.print_exc()
        _record_failure(db, prior, op, tool, clean_args, source, summary, f"Internal error: {exc}", conversation_id)
        return _result("failed", op, tool_name, summary=summary, error="Something went wrong inside Drishti; nothing was changed.",
                       code="internal")

    changed = sorted(ctx.changed)
    if publish and (changed or ctx.client_actions):
        hub.publish({"type": "changed", "tables": changed, "operation_id": op, "summary": out.get("summary", summary),
                     "source": source, "client_actions": ctx.client_actions})
    return _result("succeeded", op, tool_name, summary=out.get("summary", summary), data=out.get("data"),
                   client_actions=ctx.client_actions, changed=changed, undoable=bool(tool.undoable and ctx.snapshots))


def _record_failure(db: Database, prior: dict | None, op: str, tool: Tool, args: dict, source: str, summary: str,
                    error: str, conversation_id: str | None) -> None:
    if tool.read_only:
        return
    values = {"tool": tool.name, "args": args, "source": source, "status": "failed", "risk": tool.risk,
              "summary": summary, "error": error, "conversation_id": conversation_id, "completed_at": now_iso()}
    if prior:
        db.update("tool_executions", prior["id"], values)
    else:
        db.insert("tool_executions", {"operation_id": op, **values})


# ---- pending confirmations ---------------------------------------------------

def pending_actions(db: Database) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM tool_executions WHERE status='pending_confirmation' ORDER BY created_at")
    fresh = []
    for r in rows:
        if datetime.fromisoformat(r["created_at"]) < local_now() - PENDING_TTL:
            db.update("tool_executions", r["id"], {"status": "expired", "completed_at": now_iso()})
        else:
            fresh.append(r)
    return fresh


def confirm_pending(db: Database, operation_id: str, *, changes: dict[str, Any] | None = None,
                    source: str = "touch") -> dict[str, Any]:
    row = db.one("SELECT * FROM tool_executions WHERE operation_id = ?", (operation_id,))
    if not row:
        return _result("failed", operation_id, "", error="That pending action was not found.", code="not_found")
    if row["status"] in ("succeeded", "undone"):
        return execute(db, row["tool"], row["args"], operation_id=operation_id, source=source)  # → duplicate
    if row["status"] != "pending_confirmation":
        return _result("failed", operation_id, row["tool"], error=f"That action is {row['status']} and can no longer be confirmed.",
                       code=row["status"])
    args = {**row["args"], **(changes or {})}
    return execute(db, row["tool"], args, operation_id=operation_id, confirmed=True, source=source,
                   conversation_id=row["conversation_id"])


def amend_pending(db: Database, operation_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    """A correction ("no, make it 9 o'clock") updates the pending action instead of restarting."""
    row = db.one("SELECT * FROM tool_executions WHERE operation_id = ? AND status='pending_confirmation'", (operation_id,))
    if not row:
        return _result("failed", operation_id, "", error="No pending action with that id.", code="not_found")
    tool = registry.get(row["tool"])
    args = {**row["args"], **changes}
    try:
        parsed = tool.input_model.model_validate(args)  # type: ignore[union-attr]
    except ValidationError as exc:
        return _result("invalid", operation_id, row["tool"], error=_validation_message(exc))
    ctx = ToolContext(db=db, user=db.user())
    summary = tool.summary(parsed, ctx)  # type: ignore[union-attr]
    db.update("tool_executions", row["id"], {"args": parsed.model_dump(exclude_none=True), "summary": summary})
    hub.publish({"type": "pending", "operation_id": operation_id, "tool": row["tool"], "summary": summary, "risk": row["risk"]})
    return _result("needs_confirmation", operation_id, row["tool"], summary=summary, args=parsed.model_dump(exclude_none=True))


def cancel_pending(db: Database, operation_id: str) -> dict[str, Any]:
    row = db.one("SELECT * FROM tool_executions WHERE operation_id = ? AND status='pending_confirmation'", (operation_id,))
    if not row:
        return _result("failed", operation_id, "", error="No pending action with that id.", code="not_found")
    db.update("tool_executions", row["id"], {"status": "cancelled", "completed_at": now_iso()})
    hub.publish({"type": "pending_resolved", "operation_id": operation_id, "status": "cancelled"})
    return _result("cancelled", operation_id, row["tool"], summary=f"Cancelled: {row['summary']}")


# ---- undo --------------------------------------------------------------------

def undo_operation(ctx: ToolContext, operation_id: str | None) -> dict[str, Any]:
    db = ctx.db
    if operation_id:
        row = db.one("SELECT * FROM tool_executions WHERE operation_id = ?", (operation_id,))
    else:
        row = db.one("SELECT * FROM tool_executions WHERE status='succeeded' AND undo IS NOT NULL ORDER BY created_at DESC, rowid DESC LIMIT 1")
    if not row or row["status"] != "succeeded" or not row["undo"]:
        raise ToolError("There is no change that can be undone.", code="nothing_to_undo")
    for snap in reversed(row["undo"]):
        table, before = snap["table"], snap["before"]
        if table == "users":
            db.update_user(name=before["name"], language=before["language"], prefs=before["prefs"])
            ctx.changed.add("user")
            continue
        if before is None:
            db.delete(table, snap["id"])
        else:
            db.upsert_raw(table, before)
        ctx.changed.add(table)
    db.update("tool_executions", row["id"], {"status": "undone"})
    ctx.changed.add("tool_executions")
    return {"summary": f"Undid: {row['summary']}", "data": {"operation_id": row["operation_id"]}}
