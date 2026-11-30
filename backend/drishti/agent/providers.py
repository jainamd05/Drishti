"""LLM provider adapters behind one small interface.

Each provider keeps its own message format inside a per-turn `Session`; the orchestrator
only sees `LLMResponse` (text + tool calls). Adding a provider = one more Session class.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from ..config import settings


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop: str = "end_turn"  # end_turn | tool_use | refusal | max_tokens


class ProviderError(Exception):
    """The AI service could not be reached or rejected the request."""


class Session:
    async def begin_turn(self, context: dict, utterance: str) -> LLMResponse:
        message = ("<app_context>\n" + json.dumps(context, ensure_ascii=False, default=str) + "\n</app_context>\n\n"
                   f"The user said: {utterance}")
        return await self.send_user(message)

    async def send_user(self, text: str) -> LLMResponse:  # pragma: no cover - interface
        raise NotImplementedError

    async def send_tool_results(self, results: list[tuple[ToolCall, dict[str, Any]]]) -> LLMResponse:  # pragma: no cover
        raise NotImplementedError


class Provider:
    name = "none"

    def session(self, system: str, tools: list[dict[str, Any]]) -> Session:  # pragma: no cover - interface
        raise NotImplementedError


# ---- Anthropic (Claude) ------------------------------------------------------

class AnthropicSession(Session):
    def __init__(self, provider: "AnthropicProvider", system: str, tools: list[dict[str, Any]]):
        self.p = provider
        self.system = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        self.tools = [{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]} for t in tools]
        self.messages: list[dict[str, Any]] = []

    async def _call(self) -> LLMResponse:
        import anthropic

        kwargs: dict[str, Any] = dict(
            model=settings.anthropic_model, max_tokens=16000, system=self.system, tools=self.tools,
            messages=self.messages, thinking={"type": "adaptive"},
            output_config={"effort": settings.anthropic_effort},
        )
        try:
            if self.p.use_fallbacks:
                try:
                    resp = await self.p.client.beta.messages.create(
                        **kwargs, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
                except anthropic.BadRequestError as exc:
                    if "fallback" not in str(exc).lower():
                        raise
                    self.p.use_fallbacks = False  # account/platform without server-side fallbacks
                    resp = await self.p.client.messages.create(**kwargs)
            else:
                resp = await self.p.client.messages.create(**kwargs)
        except anthropic.AuthenticationError as exc:
            raise ProviderError("The Claude API key was rejected. Check ANTHROPIC_API_KEY.") from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError("The AI service is busy (rate limited). Please try again in a moment.") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError("Cannot reach the AI service. Check the internet connection.") from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(f"The AI service returned an error ({exc.status_code}).") from exc

        # Keep the assistant content exactly as returned (incl. thinking blocks) for the next call.
        self.messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "refusal":
            return LLMResponse(text="", stop="refusal")
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        calls = [ToolCall(b.id, b.name, dict(b.input or {})) for b in resp.content if getattr(b, "type", "") == "tool_use"]
        return LLMResponse(text=text.strip(), tool_calls=calls,
                           stop="tool_use" if calls else ("max_tokens" if resp.stop_reason == "max_tokens" else "end_turn"))

    async def send_user(self, text: str) -> LLMResponse:
        self.messages.append({"role": "user", "content": text})
        return await self._call()

    async def send_tool_results(self, results: list[tuple[ToolCall, dict[str, Any]]]) -> LLMResponse:
        # All results for one assistant turn go back in a single user message.
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call.id, "content": json.dumps(res, ensure_ascii=False, default=str),
             **({"is_error": True} if res.get("status") in ("failed", "invalid", "forbidden", "unknown_tool") else {})}
            for call, res in results
        ]})
        return await self._call()


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self) -> None:
        import anthropic
        self.client = anthropic.AsyncAnthropic(timeout=60.0, max_retries=2)
        self.use_fallbacks = os.environ.get("DRISHTI_ANTHROPIC_FALLBACKS", "default") != "off"

    def session(self, system: str, tools: list[dict[str, Any]]) -> Session:
        return AnthropicSession(self, system, tools)


# ---- Google Gemini -----------------------------------------------------------

class GeminiSession(Session):
    def __init__(self, provider: "GeminiProvider", system: str, tools: list[dict[str, Any]]):
        from google.genai import types
        self.p, self.types = provider, types
        self.contents: list[Any] = []
        self.config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["input_schema"])
                for t in tools])],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

    async def begin_turn(self, context: dict, utterance: str) -> LLMResponse:
        response = await super().begin_turn(context, utterance)
        # Gemini can answer an imperative with a polite promise and no function calls.
        # A single retry is safe here because nothing has reached the executor yet.
        imperative = re.search(
            r"^(?:please\s+)?(?:add|create|save|open|call|remind|schedule|set|switch|delete|cancel)\b"
            r"|(?:जोड़ो|जोड़ो|जोडा|खोलो|लिखो|सेव करो|याद दिला|कर दो|उघडा|લખો|ઉમેરો|ખોલો|યાદ અપાવો)",
            utterance.strip(), re.IGNORECASE)
        if response.tool_calls or response.stop != "end_turn" or not imperative or response.text.endswith("?"):
            return response
        response = await self.send_user(
            "The app received no function calls and nothing happened. Execute the actionable parts of the "
            "original request now using functions. If essential information is missing, ask only for that detail.")
        if response.tool_calls or response.text.endswith("?") or response.stop == "refusal":
            return response
        # Never speak an unverified promise as the outcome of an action request.
        messages = {
            "English": "I couldn't carry out that request. Please try one action at a time.",
            "Hindi": "मैं यह काम नहीं कर पाई। कृपया एक बार में एक काम बताइए।",
            "Marathi": "मला हे काम करता आले नाही. कृपया एका वेळी एक काम सांगा.",
            "Gujarati": "હું આ કામ કરી શકી નથી. કૃપા કરીને એક સમયે એક કામ કહો.",
        }
        preferred = context["user"]["preferred_language"]
        if re.search(r"[\u0a80-\u0aff]", utterance):
            preferred = "Gujarati"
        elif re.search(r"[\u0900-\u097f]", utterance) and preferred != "Marathi":
            preferred = "Hindi"
        return LLMResponse(text=messages.get(preferred, messages["English"]))

    async def _call(self) -> LLMResponse:
        try:
            resp = await self.p.client.aio.models.generate_content(model=settings.gemini_model, contents=self.contents, config=self.config)
        except Exception as exc:  # noqa: BLE001 - google-genai raises several error types
            status = getattr(exc, "code", None)
            if status == 429:
                raise ProviderError("Gemini reached its usage limit. Try again shortly.") from exc
            if status in (401, 403):
                raise ProviderError("Gemini denied access. Check the server's Gemini API key.") from exc
            detail = f" (HTTP {status})" if status else ""
            raise ProviderError(f"Gemini could not answer{detail}. Check the server connection and model settings.") from exc
        if not resp.candidates or not resp.candidates[0].content:
            return LLMResponse(text="", stop="refusal")
        self.contents.append(resp.candidates[0].content)
        calls = [ToolCall(fc.id or f"call_{i}", fc.name, dict(fc.args or {})) for i, fc in enumerate(resp.function_calls or [])]
        text = "".join(p.text for p in resp.candidates[0].content.parts or [] if getattr(p, "text", None) and not getattr(p, "thought", False))
        return LLMResponse(text=text.strip(), tool_calls=calls, stop="tool_use" if calls else "end_turn")

    async def send_user(self, text: str) -> LLMResponse:
        self.contents.append(self.types.Content(role="user", parts=[self.types.Part(text=text)]))
        return await self._call()

    async def send_tool_results(self, results: list[tuple[ToolCall, dict[str, Any]]]) -> LLMResponse:
        parts = [self.types.Part.from_function_response(name=call.name, response=json.loads(json.dumps(res, default=str)))
                 for call, res in results]
        self.contents.append(self.types.Content(role="user", parts=parts))
        return await self._call()


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self) -> None:
        from google import genai
        # Function calling only exists on v1beta; some SDK releases default to v1.
        self.client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"),
                                   http_options=genai.types.HttpOptions(api_version="v1beta"))

    def session(self, system: str, tools: list[dict[str, Any]]) -> Session:
        return GeminiSession(self, system, tools)


# ---- Scripted (tests only) ---------------------------------------------------

class ScriptedSession(Session):
    def __init__(self, script: list[Callable[[list], LLMResponse]], log: list):
        self.script, self.log = script, log

    async def _next(self) -> LLMResponse:
        if not self.script:
            return LLMResponse(text="(script finished)")
        return self.script.pop(0)(self.log)

    async def send_user(self, text: str) -> LLMResponse:
        self.log.append(("user", text))
        return await self._next()

    async def send_tool_results(self, results: list[tuple[ToolCall, dict[str, Any]]]) -> LLMResponse:
        self.log.append(("tool_results", results))
        return await self._next()


class ScriptedProvider(Provider):
    """Deterministic stand-in for an LLM, used only by the automated tests."""
    name = "scripted"

    def __init__(self, script: list[Callable[[list], LLMResponse]]):
        self.script, self.log = script, []

    def session(self, system: str, tools: list[dict[str, Any]]) -> Session:
        self.system, self.tools = system, tools
        return ScriptedSession(self.script, self.log)


_provider: Provider | None = None
_provider_error: str | None = None


def get_provider() -> Provider | None:
    global _provider, _provider_error
    if _provider is not None:
        return _provider
    name = settings.resolved_provider()
    try:
        if name == "anthropic":
            _provider = AnthropicProvider()
        elif name == "gemini":
            _provider = GeminiProvider()
        elif name == "local":
            from .commands import CommandProvider
            _provider = CommandProvider()
        else:
            _provider_error = "Voice commands are disabled or the server provider setting is invalid."
    except Exception as exc:  # noqa: BLE001
        from .commands import CommandProvider
        _provider_error = f"Could not start the {name} provider ({type(exc).__name__})."
        _provider = CommandProvider()
    return _provider


def set_provider(provider: Provider | None) -> None:
    global _provider, _provider_error
    _provider = provider
    _provider_error = None


def provider_status() -> dict[str, Any]:
    p = get_provider()
    return {"provider": p.name if p else "none", "available": p is not None,
            "model": settings.anthropic_model if p and p.name == "anthropic" else settings.gemini_model if p and p.name == "gemini" else None,
            "error": _provider_error}
