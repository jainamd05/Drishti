"""Built-in tools. Each one is a typed input model + handler registered in the registry.

Handlers raise ToolError for anything the user should hear about (not found, ambiguous,
missing time). They return {"summary": str, "data": ...}; the executor marks success only
after the handler returns without raising.
"""
from __future__ import annotations

import ast
import operator
import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Any, Literal

from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .. import ui_schema
from ..timeutil import (
    DateError, describe_recurrence, fmt, next_occurrence, normalize_recurrence, now_local,
    parse_local_datetime,
)
from .base import Tool, ToolContext, ToolError, registry


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _dt(value: str, *, require_time: bool = True) -> datetime:
    try:
        return parse_local_datetime(value, require_time=require_time)
    except DateError as exc:
        raise ToolError(str(exc), code="invalid_datetime") from exc


def _rec(rec: dict | None, anchor: datetime) -> dict | None:
    try:
        return normalize_recurrence(rec, anchor)
    except DateError as exc:
        raise ToolError(str(exc), code="invalid_recurrence") from exc


def _require(ctx: ToolContext, table: str, row_id: str, label: str) -> dict[str, Any]:
    row = ctx.db.get(table, row_id)
    if not row:
        raise ToolError(f"No {label} with id {row_id}. Look it up first.", code="not_found")
    return row


def _create(ctx: ToolContext, table: str, values: dict[str, Any]) -> dict[str, Any]:
    row = ctx.db.insert(table, values)
    ctx.snapshots.append({"table": table, "id": row["id"], "before": None})
    ctx.changed.add(table)
    return row


def _update(ctx: ToolContext, table: str, row_id: str, values: dict[str, Any]) -> dict[str, Any]:
    ctx.snapshot(table, row_id)
    return ctx.db.update(table, row_id, values)  # type: ignore[return-value]


def _delete(ctx: ToolContext, table: str, row_id: str) -> None:
    ctx.snapshot(table, row_id)
    ctx.db.delete(table, row_id)


def exists(table: str, field: str, label: str):
    """Precheck factory: the referenced row must exist before we ask for confirmation."""
    def check(a: Any, ctx: ToolContext) -> None:
        _require(ctx, table, getattr(a, field), label)
    return check


def reg(name: str, description: str, model: type[BaseModel], category: str, **kw: Any):
    def deco(fn):
        registry.register(Tool(name=name, description=description, input_model=model, handler=fn,
                               category=category, **kw))
        return fn
    return deco


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold().strip()
    return re.sub(r"\s+", " ", text)


def digits(phone: str) -> str:
    d = re.sub(r"\D", "", phone or "")
    return d[-10:] if len(d) >= 10 else d


# Relationship words across English, Hindi, Marathi and Gujarati (incl. romanized forms)
# map to one canonical key so "call my son", "बेटे को फोन करो" and "dikra ne phone karo" resolve.
RELATION_SYNONYMS = {
    "son": ["son", "beta", "बेटा", "बेटे", "मुलगा", "मुलाला", "dikro", "dikra", "દીકરો", "દીકરા", "putra", "पुत्र"],
    "daughter": ["daughter", "beti", "बेटी", "मुलगी", "dikri", "દીકરી", "putri"],
    "wife": ["wife", "patni", "पत्नी", "बायको", "पत्नी", "પત્ની", "biwi"],
    "husband": ["husband", "pati", "पति", "नवरा", "પતિ"],
    "mother": ["mother", "mom", "maa", "mummy", "माँ", "मां", "आई", "મા", "મમ્મી", "ba"],
    "father": ["father", "dad", "papa", "पापा", "पिता", "बाबा", "वडील", "પપ્પા", "બાપુ"],
    "brother": ["brother", "bhai", "भाई", "भाऊ", "ભાઈ"],
    "sister": ["sister", "behen", "बहन", "बहीण", "તાઈ", "બહેન", "didi", "दीदी"],
    "doctor": ["doctor", "dr", "डॉक्टर", "ડૉક્ટર", "vaidya", "वैद्य"],
    "grandson": ["grandson", "pota", "पोता", "नातू", "પૌત્ર"],
    "granddaughter": ["granddaughter", "poti", "पोती", "नात", "પૌત્રી"],
    "friend": ["friend", "dost", "दोस्त", "मित्र", "મિત્ર"],
    "neighbour": ["neighbour", "neighbor", "padosi", "पड़ोसी", "शेजारी", "પાડોશી"],
}


def canonical_relation(word: str) -> str:
    w = norm(word)
    for key, words in RELATION_SYNONYMS.items():
        if w == key or w in [norm(x) for x in words]:
            return key
    return w


# =============================================================================
# Contacts
# =============================================================================

class FindContacts(Args):
    query: str = Field(description="Name, nickname, relationship (any language, e.g. 'son', 'बेटा') or phone digits")


@reg("find_contacts", "Search saved contacts by name, regional-script name, nickname, relationship or phone. "
     "Always use this to resolve who the user means before calling, messaging or editing a contact. "
     "If more than one matches, ask the user which one.", FindContacts, "contacts", read_only=True)
def find_contacts(ctx: ToolContext, a: FindContacts) -> dict:
    q = norm(a.query)
    rel = canonical_relation(q)
    qd = digits(q)
    matches = []
    for c in ctx.db.query("SELECT * FROM contacts ORDER BY pinned DESC, name"):
        names = [norm(c["name"]), norm(c["name_local"])] + [norm(n) for n in c["nicknames"]]
        score = 0
        if q in names:
            score = 3
        elif any(q and (q in n or n in q) for n in names if n):
            score = 2
        if c["relationship"] and canonical_relation(c["relationship"]) == rel:
            score = max(score, 3)
        if qd and len(qd) >= 4 and qd in digits(c["phone"]):
            score = max(score, 3)
        if score:
            matches.append((score, c))
    matches.sort(key=lambda x: -x[0])
    found = [c for _, c in matches]
    return {"summary": f"{len(found)} contact(s) match '{a.query}'", "data": found}


class CreateContact(Args):
    name: str = Field(min_length=1, max_length=80, description="Name as the user says it (Latin script is fine)")
    name_local: str = Field(default="", max_length=80, description="Name in regional script (Devanagari/Gujarati) if known")
    phone: str = Field(default="", description="Phone number exactly as the user said it. Never invent or guess digits.")
    relationship: str = Field(default="", max_length=40, description="Relationship to the user in English, e.g. son, daughter, doctor")
    nicknames: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=500)
    pinned: bool = Field(default=False, description="Show on the home screen")

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        v = v.strip()
        if v and not re.fullmatch(r"\+?[\d\s\-()]{6,20}", v):
            raise ValueError("Phone numbers may contain only digits, spaces, +, - and brackets.")
        if v and len(re.sub(r"\D", "", v)) < 6:
            raise ValueError("That phone number is too short; ask the user to repeat it.")
        return v


def _relationship_memory(ctx: ToolContext, contact: dict) -> None:
    if not contact.get("relationship") or not ctx.user["prefs"].get("memory_consent", True):
        return
    existing = ctx.db.one("SELECT * FROM memories WHERE ref_id = ? AND kind = 'relationship'", (contact["id"],))
    text = f"{contact['name']} is the user's {contact['relationship']}"
    if existing:
        _update(ctx, "memories", existing["id"], {"content": text, "subject": contact["name"]})
    else:
        _create(ctx, "memories", {"kind": "relationship", "subject": contact["name"], "content": text,
                                  "source": "contact", "ref_id": contact["id"]})


@reg("create_contact", "Save a new contact. Checks for duplicates (same phone or same name) and refuses "
     "to create one; the user can then choose to update the existing contact instead.", CreateContact,
     "contacts", undoable=True, describe=lambda a, c: f"Save contact {a.name}" + (f" ({a.relationship})" if a.relationship else ""))
def create_contact(ctx: ToolContext, a: CreateContact) -> dict:
    dupes = []
    for c in ctx.db.query("SELECT * FROM contacts"):
        if (a.phone and digits(a.phone) and digits(a.phone) == digits(c["phone"])) or norm(c["name"]) == norm(a.name):
            dupes.append(c)
    if dupes:
        raise ToolError(f"A similar contact already exists: {', '.join(d['name'] + ' ' + d['phone'] for d in dupes)}. "
                        "Ask whether to update that contact instead.", code="duplicate", data=dupes)
    row = _create(ctx, "contacts", a.model_dump())
    _relationship_memory(ctx, row)
    return {"summary": f"Saved {row['name']}" + (f" as your {row['relationship']}" if row["relationship"] else ""), "data": row}


class UpdateContact(Args):
    contact_id: str
    name: str | None = Field(default=None, max_length=80)
    name_local: str | None = None
    phone: str | None = None
    relationship: str | None = None
    nicknames: list[str] | None = None
    notes: str | None = None
    pinned: bool | None = None

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return CreateContact._phone(v) if v else v


@reg("update_contact", "Change fields of an existing contact (only the fields given).", UpdateContact, "contacts",
     undoable=True, describe=lambda a, c: f"Update contact {(c.db.get('contacts', a.contact_id) or {}).get('name', a.contact_id)}")
def update_contact(ctx: ToolContext, a: UpdateContact) -> dict:
    _require(ctx, "contacts", a.contact_id, "contact")
    changes = a.model_dump(exclude_none=True, exclude={"contact_id"})
    if not changes:
        raise ToolError("Nothing to change was given.", code="no_changes")
    row = _update(ctx, "contacts", a.contact_id, changes)
    if "relationship" in changes or "name" in changes:
        _relationship_memory(ctx, row)
    return {"summary": f"Updated {row['name']}: " + ", ".join(f"{k} → {v}" for k, v in changes.items()), "data": row}


class IdArg(Args):
    id: str


@reg("delete_contact", "Delete a contact permanently.", IdArg, "contacts", risk="high", requires_confirmation=True,
     undoable=True, permissions=("data.delete",),
     describe=lambda a, c: f"Delete contact {(c.db.get('contacts', a.id) or {}).get('name', a.id)}", precheck=exists("contacts", "id", "contact"))
def delete_contact(ctx: ToolContext, a: IdArg) -> dict:
    row = _require(ctx, "contacts", a.id, "contact")
    for m in ctx.db.query("SELECT id FROM memories WHERE ref_id = ?", (a.id,)):
        _delete(ctx, "memories", m["id"])
    _delete(ctx, "contacts", a.id)
    return {"summary": f"Deleted {row['name']}", "data": {"id": a.id}}


class MergeContacts(Args):
    keep_id: str
    remove_id: str


@reg("merge_contacts", "Merge a duplicate contact into another (fills missing fields, then removes the duplicate).",
     MergeContacts, "contacts", risk="medium", requires_confirmation=True, undoable=True, confirm_from_touch=True,
     describe=lambda a, c: f"Merge {(c.db.get('contacts', a.remove_id) or {}).get('name', '?')} into {(c.db.get('contacts', a.keep_id) or {}).get('name', '?')}")
def merge_contacts(ctx: ToolContext, a: MergeContacts) -> dict:
    keep = _require(ctx, "contacts", a.keep_id, "contact")
    drop = _require(ctx, "contacts", a.remove_id, "contact")
    merged = {k: keep[k] or drop[k] for k in ("name_local", "phone", "relationship", "notes")}
    merged["nicknames"] = sorted(set(keep["nicknames"]) | set(drop["nicknames"]) | ({drop["name"]} - {keep["name"]}))
    merged["pinned"] = keep["pinned"] or drop["pinned"]
    _update(ctx, "contacts", a.keep_id, merged)
    _delete(ctx, "contacts", a.remove_id)
    return {"summary": f"Merged {drop['name']} into {keep['name']}", "data": ctx.db.get("contacts", a.keep_id)}


@reg("find_duplicate_contacts", "List groups of contacts that look like duplicates (same phone or same name).",
     Args, "contacts", read_only=True)
def find_duplicate_contacts(ctx: ToolContext, a: Args) -> dict:
    groups: dict[str, list] = {}
    for c in ctx.db.query("SELECT * FROM contacts"):
        for key in filter(None, [digits(c["phone"]) and "p:" + digits(c["phone"]), "n:" + norm(c["name"])]):
            groups.setdefault(key, []).append(c)
    dupes = [g for g in groups.values() if len(g) > 1]
    return {"summary": f"{len(dupes)} possible duplicate group(s)", "data": dupes}


class Communicate(Args):
    contact_id: str
    message: str = Field(default="", max_length=1000, description="Message text (for sms/whatsapp)")
    channel: Literal["call", "sms", "whatsapp"] = "call"


@reg("contact_person", "Call or message a saved contact by opening the phone's dialer, SMS app or WhatsApp with "
     "everything filled in. The user still presses call/send in that app. Resolve the contact with find_contacts first.",
     Communicate, "communication", risk="high", requires_confirmation=True, permissions=("device",), confirm_from_touch=False,
     describe=lambda a, c: {"call": "Call", "sms": "Text", "whatsapp": "WhatsApp"}[a.channel] + " "
     + (c.db.get('contacts', a.contact_id) or {}).get('name', '?') + (f": “{a.message}”" if a.message else ""), precheck=exists("contacts", "contact_id", "contact"))
def contact_person(ctx: ToolContext, a: Communicate) -> dict:
    c = _require(ctx, "contacts", a.contact_id, "contact")
    if not c["phone"]:
        raise ToolError(f"{c['name']} has no phone number saved. Ask the user for it.", code="missing_phone")
    num = re.sub(r"[^\d+]", "", c["phone"])
    if a.channel == "call":
        url = f"tel:{num}"
    elif a.channel == "sms":
        url = f"sms:{num}?body={quote(a.message)}"
    else:
        wa = num.lstrip("+")
        if len(wa) == 10:
            wa = "91" + wa
        url = f"https://wa.me/{wa}?text={quote(a.message)}"
    label = {"call": f"Call {c['name']}", "sms": f"Text {c['name']}", "whatsapp": f"WhatsApp {c['name']}"}[a.channel]
    ctx.client_actions.append({"type": "open_url", "url": url, "label": label, "kind": a.channel, "contact": c["name"]})
    return {"summary": f"Opening {a.channel} for {c['name']}. The final call/send happens in that app.", "data": {"url": url}}


# =============================================================================
# Reminders (app-level scheduled notifications - NOT system alarms)
# =============================================================================

class Recurrence(Args):
    freq: Literal["hourly", "daily", "weekly", "monthly", "yearly"]
    interval: int = Field(default=1, ge=1, le=366)
    times: list[str] | None = Field(default=None, description="HH:MM times within each day (daily/weekly), e.g. ['08:00','20:00']")
    weekdays: list[int] | None = Field(default=None, description="0=Monday … 6=Sunday (weekly)")
    until: str | None = Field(default=None, description="Last date YYYY-MM-DD")


class CreateReminder(Args):
    title: str = Field(min_length=1, max_length=120)
    due_at: str = Field(description="First occurrence, local time YYYY-MM-DDTHH:MM. Must include a time the user actually gave.")
    recurrence: Recurrence | None = None
    importance: Literal["low", "normal", "high"] = "normal"
    notes: str = Field(default="", max_length=500)


def _rem_desc(a: Any, c: ToolContext) -> str:
    return f"Reminder “{a.title}” at {a.due_at}" + (f", {describe_recurrence(a.recurrence.model_dump(exclude_none=True))}" if a.recurrence else "")


@reg("create_reminder", "Create an app reminder: Drishti shows a notification at the time (and repeats if recurring). "
     "This is not the phone's alarm clock. Never guess the time; ask if it was not given.",
     CreateReminder, "reminders", undoable=True, describe=_rem_desc)
def create_reminder(ctx: ToolContext, a: CreateReminder) -> dict:
    due = _dt(a.due_at)
    rec = _rec(a.recurrence.model_dump(exclude_none=True) if a.recurrence else None, due)
    now = now_local(ctx.tz)
    if due < now - timedelta(minutes=1):
        if rec:
            due = next_occurrence(rec, due, now) or due
        else:
            raise ToolError(f"{fmt(due)} is in the past (it is now {fmt(now)}). Ask for a future time.", code="past_time")
    row = _create(ctx, "reminders", {"title": a.title, "due_at": fmt(due), "recurrence": rec,
                                     "importance": a.importance, "notes": a.notes})
    return {"summary": f"Reminder “{row['title']}” set for {row['due_at']} ({describe_recurrence(rec)})", "data": row}


class UpdateReminder(Args):
    reminder_id: str
    title: str | None = None
    due_at: str | None = Field(default=None, description="New next occurrence YYYY-MM-DDTHH:MM")
    recurrence: Recurrence | None = None
    remove_recurrence: bool = False
    importance: Literal["low", "normal", "high"] | None = None
    notes: str | None = None


@reg("update_reminder", "Change a reminder's title, time, repeat schedule or importance.", UpdateReminder, "reminders",
     undoable=True, describe=lambda a, c: f"Update reminder “{(c.db.get('reminders', a.reminder_id) or {}).get('title', '?')}”")
def update_reminder(ctx: ToolContext, a: UpdateReminder) -> dict:
    old = _require(ctx, "reminders", a.reminder_id, "reminder")
    changes: dict[str, Any] = {k: v for k, v in {"title": a.title, "importance": a.importance, "notes": a.notes}.items() if v is not None}
    due = _dt(a.due_at) if a.due_at else _dt(old["due_at"])
    if a.due_at:
        changes["due_at"] = fmt(due)
        changes["snoozed_until"] = None
        changes["status"] = "active"
    if a.remove_recurrence:
        changes["recurrence"] = None
    elif a.recurrence:
        changes["recurrence"] = _rec(a.recurrence.model_dump(exclude_none=True), due)
    if not changes:
        raise ToolError("Nothing to change was given.", code="no_changes")
    row = _update(ctx, "reminders", a.reminder_id, changes)
    return {"summary": f"Updated reminder “{row['title']}” → {row['due_at']} ({describe_recurrence(row['recurrence'])})", "data": row}


class SnoozeReminder(Args):
    reminder_id: str
    minutes: int = Field(default=10, ge=1, le=24 * 60)


@reg("snooze_reminder", "Snooze a reminder for some minutes.", SnoozeReminder, "reminders", undoable=True)
def snooze_reminder(ctx: ToolContext, a: SnoozeReminder) -> dict:
    _require(ctx, "reminders", a.reminder_id, "reminder")
    until = now_local(ctx.tz) + timedelta(minutes=a.minutes)
    row = _update(ctx, "reminders", a.reminder_id, {"snoozed_until": fmt(until), "status": "active"})
    return {"summary": f"Snoozed “{row['title']}” until {fmt(until)}", "data": row}


@reg("complete_reminder", "Mark a reminder as done. One-time reminders finish; recurring ones move to the next time.",
     IdArg, "reminders", undoable=True)
def complete_reminder(ctx: ToolContext, a: IdArg) -> dict:
    r = _require(ctx, "reminders", a.id, "reminder")
    now = now_local(ctx.tz)
    changes: dict[str, Any] = {"last_completed_at": fmt(now), "snoozed_until": None}
    if r["recurrence"]:
        # The scheduler moves due_at forward when an occurrence fires. If there is no fired,
        # unacknowledged occurrence, the user is finishing the upcoming one early: skip it.
        open_fired = ctx.db.one("SELECT id FROM notifications WHERE ref_type='reminder' AND ref_id=? AND status!='done'", (a.id,))
        if not open_fired:
            due = _dt(r["due_at"])
            nxt = next_occurrence(r["recurrence"], due, due)
            if nxt:
                changes["due_at"] = fmt(nxt)
            else:
                changes["status"] = "done"
    else:
        changes["status"] = "done"
    row = _update(ctx, "reminders", a.id, changes)
    for n in ctx.db.query("SELECT id FROM notifications WHERE ref_type='reminder' AND ref_id=? AND status!='done'", (a.id,)):
        ctx.db.update("notifications", n["id"], {"status": "done", "acted_at": fmt(now)})
    ctx.changed.add("notifications")
    nxt = f" Next: {row['due_at']}" if row["status"] == "active" else ""
    return {"summary": f"Marked “{row['title']}” done.{nxt}", "data": row}


@reg("cancel_reminder", "Cancel (delete) a reminder.", IdArg, "reminders", risk="medium", requires_confirmation=True,
     undoable=True, permissions=("data.delete",),
     describe=lambda a, c: f"Cancel reminder “{(c.db.get('reminders', a.id) or {}).get('title', '?')}”", precheck=exists("reminders", "id", "reminder"))
def cancel_reminder(ctx: ToolContext, a: IdArg) -> dict:
    r = _require(ctx, "reminders", a.id, "reminder")
    _delete(ctx, "reminders", a.id)
    return {"summary": f"Cancelled reminder “{r['title']}”", "data": {"id": a.id}}


class AlarmArgs(Args):
    time: str = Field(description="HH:MM 24h")
    label: str = ""


@reg("prepare_system_alarm", "Prepare a real alarm in the phone's own Clock app (Android). Drishti cannot set system "
     "alarms by itself; this opens the Clock app with the time filled in for the user to save.", AlarmArgs, "device",
     permissions=("device",))
def prepare_system_alarm(ctx: ToolContext, a: AlarmArgs) -> dict:
    try:
        hh, mm = [int(x) for x in a.time.split(":")[:2]]
        assert 0 <= hh < 24 and 0 <= mm < 60
    except Exception as exc:  # noqa: BLE001
        raise ToolError("Give the alarm time as HH:MM.", code="invalid_time") from exc
    label = re.sub(r"[;#]", " ", a.label)[:40]
    url = (f"intent:#Intent;action=android.intent.action.SET_ALARM;i.android.intent.extra.alarm.HOUR={hh};"
           f"i.android.intent.extra.alarm.MINUTES={mm};S.android.intent.extra.alarm.MESSAGE={label};end")
    ctx.client_actions.append({"type": "open_url", "url": url, "label": f"Set alarm {hh:02d}:{mm:02d} in Clock",
                               "note": "Works in Chrome on Android. Elsewhere, set it in your Clock app."})
    return {"summary": f"Ready to set a {hh:02d}:{mm:02d} alarm in the Clock app — tap the button to open it.", "data": {"url": url}}


# =============================================================================
# Tasks
# =============================================================================

class CreateTask(Args):
    title: str = Field(min_length=1, max_length=160)
    due_at: str | None = Field(default=None, description="YYYY-MM-DD or YYYY-MM-DDTHH:MM if the user gave a deadline")
    priority: Literal["low", "normal", "high"] = "normal"
    notes: str = Field(default="", max_length=1000)
    parent_id: str | None = Field(default=None, description="Parent task id when this is a sub-step of a bigger goal")
    depends_on: list[str] = Field(default_factory=list, description="Ids of tasks that must be done first")
    recurrence: Recurrence | None = None


def _check_task_refs(ctx: ToolContext, ids: list[str], parent: str | None) -> None:
    for tid in ids + ([parent] if parent else []):
        _require(ctx, "tasks", tid, "task")


@reg("create_task", "Create a task (optionally with a deadline, priority, parent goal or dependencies).", CreateTask,
     "tasks", undoable=True, describe=lambda a, c: f"Task “{a.title}”" + (f" due {a.due_at}" if a.due_at else ""))
def create_task(ctx: ToolContext, a: CreateTask) -> dict:
    due = _dt(a.due_at, require_time=False) if a.due_at else None
    _check_task_refs(ctx, a.depends_on, a.parent_id)
    due_s = (fmt(due) if a.due_at and len(a.due_at.strip()) > 10 else due.date().isoformat()) if due else None
    rec = _rec(a.recurrence.model_dump(exclude_none=True), due or now_local(ctx.tz)) if a.recurrence else None
    row = _create(ctx, "tasks", {"title": a.title, "due_at": due_s, "priority": a.priority, "notes": a.notes,
                                 "parent_id": a.parent_id, "depends_on": a.depends_on, "recurrence": rec})
    return {"summary": f"Added task “{row['title']}”" + (f" due {due_s}" if due_s else ""), "data": row}


class UpdateTask(Args):
    task_id: str
    title: str | None = None
    due_at: str | None = None
    clear_due: bool = False
    priority: Literal["low", "normal", "high"] | None = None
    notes: str | None = None
    depends_on: list[str] | None = None


@reg("update_task", "Edit a task: title, deadline (reschedule), priority, notes or dependencies.", UpdateTask, "tasks",
     undoable=True, describe=lambda a, c: f"Update task “{(c.db.get('tasks', a.task_id) or {}).get('title', '?')}”")
def update_task(ctx: ToolContext, a: UpdateTask) -> dict:
    _require(ctx, "tasks", a.task_id, "task")
    changes = a.model_dump(exclude_none=True, exclude={"task_id", "clear_due", "due_at"})
    if a.depends_on is not None:
        if a.task_id in a.depends_on:
            raise ToolError("A task cannot depend on itself.", code="invalid")
        _check_task_refs(ctx, a.depends_on, None)
    if a.due_at:
        due = _dt(a.due_at, require_time=False)
        changes["due_at"] = fmt(due) if len(a.due_at.strip()) > 10 else due.date().isoformat()
    if a.clear_due:
        changes["due_at"] = None
    if not changes:
        raise ToolError("Nothing to change was given.", code="no_changes")
    row = _update(ctx, "tasks", a.task_id, changes)
    return {"summary": f"Updated task “{row['title']}”", "data": row}


class CompleteTask(Args):
    task_id: str
    done: bool = True


@reg("complete_task", "Mark a task done (or reopen it with done=false). Blocked if a dependency is still open.",
     CompleteTask, "tasks", undoable=True)
def complete_task(ctx: ToolContext, a: CompleteTask) -> dict:
    t = _require(ctx, "tasks", a.task_id, "task")
    if a.done:
        open_deps = [d for d in (ctx.db.get("tasks", i) for i in t["depends_on"]) if d and d["status"] != "done"]
        if open_deps:
            raise ToolError("First finish: " + ", ".join(d["title"] for d in open_deps), code="blocked", data=open_deps)
    now = now_local(ctx.tz)
    if a.done and t["recurrence"] and t["due_at"]:
        anchor = _dt(t["due_at"], require_time=False)
        nxt = next_occurrence(t["recurrence"], anchor, max(now, anchor))
        if nxt:
            row = _update(ctx, "tasks", a.task_id, {"due_at": fmt(nxt) if len(t["due_at"]) > 10 else nxt.date().isoformat(),
                                                    "completed_at": fmt(now)})
            return {"summary": f"Done for now. “{row['title']}” is next due {row['due_at']}", "data": row}
    row = _update(ctx, "tasks", a.task_id, {"status": "done" if a.done else "open", "completed_at": fmt(now) if a.done else None})
    return {"summary": f"{'Completed' if a.done else 'Reopened'} “{row['title']}”", "data": row}


@reg("delete_task", "Delete a task.", IdArg, "tasks", risk="medium", requires_confirmation=True, undoable=True,
     permissions=("data.delete",), describe=lambda a, c: f"Delete task “{(c.db.get('tasks', a.id) or {}).get('title', '?')}”", precheck=exists("tasks", "id", "task"))
def delete_task(ctx: ToolContext, a: IdArg) -> dict:
    t = _require(ctx, "tasks", a.id, "task")
    _delete(ctx, "tasks", a.id)
    return {"summary": f"Deleted task “{t['title']}”", "data": {"id": a.id}}


class BreakDown(Args):
    goal: str = Field(min_length=1, max_length=160)
    steps: list[str] = Field(min_length=1, max_length=12, description="Small concrete steps, in order")
    due_at: str | None = Field(default=None, description="Deadline for the whole goal, if given")
    sequential: bool = Field(default=True, description="Each step depends on the previous one")


@reg("break_down_goal", "Turn a bigger goal into a parent task with ordered sub-tasks (you write the steps).",
     BreakDown, "tasks", undoable=True, describe=lambda a, c: f"Plan “{a.goal}” in {len(a.steps)} steps")
def break_down_goal(ctx: ToolContext, a: BreakDown) -> dict:
    parent = create_task(ctx, CreateTask(title=a.goal, due_at=a.due_at))["data"]
    prev = None
    children = []
    for step in a.steps:
        child = create_task(ctx, CreateTask(title=step, parent_id=parent["id"], depends_on=[prev] if (a.sequential and prev) else []))["data"]
        children.append(child)
        prev = child["id"]
    return {"summary": f"Planned “{a.goal}” as {len(children)} steps", "data": {"goal": parent, "steps": children}}


class Plan(Args):
    day: str | None = Field(default=None, description="YYYY-MM-DD; default today")
    days: int = Field(default=1, ge=1, le=7, description="1 for a daily plan, 7 for a weekly plan")


@reg("get_schedule", "Daily or weekly schedule/briefing: appointments, reminders and tasks per day, overdue items and "
     "time conflicts (overlapping appointments/reminders). Use for 'what's my day', briefings and planning.",
     Plan, "planning", read_only=True)
def get_schedule(ctx: ToolContext, a: Plan) -> dict:
    start = date.fromisoformat(a.day) if a.day else now_local(ctx.tz).date()
    end = start + timedelta(days=a.days)
    s, e = start.isoformat(), end.isoformat()
    events = ctx.db.query("SELECT * FROM events WHERE starts_at >= ? AND starts_at < ? ORDER BY starts_at", (s, e))
    tasks = ctx.db.query("SELECT * FROM tasks WHERE status='open' AND due_at >= ? AND due_at < ? ORDER BY due_at", (s, e))
    overdue = ctx.db.query("SELECT * FROM tasks WHERE status='open' AND due_at < ? ORDER BY due_at", (s,))
    undated = ctx.db.query("SELECT * FROM tasks WHERE status='open' AND due_at IS NULL ORDER BY priority='high' DESC, created_at LIMIT 10")
    reminders = []
    for r in ctx.db.query("SELECT * FROM reminders WHERE status='active'"):
        due = _dt(r["due_at"])
        occ = due
        guard = 0
        while occ and occ.date() < end and guard < 100:
            if occ.date() >= start:
                reminders.append({**r, "occurs_at": fmt(occ)})
            occ = next_occurrence(r["recurrence"], due, occ) if r["recurrence"] else None
            guard += 1
    reminders.sort(key=lambda r: r["occurs_at"])
    timed = [(x["starts_at"], x.get("ends_at") or fmt(_dt(x["starts_at"]) + timedelta(hours=1)), "event", x["title"]) for x in events]
    conflicts = []
    for i, (s1, e1, _, t1) in enumerate(timed):
        for s2, e2, _, t2 in timed[i + 1:]:
            if s1 < e2 and s2 < e1:
                conflicts.append(f"“{t1}” overlaps “{t2}”")
    for r in reminders:
        for s1, e1, _, t1 in timed:
            if s1 <= r["occurs_at"] < e1:
                conflicts.append(f"Reminder “{r['title']}” at {r['occurs_at'][11:]} falls during “{t1}”")
    data = {"from": s, "to": (end - timedelta(days=1)).isoformat(), "events": events, "reminders": reminders,
            "tasks_due": tasks, "overdue_tasks": overdue, "undated_open_tasks": undated, "conflicts": conflicts}
    return {"summary": f"{len(events)} appointment(s), {len(reminders)} reminder(s), {len(tasks)} task(s) due, "
                       f"{len(overdue)} overdue, {len(conflicts)} conflict(s)", "data": data}


class Reschedule(Args):
    to_day: str = Field(description="YYYY-MM-DD to move the incomplete tasks to")
    task_ids: list[str] | None = Field(default=None, description="Specific tasks; default = all overdue open tasks")


@reg("reschedule_incomplete_tasks", "Move incomplete (overdue) tasks to another day. Asks the user first.",
     Reschedule, "planning", risk="medium", requires_confirmation=True, undoable=True,
     describe=lambda a, c: f"Move {'selected' if a.task_ids else 'all overdue'} tasks to {a.to_day}")
def reschedule_incomplete_tasks(ctx: ToolContext, a: Reschedule) -> dict:
    target = _dt(a.to_day, require_time=False).date().isoformat()
    if a.task_ids:
        rows = [_require(ctx, "tasks", t, "task") for t in a.task_ids]
    else:
        rows = ctx.db.query("SELECT * FROM tasks WHERE status='open' AND due_at < ?", (now_local(ctx.tz).date().isoformat(),))
    for t in rows:
        _update(ctx, "tasks", t["id"], {"due_at": target})
    return {"summary": f"Moved {len(rows)} task(s) to {target}", "data": [t["id"] for t in rows]}


# =============================================================================
# Calendar
# =============================================================================

class CreateEvent(Args):
    title: str = Field(min_length=1, max_length=160)
    starts_at: str = Field(description="YYYY-MM-DDTHH:MM local. Ask if the date or time was not given.")
    ends_at: str | None = None
    location: str = ""
    notes: str = ""
    contact_id: str | None = Field(default=None, description="Related contact (e.g. the doctor), if saved")
    remind_minutes_before: int | None = Field(default=None, ge=0, le=7 * 24 * 60, description="Also create a reminder this long before")


@reg("create_event", "Add an appointment to Drishti's calendar (optionally with a reminder before it). "
     "Reports conflicts with existing appointments.", CreateEvent, "calendar", undoable=True,
     describe=lambda a, c: f"Appointment “{a.title}” at {a.starts_at}")
def create_event(ctx: ToolContext, a: CreateEvent) -> dict:
    start = _dt(a.starts_at)
    end = _dt(a.ends_at) if a.ends_at else start + timedelta(hours=1)
    if end <= start:
        raise ToolError("The end time must be after the start time.", code="invalid_datetime")
    if a.contact_id:
        _require(ctx, "contacts", a.contact_id, "contact")
    clashes = [e for e in ctx.db.query("SELECT * FROM events") if e["starts_at"] < fmt(end) and fmt(start) < (e["ends_at"] or fmt(_dt(e["starts_at"]) + timedelta(hours=1)))]
    row = _create(ctx, "events", {"title": a.title, "starts_at": fmt(start), "ends_at": fmt(end), "location": a.location,
                                  "notes": a.notes, "contact_id": a.contact_id})
    summary = f"Added “{row['title']}” on {row['starts_at']}"
    if a.remind_minutes_before is not None:
        at = start - timedelta(minutes=a.remind_minutes_before)
        if at > now_local(ctx.tz):
            create_reminder(ctx, CreateReminder(title=a.title, due_at=fmt(at), importance="high"))
            summary += f", with a reminder at {fmt(at)}"
    if clashes:
        summary += ". Note: it overlaps " + ", ".join(f"“{c['title']}”" for c in clashes)
    return {"summary": summary, "data": {**row, "conflicts": clashes}}


class UpdateEvent(Args):
    event_id: str
    title: str | None = None
    starts_at: str | None = None
    ends_at: str | None = None
    location: str | None = None
    notes: str | None = None


@reg("update_event", "Change an appointment (title, time, place, notes).", UpdateEvent, "calendar", undoable=True)
def update_event(ctx: ToolContext, a: UpdateEvent) -> dict:
    old = _require(ctx, "events", a.event_id, "appointment")
    changes = a.model_dump(exclude_none=True, exclude={"event_id"})
    if a.starts_at:
        start = _dt(a.starts_at)
        changes["starts_at"] = fmt(start)
        if not a.ends_at and old["ends_at"]:
            dur = _dt(old["ends_at"]) - _dt(old["starts_at"])
            changes["ends_at"] = fmt(start + dur)
    if a.ends_at:
        changes["ends_at"] = fmt(_dt(a.ends_at))
    if not changes:
        raise ToolError("Nothing to change was given.", code="no_changes")
    row = _update(ctx, "events", a.event_id, changes)
    return {"summary": f"Updated “{row['title']}” → {row['starts_at']}", "data": row}


@reg("delete_event", "Remove an appointment.", IdArg, "calendar", risk="medium", requires_confirmation=True,
     undoable=True, permissions=("data.delete",),
     describe=lambda a, c: f"Delete appointment “{(c.db.get('events', a.id) or {}).get('title', '?')}”", precheck=exists("events", "id", "appointment"))
def delete_event(ctx: ToolContext, a: IdArg) -> dict:
    e = _require(ctx, "events", a.id, "appointment")
    _delete(ctx, "events", a.id)
    return {"summary": f"Deleted “{e['title']}”", "data": {"id": a.id}}


# =============================================================================
# Notes, lists, expenses
# =============================================================================

class CreateNote(Args):
    title: str = Field(default="", max_length=120)
    body: str = Field(min_length=1, max_length=10000)
    tags: list[str] = Field(default_factory=list)


@reg("create_note", "Save a note.", CreateNote, "notes", undoable=True, describe=lambda a, c: f"Note “{a.title or a.body[:30]}”")
def create_note(ctx: ToolContext, a: CreateNote) -> dict:
    row = _create(ctx, "notes", {"title": a.title or a.body[:40], "body": a.body, "tags": a.tags})
    return {"summary": f"Saved note “{row['title']}”", "data": row}


class UpdateNote(Args):
    note_id: str
    title: str | None = None
    body: str | None = None
    append: str | None = Field(default=None, description="Text to add at the end")
    tags: list[str] | None = None


@reg("update_note", "Edit or append to a note.", UpdateNote, "notes", undoable=True)
def update_note(ctx: ToolContext, a: UpdateNote) -> dict:
    n = _require(ctx, "notes", a.note_id, "note")
    changes = a.model_dump(exclude_none=True, exclude={"note_id", "append"})
    if a.append:
        changes["body"] = (changes.get("body", n["body"]) + "\n" + a.append).strip()
    row = _update(ctx, "notes", a.note_id, changes)
    return {"summary": f"Updated note “{row['title']}”", "data": row}


@reg("delete_note", "Delete a note.", IdArg, "notes", risk="medium", requires_confirmation=True, undoable=True,
     permissions=("data.delete",), describe=lambda a, c: f"Delete note “{(c.db.get('notes', a.id) or {}).get('title', '?')}”", precheck=exists("notes", "id", "note"))
def delete_note(ctx: ToolContext, a: IdArg) -> dict:
    n = _require(ctx, "notes", a.id, "note")
    _delete(ctx, "notes", a.id)
    return {"summary": f"Deleted note “{n['title']}”", "data": {"id": a.id}}


class ListItems(Args):
    list_name: str = Field(default="Shopping", max_length=60)
    items: list[str] = Field(min_length=1, max_length=50, description="Item text, optionally with quantity e.g. '2 kg rice'")


def _list_by_name(ctx: ToolContext, name: str, create: bool) -> dict | None:
    for lst in ctx.db.query("SELECT * FROM lists"):
        if norm(lst["name"]) == norm(name):
            return lst
    return _create(ctx, "lists", {"name": name.strip().title()}) if create else None


@reg("add_list_items", "Add items to a list such as the shopping list (created if needed).", ListItems, "lists",
     undoable=True, describe=lambda a, c: f"Add {len(a.items)} item(s) to {a.list_name}")
def add_list_items(ctx: ToolContext, a: ListItems) -> dict:
    lst = _list_by_name(ctx, a.list_name, True)
    rows = []
    for text in a.items:
        m = re.match(r"^\s*(\d+(?:\.\d+)?\s*(?:kg|g|l|ml|litre|liter|dozen|packet|pack|pcs)?)\s+(.+)$", text, re.I)
        qty, label = (m.group(1), m.group(2)) if m else ("", text.strip())
        rows.append(_create(ctx, "list_items", {"list_id": lst["id"], "text": label, "quantity": qty}))
    return {"summary": f"Added {', '.join(r['text'] for r in rows)} to {lst['name']}", "data": {"list": lst, "items": rows}}


class ListItemUpdate(Args):
    item_id: str
    done: bool | None = None
    remove: bool = False


@reg("update_list_item", "Tick off or remove a list item.", ListItemUpdate, "lists", undoable=True)
def update_list_item(ctx: ToolContext, a: ListItemUpdate) -> dict:
    item = _require(ctx, "list_items", a.item_id, "list item")
    if a.remove:
        _delete(ctx, "list_items", a.item_id)
        return {"summary": f"Removed {item['text']}", "data": {"id": a.item_id}}
    row = _update(ctx, "list_items", a.item_id, {"done": bool(a.done) if a.done is not None else not item["done"]})
    return {"summary": f"{row['text']}: {'done' if row['done'] else 'not done'}", "data": row}


class ClearList(Args):
    list_name: str
    only_done: bool = True


@reg("clear_list", "Remove ticked (or all) items from a list.", ClearList, "lists", risk="medium",
     requires_confirmation=True, undoable=True, permissions=("data.delete",),
     describe=lambda a, c: f"Clear {'ticked' if a.only_done else 'all'} items from {a.list_name}")
def clear_list(ctx: ToolContext, a: ClearList) -> dict:
    lst = _list_by_name(ctx, a.list_name, False)
    if not lst:
        raise ToolError(f"There is no list called {a.list_name}.", code="not_found")
    rows = ctx.db.query("SELECT id FROM list_items WHERE list_id=?" + (" AND done=1" if a.only_done else ""), (lst["id"],))
    for r in rows:
        _delete(ctx, "list_items", r["id"])
    return {"summary": f"Removed {len(rows)} item(s) from {lst['name']}", "data": len(rows)}


class AddExpense(Args):
    amount: float = Field(gt=0, lt=10_000_000, description="Amount in rupees")
    category: str = Field(default="other", max_length=40, description="e.g. groceries, medicine, bills, travel, household")
    note: str = Field(default="", max_length=200)
    spent_on: str | None = Field(default=None, description="YYYY-MM-DD; default today")


@reg("add_expense", "Record a household expense.", AddExpense, "expenses", undoable=True,
     describe=lambda a, c: f"Expense ₹{a.amount:g} for {a.category}")
def add_expense(ctx: ToolContext, a: AddExpense) -> dict:
    day = _dt(a.spent_on, require_time=False).date().isoformat() if a.spent_on else now_local(ctx.tz).date().isoformat()
    row = _create(ctx, "expenses", {"amount": round(a.amount, 2), "category": a.category.lower(), "note": a.note, "spent_on": day})
    return {"summary": f"Recorded ₹{row['amount']:g} for {row['category']} on {day}", "data": row}


class ExpenseSummary(Args):
    month: str | None = Field(default=None, description="YYYY-MM; default this month")
    budget: float | None = Field(default=None, gt=0, description="Monthly budget to compare against")


@reg("expense_summary", "Totals by category for a month, and how it compares with a budget.", ExpenseSummary,
     "expenses", read_only=True)
def expense_summary(ctx: ToolContext, a: ExpenseSummary) -> dict:
    month = a.month or now_local(ctx.tz).strftime("%Y-%m")
    rows = ctx.db.query("SELECT category, ROUND(SUM(amount),2) AS total, COUNT(*) AS n FROM expenses WHERE spent_on LIKE ? GROUP BY category ORDER BY total DESC", (month + "%",))
    total = round(sum(r["total"] for r in rows), 2)
    data: dict[str, Any] = {"month": month, "total": total, "by_category": rows}
    s = f"₹{total:g} spent in {month}"
    if a.budget:
        data["budget"] = a.budget
        data["remaining"] = round(a.budget - total, 2)
        s += f"; ₹{data['remaining']:g} left of ₹{a.budget:g}"
    return {"summary": s, "data": data}


@reg("delete_expense", "Delete an expense record.", IdArg, "expenses", risk="medium", requires_confirmation=True,
     undoable=True, permissions=("data.delete",), precheck=exists("expenses", "id", "expense"))
def delete_expense(ctx: ToolContext, a: IdArg) -> dict:
    e = _require(ctx, "expenses", a.id, "expense")
    _delete(ctx, "expenses", a.id)
    return {"summary": f"Deleted expense ₹{e['amount']:g}", "data": {"id": a.id}}


# =============================================================================
# Search, calculation, weather
# =============================================================================

class SearchArgs(Args):
    query: str = Field(min_length=1, max_length=100)


@reg("search_everything", "Search across contacts, tasks, reminders, appointments, notes, lists and memories.",
     SearchArgs, "search", read_only=True)
def search_everything(ctx: ToolContext, a: SearchArgs) -> dict:
    like = f"%{a.query}%"
    out = {
        "contacts": ctx.db.query("SELECT * FROM contacts WHERE name LIKE ? OR name_local LIKE ? OR nicknames LIKE ? OR relationship LIKE ? OR notes LIKE ?", (like,) * 5),
        "tasks": ctx.db.query("SELECT * FROM tasks WHERE title LIKE ? OR notes LIKE ?", (like, like)),
        "reminders": ctx.db.query("SELECT * FROM reminders WHERE title LIKE ? OR notes LIKE ?", (like, like)),
        "events": ctx.db.query("SELECT * FROM events WHERE title LIKE ? OR location LIKE ? OR notes LIKE ?", (like,) * 3),
        "notes": ctx.db.query("SELECT * FROM notes WHERE title LIKE ? OR body LIKE ?", (like, like)),
        "list_items": ctx.db.query("SELECT * FROM list_items WHERE text LIKE ?", (like,)),
        "memories": ctx.db.query("SELECT * FROM memories WHERE content LIKE ? OR subject LIKE ?", (like, like)),
    }
    n = sum(len(v) for v in out.values())
    return {"summary": f"{n} result(s) for “{a.query}”", "data": out}


class CalcArgs(Args):
    expression: str = Field(max_length=200, description="Arithmetic only, e.g. '(450*3)+120' or '18% of 2500' as '2500*18/100'")


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.FloorDiv: operator.floordiv}


def safe_eval(expr: str) -> float:
    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            if isinstance(node.op, ast.Pow) and abs(ev(node.right)) > 100:
                raise ValueError("exponent too large")
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ValueError("Only numbers and + - * / % ** ( ) are allowed")
    return ev(ast.parse(expr.replace("×", "*").replace("÷", "/").replace(",", ""), mode="eval"))


@reg("calculate", "Exact arithmetic (totals, percentages, splitting bills). Use instead of mental math.", CalcArgs,
     "utility", read_only=True)
def calculate(ctx: ToolContext, a: CalcArgs) -> dict:
    try:
        value = safe_eval(a.expression)
    except ZeroDivisionError as exc:
        raise ToolError("Cannot divide by zero.", code="invalid") from exc
    except Exception as exc:  # noqa: BLE001
        raise ToolError(f"Could not calculate: {exc}", code="invalid") from exc
    value = round(value, 6)
    return {"summary": f"{a.expression} = {value:g}", "data": value}


class WeatherArgs(Args):
    city: str | None = Field(default=None, description="Default: the user's saved city")


@reg("get_weather", "Current weather and today's forecast from Open-Meteo (needs internet).", WeatherArgs,
     "utility", read_only=True, permissions=("network",))
def get_weather(ctx: ToolContext, a: WeatherArgs) -> dict:
    from ..config import settings
    city = a.city or ctx.user["prefs"].get("city")
    if not settings.weather_enabled:
        raise ToolError("The weather service is turned off on this server.", code="unavailable")
    if not city:
        raise ToolError("I don't know your city yet. Ask the user which city.", code="missing_city")
    try:
        g = httpx.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1}, timeout=8).json()
        if not g.get("results"):
            raise ToolError(f"Could not find a place called {city}.", code="not_found")
        place = g["results"][0]
        w = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=8, params={
            "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto",
            "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max", "forecast_days": 1}).json()
    except httpx.HTTPError as exc:
        raise ToolError("The weather service could not be reached (offline?).", code="network") from exc
    cur, day = w.get("current", {}), w.get("daily", {})
    data = {"place": f"{place['name']}, {place.get('admin1', '')}".strip(", "), "temperature_c": cur.get("temperature_2m"),
            "humidity": cur.get("relative_humidity_2m"), "wind_kmh": cur.get("wind_speed_10m"),
            "condition": WEATHER_CODES.get(cur.get("weather_code"), "unknown"),
            "max_c": (day.get("temperature_2m_max") or [None])[0], "min_c": (day.get("temperature_2m_min") or [None])[0],
            "rain_chance": (day.get("precipitation_probability_max") or [None])[0]}
    return {"summary": f"{data['place']}: {data['temperature_c']}°C, {data['condition']}", "data": data}


WEATHER_CODES = {0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog",
                 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
                 71: "light snow", 73: "snow", 75: "heavy snow", 80: "rain showers", 81: "rain showers",
                 82: "violent rain showers", 95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail"}


# =============================================================================
# Personal memory
# =============================================================================

MEMORY_KINDS = Literal["relationship", "preference", "important_date", "routine", "responsibility", "vocabulary", "fact"]


class Remember(Args):
    content: str = Field(min_length=1, max_length=500, description="The fact, in a short sentence")
    kind: MEMORY_KINDS = "fact"
    subject: str = Field(default="", max_length=80, description="Who/what it is about")


@reg("remember", "Save something to personal memory. Only when the user asks you to remember it, or it is clearly a "
     "lasting personal fact they shared (relationship, routine, important date, preference, word they use).",
     Remember, "memory", undoable=True, describe=lambda a, c: f"Remember: {a.content}")
def remember(ctx: ToolContext, a: Remember) -> dict:
    if not ctx.user["prefs"].get("memory_consent", True):
        raise ToolError("Personal memory is turned off in Settings.", code="no_consent")
    row = _create(ctx, "memories", {"kind": a.kind, "subject": a.subject, "content": a.content, "source": ctx.source})
    return {"summary": f"I'll remember: {row['content']}", "data": row}


class UpdateMemory(Args):
    memory_id: str
    content: str | None = None
    kind: MEMORY_KINDS | None = None
    subject: str | None = None


@reg("update_memory", "Correct a saved memory.", UpdateMemory, "memory", undoable=True)
def update_memory(ctx: ToolContext, a: UpdateMemory) -> dict:
    _require(ctx, "memories", a.memory_id, "memory")
    row = _update(ctx, "memories", a.memory_id, a.model_dump(exclude_none=True, exclude={"memory_id"}))
    return {"summary": f"Updated memory: {row['content']}", "data": row}


@reg("forget_memory", "Delete a saved memory.", IdArg, "memory", risk="medium", requires_confirmation=True,
     undoable=True, permissions=("data.delete",), describe=lambda a, c: f"Forget: {(c.db.get('memories', a.id) or {}).get('content', '?')}", precheck=exists("memories", "id", "memory"))
def forget_memory(ctx: ToolContext, a: IdArg) -> dict:
    m = _require(ctx, "memories", a.id, "memory")
    _delete(ctx, "memories", a.id)
    return {"summary": f"Forgot: {m['content']}", "data": {"id": a.id}}


@reg("search_memory", "Look up saved personal memories.", SearchArgs, "memory", read_only=True)
def search_memory(ctx: ToolContext, a: SearchArgs) -> dict:
    from ..memory import relevant_memories
    rows = relevant_memories(ctx.db, a.query, limit=10, include_core=False)
    return {"summary": f"{len(rows)} memory item(s)", "data": rows}


# =============================================================================
# Automations
# =============================================================================

class Trigger(Args):
    type: Literal["schedule", "task_overdue", "reminder_unacknowledged", "event_upcoming", "task_completed"]
    time: str | None = Field(default=None, description="HH:MM for schedule")
    weekdays: list[int] | None = Field(default=None, description="0=Mon..6=Sun for schedule; default every day")
    minutes: int | None = Field(default=None, ge=1, le=7 * 24 * 60, description="Delay for task_overdue/reminder_unacknowledged, lead time for event_upcoming")


class Condition(Args):
    priority: Literal["low", "normal", "high"] | None = Field(default=None, description="Only tasks with this priority")
    title_contains: str | None = None
    only_outside_quiet_hours: bool = True


class Action(Args):
    type: Literal["notify", "daily_briefing", "create_task"]
    title: str | None = Field(default=None, max_length=120)
    body: str | None = Field(default=None, max_length=300)


class Exceptions(Args):
    skip_weekdays: list[int] = Field(default_factory=list)
    skip_dates: list[str] = Field(default_factory=list)


class CreateRule(Args):
    name: str = Field(min_length=1, max_length=80, description="Short plain-language name in the user's language")
    description: str = Field(default="", max_length=200, description="One plain sentence a non-technical person understands")
    trigger: Trigger
    condition: Condition = Field(default_factory=Condition)
    action: Action
    exceptions: Exceptions = Field(default_factory=Exceptions)
    cooldown_minutes: int = Field(default=30, ge=5, le=7 * 24 * 60)
    max_fires_per_target: int = Field(default=3, ge=1, le=20, description="Stops after this many nudges per task/reminder (prevents loops)")


def _validate_trigger(t: Trigger) -> None:
    if t.type == "schedule":
        if not t.time:
            raise ToolError("A scheduled rule needs a time (HH:MM).", code="missing_time")
        try:
            from ..timeutil import parse_hhmm
            parse_hhmm(t.time)
        except DateError as exc:
            raise ToolError(str(exc), code="invalid_time") from exc
    elif not t.minutes and t.type != "task_completed":
        raise ToolError(f"The {t.type} trigger needs 'minutes'.", code="missing_minutes")


@reg("create_automation", "Create a proactive rule from a natural-language request, e.g. 'if a task is still not done "
     "30 minutes after it was due, remind me again' → trigger task_overdue minutes=30, action notify. "
     "'Every morning at 8 tell me my day' → schedule 08:00 + daily_briefing.", CreateRule, "automations",
     undoable=True, describe=lambda a, c: f"Automation “{a.name}”")
def create_automation(ctx: ToolContext, a: CreateRule) -> dict:
    _validate_trigger(a.trigger)
    row = _create(ctx, "automation_rules", {
        "name": a.name, "description": a.description or describe_rule(a.model_dump()),
        "trigger": a.trigger.model_dump(exclude_none=True), "condition": a.condition.model_dump(exclude_none=True),
        "action": a.action.model_dump(exclude_none=True), "exceptions": a.exceptions.model_dump(),
        "cooldown_minutes": a.cooldown_minutes, "max_fires_per_target": a.max_fires_per_target})
    return {"summary": f"Automation “{row['name']}” is on: {row['description']}", "data": row}


def describe_rule(r: dict) -> str:
    t, act = r["trigger"], r["action"]
    when = {
        "schedule": f"every day at {t.get('time')}" if not t.get("weekdays") else f"at {t.get('time')} on selected days",
        "task_overdue": f"when a task is still open {t.get('minutes')} min after it was due",
        "reminder_unacknowledged": f"when a reminder is not marked done within {t.get('minutes')} min",
        "event_upcoming": f"{t.get('minutes')} min before an appointment",
        "task_completed": "when a task is completed",
    }[t["type"]]
    what = {"notify": "send a nudge", "daily_briefing": "give a short briefing of the day", "create_task": "add a task"}[act["type"]]
    return f"{when[0].upper() + when[1:]}, {what}."


class UpdateRule(Args):
    rule_id: str
    active: bool | None = Field(default=None, description="false = pause, true = resume")
    name: str | None = None
    trigger: Trigger | None = None
    action: Action | None = None
    cooldown_minutes: int | None = Field(default=None, ge=5, le=7 * 24 * 60)
    max_fires_per_target: int | None = Field(default=None, ge=1, le=20)


@reg("update_automation", "Pause, resume or edit an automation rule.", UpdateRule, "automations", undoable=True)
def update_automation(ctx: ToolContext, a: UpdateRule) -> dict:
    old = _require(ctx, "automation_rules", a.rule_id, "automation")
    changes: dict[str, Any] = {k: v for k, v in {"active": a.active, "name": a.name, "cooldown_minutes": a.cooldown_minutes,
                                                 "max_fires_per_target": a.max_fires_per_target}.items() if v is not None}
    if a.trigger:
        _validate_trigger(a.trigger)
        changes["trigger"] = a.trigger.model_dump(exclude_none=True)
    if a.action:
        changes["action"] = a.action.model_dump(exclude_none=True)
    if "trigger" in changes or "action" in changes:
        changes["description"] = describe_rule({**old, **changes})
    row = _update(ctx, "automation_rules", a.rule_id, changes)
    state = "paused" if not row["active"] else "active"
    return {"summary": f"Automation “{row['name']}” is {state}", "data": row}


@reg("delete_automation", "Delete an automation rule.", IdArg, "automations", risk="medium", requires_confirmation=True,
     undoable=True, permissions=("data.delete",),
     describe=lambda a, c: f"Delete automation “{(c.db.get('automation_rules', a.id) or {}).get('name', '?')}”", precheck=exists("automation_rules", "id", "automation"))
def delete_automation(ctx: ToolContext, a: IdArg) -> dict:
    r = _require(ctx, "automation_rules", a.id, "automation")
    _delete(ctx, "automation_rules", a.id)
    return {"summary": f"Deleted automation “{r['name']}”", "data": {"id": a.id}}


# =============================================================================
# Notifications
# =============================================================================

class NotifArgs(Args):
    only_unread: bool = True
    limit: int = Field(default=10, ge=1, le=50)


@reg("list_notifications", "Recent notifications (to read them out as a spoken summary).", NotifArgs,
     "notifications", read_only=True)
def list_notifications(ctx: ToolContext, a: NotifArgs) -> dict:
    rows = ctx.db.query("SELECT * FROM notifications " + ("WHERE status='unread' " if a.only_unread else "")
                        + "ORDER BY importance='high' DESC, created_at DESC LIMIT ?", (a.limit,))
    return {"summary": f"{len(rows)} notification(s)", "data": rows}


class MarkNotif(Args):
    notification_ids: list[str] | None = Field(default=None, description="Default: all unread")


@reg("mark_notifications_read", "Mark notifications as read.", MarkNotif, "notifications")
def mark_notifications_read(ctx: ToolContext, a: MarkNotif) -> dict:
    ids = a.notification_ids or [n["id"] for n in ctx.db.query("SELECT id FROM notifications WHERE status='unread'")]
    for i in ids:
        ctx.db.execute("UPDATE notifications SET status='read', acted_at=? WHERE id=? AND status='unread'", (fmt(now_local(ctx.tz)), i))
    ctx.changed.add("notifications")
    return {"summary": f"Marked {len(ids)} as read", "data": ids}


# =============================================================================
# Preferences, interface and navigation
# =============================================================================

class Prefs(Args):
    name: str | None = Field(default=None, max_length=60, description="What Drishti calls the user")
    language: Literal["en", "hi", "mr", "gu"] | None = Field(default=None, description="Interface + reply language")
    city: str | None = Field(default=None, max_length=60)
    quiet_hours_enabled: bool | None = None
    quiet_start: str | None = Field(default=None, description="HH:MM")
    quiet_end: str | None = Field(default=None, description="HH:MM")
    proactive: bool | None = Field(default=None, description="Allow proactive nudges")
    speak_notifications: bool | None = None
    max_followups: int | None = Field(default=None, ge=0, le=10)
    memory_consent: bool | None = Field(default=None, description="Allow saving personal memories")


@reg("update_preferences", "Change the user's name, interface language, city, quiet hours, proactive nudges or memory consent.",
     Prefs, "settings", undoable=True, permissions=("settings",),
     describe=lambda a, c: "Change settings: " + ", ".join(f"{k}={v}" for k, v in a.model_dump(exclude_none=True).items()))
def update_preferences(ctx: ToolContext, a: Prefs) -> dict:
    vals = a.model_dump(exclude_none=True)
    if not vals:
        raise ToolError("Nothing to change was given.", code="no_changes")
    before = ctx.db.user()
    ctx.snapshots.append({"table": "users", "id": 1, "before": {k: before[k] for k in ("name", "language", "prefs")}})
    top = {k: vals.pop(k) for k in ("name", "language") if k in vals}
    prefs = dict(before["prefs"])
    if any(k in vals for k in ("quiet_hours_enabled", "quiet_start", "quiet_end")):
        q = dict(prefs.get("quiet_hours", {}))
        if "quiet_hours_enabled" in vals:
            q["enabled"] = vals.pop("quiet_hours_enabled")
        for src, dst in (("quiet_start", "start"), ("quiet_end", "end")):
            if src in vals:
                from ..timeutil import parse_hhmm
                try:
                    q[dst] = parse_hhmm(vals.pop(src)).strftime("%H:%M")
                except DateError as exc:
                    raise ToolError(str(exc), code="invalid_time") from exc
        prefs["quiet_hours"] = q
    prefs.update(vals)
    user = ctx.db.update_user(prefs=prefs, **top)
    ctx.user.update(user)
    ctx.changed.add("user")
    return {"summary": "Settings updated: " + ", ".join(f"{k}={v}" for k, v in a.model_dump(exclude_none=True).items()),
            "data": {"name": user["name"], "language": user["language"], "prefs": user["prefs"]}}


class Permissions(Args):
    device: bool | None = Field(default=None, description="Allow opening the dialer/SMS/WhatsApp/Clock/settings")
    network: bool | None = Field(default=None, description="Allow internet services such as weather")
    delete_by_voice: bool | None = Field(default=None, description="Allow deleting things by voice (always with confirmation)")


@reg("update_permissions", "Change what Drishti is allowed to do (an important setting; needs confirmation).",
     Permissions, "settings", risk="high", requires_confirmation=True, undoable=True, permissions=("settings",),
     describe=lambda a, c: "Change permissions: " + ", ".join(f"{k}={'on' if v else 'off'}" for k, v in a.model_dump(exclude_none=True).items()))
def update_permissions(ctx: ToolContext, a: Permissions) -> dict:
    vals = a.model_dump(exclude_none=True)
    if not vals:
        raise ToolError("Nothing to change was given.", code="no_changes")
    before = ctx.db.user()
    ctx.snapshots.append({"table": "users", "id": 1, "before": {k: before[k] for k in ("name", "language", "prefs")}})
    perms = {**before["prefs"].get("permissions", {}), **vals}
    user = ctx.db.update_user(prefs={"permissions": perms})
    ctx.user.update(user)
    ctx.changed.add("user")
    return {"summary": "Permissions updated", "data": perms}


class UIUpdate(Args):
    home: list[dict] | None = Field(default=None, description="Full ordered list of home components "
                                    "[{type,title?,size:'full'|'half',emphasis:'normal'|'high',props:{limit,filter,sort,actions,list_name}}]")
    theme: Literal["light", "dark"] | None = None
    high_contrast: bool | None = None
    text_scale: float | None = Field(default=None, ge=0.9, le=1.8)
    button_scale: float | None = Field(default=None, ge=1.0, le=1.8)
    accent: Literal["green", "blue", "orange", "purple", "red"] | None = None
    nav_mode: Literal["full", "simple"] | None = None
    nav_items: list[str] | None = Field(default=None, description=f"Screens in the menu, from {ui_schema.SCREENS}")
    preset: Literal["simple", "default"] | None = Field(default=None, description="Start from a preset before applying the other changes")
    reason: str = Field(default="", max_length=120, description="What the user asked for, for the version history")


@reg("update_interface", "Rebuild or restyle the interface: which home-screen components appear and in what order, "
     "sizes, filters, text/button size, theme, contrast and menu simplicity. Data is never touched. Every change is "
     "saved as a new version that can be undone. Component types: " + ", ".join(f"{k} ({v})" for k, v in ui_schema.COMPONENT_TYPES.items()),
     UIUpdate, "interface", describe=lambda a, c: "Change the interface" + (f": {a.reason}" if a.reason else ""))
def update_interface(ctx: ToolContext, a: UIUpdate) -> dict:
    from ..uiconfig import current_ui, save_ui
    cfg = current_ui(ctx.db)["config"]
    if a.preset == "simple":
        cfg = ui_schema.simple_config(cfg)
    elif a.preset == "default":
        cfg = ui_schema.default_config()
    ap, nav = dict(cfg["appearance"]), dict(cfg["navigation"])
    for k in ("theme", "high_contrast", "text_scale", "button_scale", "accent"):
        if getattr(a, k) is not None:
            ap[k] = getattr(a, k)
    if a.nav_mode:
        nav["mode"] = a.nav_mode
    if a.nav_items:
        nav["items"] = a.nav_items
    new = {"appearance": ap, "navigation": nav, "home": a.home if a.home is not None else cfg["home"]}
    try:
        valid = ui_schema.validate_config(new)
    except Exception as exc:  # noqa: BLE001 - pydantic ValidationError text is explanatory
        raise ToolError(f"That layout is not valid: {exc}", code="invalid_layout") from exc
    row = save_ui(ctx.db, valid, a.reason or f"changed ({ctx.source})")
    ctx.changed.add("ui")
    return {"summary": f"Interface updated (version {row['version']})", "data": {"version": row["version"]}}


class UIRestore(Args):
    action: Literal["undo", "reset", "restore"] = Field(description="undo = previous version, reset = default layout, restore = a given version")
    version: int | None = None


@reg("restore_interface", "Undo the last interface change, reset to the default layout, or restore an earlier version.",
     UIRestore, "interface")
def restore_interface(ctx: ToolContext, a: UIRestore) -> dict:
    from ..uiconfig import current_ui, save_ui, ui_versions
    cur = current_ui(ctx.db)
    if a.action == "reset":
        row = save_ui(ctx.db, ui_schema.default_config(), "reset to default")
    else:
        versions = ui_versions(ctx.db)
        if a.action == "undo":
            older = [v for v in versions if v["version"] < cur["version"]]
            if not older:
                raise ToolError("There is no earlier interface version to go back to.", code="nothing_to_undo")
            target = older[0]
        else:
            target = next((v for v in versions if v["version"] == a.version), None)
            if not target:
                raise ToolError(f"No interface version {a.version}.", code="not_found")
        row = save_ui(ctx.db, target["config"], f"restored version {target['version']}")
    ctx.changed.add("ui")
    return {"summary": f"Interface restored (now version {row['version']})", "data": {"version": row["version"]}}


class Navigate(Args):
    screen: Literal["home", "tasks", "reminders", "calendar", "contacts", "notes", "lists", "expenses", "notifications",
                    "memory", "automations", "activity", "settings", "services"]
    select_id: str | None = Field(default=None, description="Open/highlight this item on that screen")


@reg("navigate", "Open a screen in Drishti (the voice conversation continues).", Navigate, "navigation")
def navigate(ctx: ToolContext, a: Navigate) -> dict:
    ctx.client_actions.append({"type": "navigate", "screen": a.screen, "select_id": a.select_id})
    return {"summary": f"Opened {a.screen}", "data": a.model_dump()}


class OpenApp(Args):
    target: Literal["phone_settings", "wifi_settings", "bluetooth_settings", "display_settings", "sound_settings",
                    "maps", "youtube", "camera_info"]
    query: str = Field(default="", description="Search text for maps/youtube")


@reg("open_external", "Open a supported phone app or Android settings page (the user sees it open; Drishti cannot "
     "change system settings itself).", OpenApp, "device", permissions=("device",))
def open_external(ctx: ToolContext, a: OpenApp) -> dict:
    intents = {"phone_settings": "android.settings.SETTINGS", "wifi_settings": "android.settings.WIFI_SETTINGS",
               "bluetooth_settings": "android.settings.BLUETOOTH_SETTINGS", "display_settings": "android.settings.DISPLAY_SETTINGS",
               "sound_settings": "android.settings.SOUND_SETTINGS"}
    if a.target in intents:
        url, note = f"intent:#Intent;action={intents[a.target]};end", "Android (Chrome) only."
    elif a.target == "maps":
        url, note = f"https://www.google.com/maps/search/?api=1&query={quote(a.query or 'near me')}", ""
    elif a.target == "youtube":
        url, note = f"https://www.youtube.com/results?search_query={quote(a.query)}", ""
    else:
        raise ToolError("Opening the camera directly is not supported.", code="unsupported")
    ctx.client_actions.append({"type": "open_url", "url": url, "label": f"Open {a.target.replace('_', ' ')}", "note": note})
    return {"summary": f"Ready to open {a.target.replace('_', ' ')} — tap the button.", "data": {"url": url}}


# =============================================================================
# Undo
# =============================================================================

class UndoArgs(Args):
    operation_id: str | None = Field(default=None, description="Specific action to undo; default = the most recent undoable one")


@reg("undo_last_action", "Undo the most recent change Drishti made (or a specific one from the action history).",
     UndoArgs, "history", risk="medium")
def undo_last_action(ctx: ToolContext, a: UndoArgs) -> dict:
    from ..executor import undo_operation
    return undo_operation(ctx, a.operation_id)
