"""FastAPI app: REST for conventional operations, one WebSocket for live voice turns and
server-pushed events, and the static web app."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import hmac

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import executor, live, scheduler, ui_schema
from .agent.orchestrator import run_turn
from .agent.providers import provider_status
from .config import settings
from .db import Database
from .events import hub
from .timeutil import fmt, now_local
from .tools import registry
from .uiconfig import current_ui, save_ui, ui_versions

STATE_TABLES = {
    "contacts": "SELECT * FROM contacts ORDER BY pinned DESC, name COLLATE NOCASE",
    "tasks": "SELECT * FROM tasks ORDER BY status, due_at IS NULL, due_at, created_at",
    "reminders": "SELECT * FROM reminders ORDER BY status, COALESCE(snoozed_until, due_at)",
    "events": "SELECT * FROM events ORDER BY starts_at",
    "notes": "SELECT * FROM notes ORDER BY updated_at DESC",
    "lists": "SELECT * FROM lists ORDER BY name",
    "list_items": "SELECT * FROM list_items ORDER BY done, created_at",
    "expenses": "SELECT * FROM expenses ORDER BY spent_on DESC, created_at DESC",
    "memories": "SELECT * FROM memories ORDER BY kind, updated_at DESC",
    "automation_rules": "SELECT * FROM automation_rules ORDER BY created_at",
    "notifications": "SELECT * FROM notifications ORDER BY created_at DESC LIMIT 100",
}


class RevalidatingStaticFiles(StaticFiles):
    """App files are small; always revalidate so a deployed update reaches users immediately."""

    def file_response(self, *args: Any, **kwargs: Any):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


class ActionIn(BaseModel):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    operation_id: str | None = None
    confirmed: bool = False


class ConfirmIn(BaseModel):
    changes: dict[str, Any] | None = None


class NotifAct(BaseModel):
    action: str  # done | snooze | read | dismiss
    minutes: int = 10


class Onboard(BaseModel):
    name: str = ""
    language: str = "en"
    larger_text: bool = False
    simple_mode: bool = False
    high_contrast: bool = False
    city: str = ""
    contacts: list[dict[str, Any]] = Field(default_factory=list)
    followup_rule: bool = True
    morning_briefing: str | None = None  # "08:00"


class Wipe(BaseModel):
    confirm: str


class TurnIn(BaseModel):
    text: str
    context: dict[str, Any] = Field(default_factory=dict)
    conversation_id: str | None = None
    turn_id: str | None = None


def create_app(db: Database | None = None, *, run_scheduler: bool | None = None, access_token: str | None = None) -> FastAPI:
    database = db or Database(settings.db_path)
    use_scheduler = settings.enable_scheduler if run_scheduler is None else run_scheduler

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        hub.loop = asyncio.get_running_loop()
        task = asyncio.create_task(scheduler.run_forever(database, settings.scheduler_interval)) if use_scheduler else None
        yield
        if task:
            task.cancel()

    app = FastAPI(title="Drishti", version="1.0", lifespan=lifespan)
    app.state.db = database
    app.state.live_connect = None  # tests replace the Gemini Live connection here
    token = settings.access_token if access_token is None else access_token

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        if token and request.url.path.startswith("/api/") and request.url.path != "/api/health":
            given = request.headers.get("x-drishti-token") or request.query_params.get("key", "")
            if not hmac.compare_digest(given, token):
                return JSONResponse({"detail": "Access key required. Open Drishti with ?key=YOUR_KEY once."}, status_code=401)
        return await call_next(request)

    # ---- state ---------------------------------------------------------------
    def snapshot() -> dict[str, Any]:
        user = database.user()
        data = {k: database.query(q) for k, q in STATE_TABLES.items()}
        ui = current_ui(database)
        return {
            "user": user, "data": data,
            "ui": {"version": ui["version"], "config": ui["config"], "reason": ui["reason"]},
            "pending": [{"operation_id": p["operation_id"], "tool": p["tool"], "summary": p["summary"], "risk": p["risk"], "args": p["args"]}
                        for p in executor.pending_actions(database)],
            "ai": provider_status(),
            "now": fmt(now_local(user["timezone"])),
            "schema_version": database.schema_version(),
        }

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "schema_version": database.schema_version(), "ai": provider_status()}

    @app.get("/api/state")
    def state() -> dict:
        return snapshot()

    # ---- actions (touch) -------------------------------------------------------

    @app.post("/api/actions")
    def run_action(body: ActionIn) -> dict:
        return executor.execute(database, body.tool, body.args, source="touch", operation_id=body.operation_id,
                                confirmed=body.confirmed)


    @app.post("/api/actions/{operation_id}/confirm")
    def confirm(operation_id: str, body: ConfirmIn | None = None) -> dict:
        return executor.confirm_pending(database, operation_id, changes=(body.changes if body else None))

    @app.post("/api/actions/{operation_id}/cancel")
    def cancel(operation_id: str) -> dict:
        return executor.cancel_pending(database, operation_id)

    @app.get("/api/tools")
    def tools() -> list:
        return registry.catalog()

    # ---- TTS (gTTS — works for hi/mr/gu/en, no API key needed) ---------------
    @app.get("/api/tts")
    def tts_endpoint(text: str, lang: str = "hi"):
        try:
            from gtts import gTTS
            import io
            lang_map = {"hi": "hi", "mr": "mr", "gu": "gu", "en": "en"}
            gtts_lang = lang_map.get(lang, "hi")
            buf = io.BytesIO()
            gTTS(text=text, lang=gtts_lang, slow=False).write_to_fp(buf)
            buf.seek(0)
            from fastapi.responses import StreamingResponse
            return StreamingResponse(buf, media_type="audio/mpeg",
                                     headers={"Cache-Control": "no-cache"})
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/api/history")
    def history(limit: int = 100) -> list:
        return database.query("SELECT operation_id, tool, source, status, risk, summary, error, created_at, completed_at, "
                              "undo IS NOT NULL AS undoable FROM tool_executions ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))

    # ---- notifications -------------------------------------------------------

    @app.post("/api/notifications/{nid}/act")
    def act_notification(nid: str, body: NotifAct) -> dict:
        n = database.get("notifications", nid)
        if not n:
            raise HTTPException(404, "Notification not found")
        if n["ref_type"] == "reminder" and n["ref_id"] and database.get("reminders", n["ref_id"]):
            if body.action == "done":
                return executor.execute(database, "complete_reminder", {"id": n["ref_id"]})
            if body.action == "snooze":
                res = executor.execute(database, "snooze_reminder", {"reminder_id": n["ref_id"], "minutes": body.minutes})
                database.update("notifications", nid, {"status": "read"})
                return res
        if n["ref_type"] == "task" and n["ref_id"] and body.action == "done" and database.get("tasks", n["ref_id"]):
            res = executor.execute(database, "complete_task", {"task_id": n["ref_id"]})
            if res["status"] == "succeeded":
                database.update("notifications", nid, {"status": "done", "acted_at": fmt(now_local(database.user()["timezone"]))})
            return res
        status = "done" if body.action in ("done", "dismiss") else "read"
        database.update("notifications", nid, {"status": status, "acted_at": fmt(now_local(database.user()["timezone"]))})
        hub.publish({"type": "changed", "tables": ["notifications"], "source": "touch", "client_actions": []})
        return {"status": "succeeded", "summary": "Updated"}

    # ---- interface -----------------------------------------------------------
    @app.get("/api/ui/versions")
    def versions() -> list:
        return [{"version": v["version"], "reason": v["reason"], "created_at": v["created_at"], "is_current": v["is_current"]}
                for v in ui_versions(database)]

    @app.get("/api/ui/components")
    def components() -> dict:
        return {"components": ui_schema.COMPONENT_TYPES, "screens": ui_schema.SCREENS, "quick_actions": ui_schema.QUICK_ACTIONS}

    # ---- onboarding ----------------------------------------------------------

    @app.post("/api/onboarding")
    def onboarding(body: Onboard) -> dict:
        if body.language not in ui_schema.LANGUAGES:
            raise HTTPException(400, "Unsupported language")
        results = []
        database.update_user(name=body.name.strip()[:60], language=body.language, onboarded=True,
                             prefs={"city": body.city.strip()[:60]})
        cfg = ui_schema.simple_config() if body.simple_mode else ui_schema.default_config()
        if body.larger_text:
            cfg["appearance"]["text_scale"] = max(cfg["appearance"]["text_scale"], 1.25)
            cfg["appearance"]["button_scale"] = max(cfg["appearance"]["button_scale"], 1.25)
        cfg["appearance"]["high_contrast"] = body.high_contrast
        save_ui(database, cfg, "created during onboarding")
        for c in body.contacts[:5]:
            if (c.get("name") or "").strip():
                results.append(executor.execute(database, "create_contact", {**c, "pinned": True}, source="touch"))
        if body.followup_rule and not database.one("SELECT id FROM automation_rules WHERE json_extract(trigger,'$.type')='reminder_unacknowledged'"):
            results.append(executor.execute(database, "create_automation", {
                "name": {"hi": "दोबारा याद दिलाएँ", "mr": "पुन्हा आठवण करा", "gu": "ફરી યાદ કરાવો"}.get(body.language, "Gentle follow-up"),
                "description": "", "trigger": {"type": "reminder_unacknowledged", "minutes": 30},
                "action": {"type": "notify"}, "cooldown_minutes": 30, "max_fires_per_target": 2}))
        if body.morning_briefing:
            results.append(executor.execute(database, "create_automation", {
                "name": {"hi": "सुबह का सार", "mr": "सकाळचा आढावा", "gu": "સવારનો સાર"}.get(body.language, "Morning briefing"),
                "trigger": {"type": "schedule", "time": body.morning_briefing}, "action": {"type": "daily_briefing"}}))
        hub.publish({"type": "changed", "tables": ["user", "ui", "contacts", "automation_rules"], "source": "touch", "client_actions": []})
        return {"ok": True, "results": results}

    # ---- services & data -----------------------------------------------------
    @app.get("/api/services")
    def services() -> list:
        ai = provider_status()
        return [
            {"id": "ai", "name": "AI understanding", "status": "connected" if ai["available"] else "not_configured",
             "detail": (ai["error"] or "Built-in voice commands") if ai["provider"] == "local"
                       else f"{ai['provider']} · {ai['model']}" if ai["available"] else ai["error"]},
            {"id": "weather", "name": "Weather (Open-Meteo)", "status": "enabled" if settings.weather_enabled else "disabled",
             "detail": "Free public service; needs internet. Set your city in Settings."},
            {"id": "scheduler", "name": "Reminder & automation engine", "status": "running" if use_scheduler else "disabled",
             "detail": f"Checks every {settings.scheduler_interval:g}s while the server runs."},
            {"id": "phone", "name": "Phone dialer, SMS, WhatsApp, Clock", "status": "via_links",
             "detail": "Opened with details filled in; you press call/send/save in that app."},
        ]

    @app.get("/api/data/export")
    def export() -> JSONResponse:
        snap = snapshot()
        return JSONResponse(snap, headers={"Content-Disposition": "attachment; filename=drishti-export.json"})


    @app.post("/api/data/wipe")
    def wipe(body: Wipe) -> dict:
        if body.confirm != "DELETE":
            raise HTTPException(400, "Send confirm='DELETE'")
        with database.tx():
            for table in [*STATE_TABLES, "rule_fires", "tool_executions", "conversation_turns", "conversations", "ui_configs"]:
                database.execute(f"DELETE FROM {table}")
            database.execute("DELETE FROM users")
        hub.publish({"type": "changed", "tables": ["*"], "source": "touch", "client_actions": []})
        return {"ok": True}

    # ---- voice turns over REST (fallback) ------------------------------------

    @app.post("/api/agent/turn")
    async def agent_turn(body: TurnIn) -> dict:
        events = [ev async for ev in run_turn(database, body.text, client_ctx=body.context,
                                               conversation_id=body.conversation_id, turn_id=body.turn_id)]
        return {"events": events, "reply": events[-1] if events else None}

    # ---- WebSocket: live events + voice turns --------------------------------
    @app.websocket("/ws")
    async def ws(socket: WebSocket) -> None:
        if token and not hmac.compare_digest(socket.query_params.get("key", ""), token):
            await socket.close(code=4401)
            return
        await socket.accept()
        queue = hub.subscribe()
        send_lock = asyncio.Lock()

        async def send(msg: dict) -> None:
            async with send_lock:
                await socket.send_text(json.dumps(msg, ensure_ascii=False, default=str))

        async def pump() -> None:
            while True:
                await send(await queue.get())

        async def handle_turn(msg: dict) -> None:
            try:
                async for ev in run_turn(database, str(msg.get("text", "")), client_ctx=msg.get("context") or {},
                                         conversation_id=msg.get("conversation_id"), turn_id=msg.get("turn_id")):
                    await send({**ev, "turn_ref": msg.get("turn_ref")})
            except Exception as exc:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                await send({"type": "reply", "text": "", "error": f"Something went wrong: {exc}", "turn_ref": msg.get("turn_ref"),
                            "actions": [], "pending": []})

        pump_task = asyncio.create_task(pump())
        turn_lock = asyncio.Lock()  # one turn at a time per connection, in order

        async def serial(msg: dict) -> None:
            async with turn_lock:
                await handle_turn(msg)

        tasks: set[asyncio.Task] = set()
        try:
            while True:
                msg = json.loads(await socket.receive_text())
                if msg.get("type") == "utterance" and str(msg.get("text", "")).strip():
                    t = asyncio.create_task(serial(msg))
                    tasks.add(t)
                    t.add_done_callback(tasks.discard)
                elif msg.get("type") == "ping":
                    await send({"type": "pong"})
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            pump_task.cancel()
            hub.unsubscribe(queue)

    # ---- WebSocket: live speech-to-speech conversation -------------------------
    @app.websocket("/live")
    async def live_voice(socket: WebSocket) -> None:
        if token and not hmac.compare_digest(socket.query_params.get("key", ""), token):
            await socket.close(code=4401)
            return
        await socket.accept()
        await live.serve(socket, database, app.state.live_connect)

    # ---- static web app -------------------------------------------------------
    web = Path(settings.web_dir)
    if web.exists():
        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})

        app.mount("/", RevalidatingStaticFiles(directory=web), name="web")
    return app


# Run with: uvicorn drishti.main:create_app --factory
