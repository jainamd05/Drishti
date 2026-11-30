"""Live voice: one Gemini Live session per open voice screen, relayed over the /live WebSocket.

Unlike a text turn (orchestrator.run_turn), which sends a new request for every step, the
session stays open for the whole conversation. Audio flows both ways and tool calls are
answered on the same connection. Tools still run through the executor, so confirmation,
permissions and idempotency behave exactly as they do for text turns.

Client → server   binary: 16 kHz mono PCM16 microphone audio
                  {"type": "text", "text"} · {"type": "audio_end"} · {"type": "ping"}
Server → client   binary: 24 kHz mono PCM16 reply audio
                  ready · transcript · interrupted · turn_complete · state · action ·
                  pending · error · ended · pong
"""
from __future__ import annotations

import asyncio
import json
import os
import traceback
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import WebSocket, WebSocketDisconnect

from . import executor
from .agent.orchestrator import (_pending_view, _run_calls, build_context, ensure_conversation,
                                 purge_old_turns, tool_definitions)
from .agent.prompts import SYSTEM_PROMPT
from .agent.providers import ToolCall
from .config import settings
from .db import Database, new_id, now_iso

MAX_AUDIO_FRAME = 64 * 1024  # about two seconds of microphone audio

LIVE_RULES = """

Live conversation
- This is a continuous spoken conversation. Speak your replies; keep them short.
- The app context below was captured when the conversation started. Tool results are newer than it.
- Before working out any relative time ("in 10 minutes", "tonight", "tomorrow"), call get_current_time.
- After a tool returns "needs_confirmation", ask the user and wait. Call confirm_pending_action only after the user has answered.
- Ignore background talk, television and sounds that are clearly not addressed to you."""

CLOCK_TOOL = {"name": "get_current_time", "description": "The current local date and time.",
              "input_schema": {"type": "object", "properties": {}}}


def unavailable_reason() -> str | None:
    if settings.resolved_provider() != "gemini":
        return "Live voice needs the Gemini provider on the server."
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        return "Live voice needs a Gemini API key on the server."
    return None


def gemini_connect(system: str, tools: list[dict[str, Any]]):
    """Async context manager yielding a Gemini Live session (replaced by a fake in tests)."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"),
                          http_options=types.HttpOptions(api_version="v1beta"))
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=settings.gemini_live_voice))),
        system_instruction=system,
        tools=[types.Tool(function_declarations=[
            types.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["input_schema"])
            for t in tools])],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        # Drops the oldest turns instead of ending a long conversation at the context limit.
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
    )
    return client.aio.live.connect(model=settings.gemini_live_model, config=config)


def system_instruction(db: Database, conversation_id: str) -> str:
    context = build_context(db, "", {}, conversation_id, now_iso())
    return (SYSTEM_PROMPT + LIVE_RULES + "\n\n<app_context>\n"
            + json.dumps(context, ensure_ascii=False, default=str) + "\n</app_context>")


class _Conversation:
    def __init__(self, socket: WebSocket, db: Database, session: Any, conversation_id: str) -> None:
        self.socket, self.db, self.session, self.conversation_id = socket, db, session, conversation_id
        self.send_lock = asyncio.Lock()
        self.last_activity = asyncio.get_running_loop().time()
        self.busy = False  # a tool is running
        self._new_turn()

    def _new_turn(self) -> None:
        self.turn_id = new_id()
        self.heard, self.said = "", ""
        self.asked_this_turn: set[str] = set()  # pending actions the user has not had a chance to answer

    def touch(self) -> None:
        self.last_activity = asyncio.get_running_loop().time()

    async def send(self, msg: dict) -> None:
        async with self.send_lock:
            await self.socket.send_text(json.dumps(msg, ensure_ascii=False, default=str))

    async def send_audio(self, data: bytes) -> None:
        async with self.send_lock:
            await self.socket.send_bytes(data)

    # ---- phone → Gemini --------------------------------------------------------
    async def from_client(self) -> None:
        from google.genai import types

        while True:
            message = await self.socket.receive()
            if message["type"] == "websocket.disconnect":
                return
            audio = message.get("bytes")
            if audio:
                if len(audio) <= MAX_AUDIO_FRAME:
                    await self.session.send_realtime_input(audio=types.Blob(data=audio, mime_type="audio/pcm;rate=16000"))
                continue
            try:
                msg = json.loads(message.get("text") or "")
                kind = msg.get("type")
            except (ValueError, AttributeError):
                continue
            if kind == "text" and str(msg.get("text", "")).strip():
                text = str(msg["text"]).strip()[:2000]
                self.touch()
                self.heard += text
                await self.session.send_realtime_input(text=text)
            elif kind == "audio_end":
                await self.session.send_realtime_input(audio_stream_end=True)
            elif kind == "ping":
                await self.send({"type": "pong"})

    # ---- Gemini → phone --------------------------------------------------------
    async def from_model(self) -> None:
        while True:
            received = False
            async for message in self.session.receive():  # ends after each completed turn
                received = True
                if message.go_away:
                    await self.send({"type": "ended", "reason": "server"})
                    return
                if message.server_content:
                    await self._content(message.server_content)
                if message.tool_call:
                    await self._tools(message.tool_call.function_calls or [])
            if not received:
                return

    async def _content(self, content: Any) -> None:
        if content.interrupted:
            await self.send({"type": "interrupted"})
        for role, part in (("user", content.input_transcription), ("assistant", content.output_transcription)):
            if part and part.text:
                self.touch()
                if role == "user":
                    self.heard += part.text
                else:
                    self.said += part.text
                await self.send({"type": "transcript", "role": role, "text": part.text})
        for part in (content.model_turn.parts or []) if content.model_turn else []:
            if part.inline_data and part.inline_data.data:
                self.touch()
                await self.send_audio(part.inline_data.data)
        if content.turn_complete:
            self._save_turn()
            self._new_turn()
            await self.send({"type": "turn_complete"})

    async def _tools(self, function_calls: list[Any]) -> None:
        from google.genai import types

        self.busy = True
        try:
            calls = [ToolCall(fc.id or new_id(), fc.name, dict(fc.args or {})) for fc in function_calls]
            results: dict[str, dict[str, Any]] = {}
            runnable = []
            for call in calls:
                if call.name == CLOCK_TOOL["name"]:
                    now = datetime.now(ZoneInfo(self.db.user()["timezone"]))
                    results[call.id] = {"status": "succeeded", "now": now.strftime("%Y-%m-%dT%H:%M (%A)")}
                elif call.name == "confirm_pending_action" and call.input.get("operation_id") in self.asked_this_turn:
                    results[call.id] = {"status": "failed",
                                        "error": "The user has not answered yet. Ask them and wait for their reply."}
                else:
                    runnable.append(call)
            try:
                async for event, call, result in _run_calls(self.db, runnable, self.turn_id, self.conversation_id):
                    if event:
                        await self.send(event)
                    if result is not None:
                        results[call.id] = result
                        if result.get("status") == "needs_confirmation":
                            self.asked_this_turn.add(result["operation_id"])
            except (WebSocketDisconnect, RuntimeError):
                raise
            except Exception:  # noqa: BLE001 - one broken tool must not end the conversation
                traceback.print_exc()
            await self.session.send_tool_response(function_responses=[
                types.FunctionResponse(id=call.id, name=call.name, response=json.loads(json.dumps(
                    results.get(call.id) or {"status": "failed", "error": "The action could not be completed."}, default=str)))
                for call in calls])
            await self.send({"type": "pending", "pending": [_pending_view(p) for p in executor.pending_actions(self.db)]})
        finally:
            self.busy = False
            self.touch()

    def _save_turn(self) -> None:
        for role, text in (("user", self.heard.strip()), ("assistant", self.said.strip())):
            if text:
                self.db.insert("conversation_turns", {"conversation_id": self.conversation_id, "role": role,
                                                      "text": text[:2000], "created_at": now_iso()})
        purge_old_turns(self.db)

    # ---- limits ------------------------------------------------------------------
    async def limits(self) -> None:
        """An open session keeps using quota, so a quiet or very long one is closed."""
        loop = asyncio.get_running_loop()
        started = loop.time()
        while True:
            await asyncio.sleep(min(1.0, settings.live_idle_seconds / 4))
            if loop.time() - started > settings.live_max_seconds:
                reason = "limit"
            elif not self.busy and loop.time() - self.last_activity > settings.live_idle_seconds:
                reason = "idle"
            else:
                continue
            await self.send({"type": "ended", "reason": reason})
            return


async def serve(socket: WebSocket, db: Database, connect: Any = None) -> None:
    """Run one live conversation on an accepted WebSocket until either side ends it."""
    reason = None if connect else unavailable_reason()
    try:
        if reason:
            await socket.send_json({"type": "error", "error": reason})
        else:
            conversation_id = ensure_conversation(db, socket.query_params.get("conversation_id"), db.user()["language"])
            tools = tool_definitions() + [CLOCK_TOOL]
            async with (connect or gemini_connect)(system_instruction(db, conversation_id), tools) as session:
                live = _Conversation(socket, db, session, conversation_id)
                await live.send({"type": "ready", "conversation_id": conversation_id})
                tasks = [asyncio.create_task(c) for c in (live.from_client(), live.from_model(), live.limits())]
                try:
                    done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    for task in done:
                        task.result()  # surface the error that ended the conversation
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                    live._save_turn()
    except WebSocketDisconnect:
        return
    except Exception as exc:  # noqa: BLE001 - google-genai and websockets raise several error types
        traceback.print_exc()
        limited = getattr(exc, "code", None) == 429 or "quota" in str(exc).lower() or "RESOURCE_EXHAUSTED" in str(exc)
        message = "Gemini reached its usage limit. Try again shortly." if limited else "Live voice stopped. Please try again."
        try:
            await socket.send_json({"type": "error", "error": message})
        except Exception:  # noqa: BLE001 - the phone has already gone
            return
    try:
        await socket.close()
    except Exception:  # noqa: BLE001 - already closed
        pass
