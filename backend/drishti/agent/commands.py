"""A small, explicit voice vocabulary for installations without a cloud model."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from .providers import LLMResponse, Provider, Session, ToolCall


LANGUAGES = {"English": "en", "Hindi": "hi", "Marathi": "mr", "Gujarati": "gu"}
HELP = {
    "en": "Try “add a task buy milk”, “take a note the keys are in the drawer”, “remind me in 10 minutes to drink water”, or “open contacts”.",
    "hi": "कहें “काम जोड़ो दूध लाना”, “नोट लिखो चाबी मेज़ पर है”, “10 मिनट बाद पानी पीने की याद दिलाओ” या “संपर्क खोलो”।",
    "mr": "“काम जोडा दूध आणणे”, “नोंद लिहा किल्ली टेबलवर आहे”, “10 मिनिटांनी पाणी पिण्याची आठवण करून द्या” किंवा “संपर्क उघडा” असे म्हणा.",
    "gu": "“કામ ઉમેરો દૂધ લાવવું”, “નોંધ લખો ચાવી ટેબલ પર છે”, “10 મિનિટ પછી પાણી પીવાની યાદ અપાવો” અથવા “સંપર્કો ખોલો” કહો.",
}
SCREENS = {
    "contacts": ("contacts", "संपर्क", "सम्पर्क", "સંપર્ક", "સંપર્કો"),
    "tasks": ("tasks", "काम", "कामे", "કામ"),
    "notes": ("notes", "नोट्स", "नोंदी", "નોંધો"),
    "reminders": ("reminders", "रिमाइंडर", "स्मरणपत्रे", "રિમાઇન્ડર"),
    "home": ("home", "होम", "मुख्यपृष्ठ", "હોમ"),
    "settings": ("settings", "सेटिंग्स", "सेटिंग्ज", "સેટિંગ્સ"),
}
CREATE = (
    ("create_task", "title", r"(?:(?:add|create) (?:a )?task(?: to)?|काम (?:जोड़ो|जोड़ो|जोडा)|કામ ઉમેરો)"),
    ("create_note", "body", r"(?:(?:take|add|save|write) (?:a )?note|नोट लिखो|नोंद लिहा|નોંધ લખો)"),
)
REMINDER = (
    r"remind me in (?P<minutes>\d{1,4}) minutes? to (?P<title>.+)",
    r"(?P<minutes>\d{1,4}) (?:मिनट बाद|मिनिटांनी|મિનિટ પછી) (?P<title>.+?) "
    r"(?:की याद दिलाओ|आठवण करून द्या|યાદ અપાવો)",
)
SAVED = {
    "create_task": ("Added the task", "काम जोड़ दिया", "काम जोडले", "કામ ઉમેર્યું"),
    "create_note": ("Saved the note", "नोट लिख लिया", "नोंद जतन केली", "નોંધ સાચવી"),
    "create_reminder": ("Reminder set", "रिमाइंडर लगा दिया", "स्मरणपत्र ठेवले", "રિમાઇન્ડર મૂક્યું"),
    "navigate": ("Opened", "खोल दिया", "उघडले", "ખોલ્યું"),
}


class CommandSession(Session):
    async def begin_turn(self, context: dict, utterance: str) -> LLMResponse:
        text = " ".join(utterance.split()).strip(" .?!।")
        preferred = LANGUAGES.get(context["user"]["preferred_language"], "en")
        if re.search(r"[\u0a80-\u0aff]", text):
            self.language = "gu"
        elif re.search(r"[\u0900-\u097f]", text):
            self.language = "mr" if preferred == "mr" or re.search("जोडा|उघडा|लिहा|मिनिटांनी", text) else "hi"
        else:
            self.language = preferred if not text.isascii() else "en"

        for tool, field, prefix in CREATE:
            match = re.fullmatch(prefix + r"[\s,:]+(.+)", text, re.IGNORECASE)
            if match:
                self.subject = match[1]
                return self.call(tool, {field: self.subject})

        for pattern in REMINDER:
            match = re.fullmatch(pattern, text, re.IGNORECASE)
            if match and int(match["minutes"]) > 0:
                now = datetime.fromisoformat(context["now"].split()[0])
                due = now + timedelta(minutes=int(match["minutes"]))
                self.subject = match["title"]
                return self.call("create_reminder", {"title": self.subject, "due_at": due.isoformat(timespec="minutes")})

        for screen, names in SCREENS.items():
            for name in names:
                if text.casefold() in (f"open {name}", f"show {name}", f"{name} खोलो", f"{name} उघडा", f"{name} ખોલો"):
                    self.subject = name
                    return self.call("navigate", {"screen": screen})
        return LLMResponse(text=HELP[self.language])

    def call(self, name: str, args: dict) -> LLMResponse:
        return LLMResponse(tool_calls=[ToolCall("command", name, args)], stop="tool_use")

    async def send_tool_results(self, results: list) -> LLMResponse:
        call, result = results[0]
        if result["status"] not in ("succeeded", "duplicate"):
            return LLMResponse(text=result.get("error") or result["summary"])
        label = SAVED[call.name][("en", "hi", "mr", "gu").index(self.language)]
        return LLMResponse(text=f"{label}: {self.subject}.")


class CommandProvider(Provider):
    name = "local"

    def session(self, system: str, tools: list) -> CommandSession:
        return CommandSession()
