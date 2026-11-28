"""Proactive engine: fires due reminders and evaluates automation rules.

`tick(db, now)` is deterministic for a given `now` (so it is unit-tested directly); the
FastAPI app runs it in a background loop. Safeguards against reminder storms:
  * every notification has a unique dedupe key (a rule/reminder can't fire twice for the same occurrence)
  * per-target fire caps (max_fires_per_target) and cooldowns
  * a global cap on automation notifications per hour
  * quiet hours hold non-urgent notifications until they end
"""
from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from .db import Database, new_id
from .events import hub
from .timeutil import fmt, in_quiet_hours, next_occurrence, now_local, parse_hhmm, parse_local_datetime

MAX_RULE_NOTIFICATIONS_PER_HOUR = 6

TEXT = {
    "reminder": {"en": "Reminder", "hi": "रिमाइंडर", "mr": "स्मरणपत्र", "gu": "રિમાઇન્ડર"},
    "still_pending": {"en": "Still pending", "hi": "अभी बाकी है", "mr": "अजून बाकी आहे", "gu": "હજુ બાકી છે"},
    "not_done": {"en": "Not marked done yet", "hi": "अभी तक पूरा नहीं हुआ", "mr": "अजून पूर्ण झाले नाही", "gu": "હજુ પૂર્ણ નથી થયું"},
    "upcoming": {"en": "Coming up", "hi": "जल्द ही", "mr": "लवकरच", "gu": "ટૂંક સમયમાં"},
    "briefing": {"en": "Your day", "hi": "आपका दिन", "mr": "तुमचा दिवस", "gu": "તમારો દિવસ"},
    "completed": {"en": "Completed", "hi": "पूरा हुआ", "mr": "पूर्ण झाले", "gu": "પૂર્ણ થયું"},
    "briefing_body": {
        "en": "{events} appointment(s), {reminders} reminder(s), {tasks} task(s) today.",
        "hi": "आज {events} अपॉइंटमेंट, {reminders} रिमाइंडर, {tasks} काम।",
        "mr": "आज {events} भेटी, {reminders} स्मरणपत्रे, {tasks} कामे.",
        "gu": "આજે {events} મુલાકાત, {reminders} રિમાઇન્ડર, {tasks} કામ.",
    },
}


def t(key: str, lang: str) -> str:
    return TEXT[key].get(lang) or TEXT[key]["en"]


def _notify(db: Database, *, kind: str, title: str, body: str, importance: str, ref_type: str | None,
            ref_id: str | None, dedupe_key: str, created: list, now: datetime) -> dict | None:
    try:
        row = db.insert("notifications", {"id": new_id(), "created_at": now.isoformat(timespec="seconds"), "kind": kind, "title": title, "body": body, "importance": importance,
                                          "ref_type": ref_type, "ref_id": ref_id, "dedupe_key": dedupe_key})
    except sqlite3.IntegrityError:
        return None  # already notified for this exact occurrence
    created.append(row)
    return row


def _due(value: str | None) -> datetime | None:
    if not value:
        return None
    if len(value) <= 10:  # date-only deadline: due at the end of that day
        return parse_local_datetime(value, require_time=False).replace(hour=23, minute=59)
    return parse_local_datetime(value)


def tick(db: Database, now: datetime | None = None) -> list[dict[str, Any]]:
    user = db.user()
    prefs, lang = user["prefs"], user["language"]
    now = now or now_local(user["timezone"])
    quiet = in_quiet_hours(now, prefs.get("quiet_hours"))
    created: list[dict[str, Any]] = []

    with db.tx():
        _fire_reminders(db, now, quiet, lang, created)
        if prefs.get("proactive", True):
            _run_rules(db, now, quiet, lang, created)
    return created


def _fire_reminders(db: Database, now: datetime, quiet: bool, lang: str, created: list) -> None:
    for r in db.query("SELECT * FROM reminders WHERE status='active'"):
        effective = r["snoozed_until"] or r["due_at"]
        eff = parse_local_datetime(effective)
        if eff > now or r["last_fired_at"] == effective:
            continue
        if quiet and r["importance"] != "high":
            continue  # held until quiet hours end
        _notify(db, kind="reminder", title=r["title"], body=r["notes"] or t("reminder", lang), importance=r["importance"],
                ref_type="reminder", ref_id=r["id"], dedupe_key=f"reminder:{r['id']}:{effective}", created=created, now=now)
        changes: dict[str, Any] = {"last_fired_at": effective, "snoozed_until": None}
        if r["recurrence"] and not r["snoozed_until"]:
            nxt = next_occurrence(r["recurrence"], parse_local_datetime(r["due_at"]), max(now, eff))
            if nxt:
                changes["due_at"] = fmt(nxt)
            else:
                changes["status"] = "done"
        db.update("reminders", r["id"], changes)


def _fires(db: Database, rule_id: str, target: str) -> list[dict]:
    return db.query("SELECT * FROM rule_fires WHERE rule_id=? AND target=? ORDER BY fired_at DESC", (rule_id, target))


def _can_fire(db: Database, rule: dict, target: str, now: datetime, max_fires: int | None = None) -> int | None:
    """Returns the fire index if the rule may fire for this target now, else None."""
    fires = _fires(db, rule["id"], target)
    if len(fires) >= (max_fires or rule["max_fires_per_target"]):
        return None
    if fires and datetime.fromisoformat(fires[0]["fired_at"]) > now - timedelta(minutes=rule["cooldown_minutes"]):
        return None
    return len(fires)


def _run_rules(db: Database, now: datetime, quiet: bool, lang: str, created: list) -> None:
    hour_ago = fmt(now - timedelta(hours=1))
    recent = db.one("SELECT COUNT(*) AS n FROM rule_fires WHERE fired_at > ?", (hour_ago,))["n"]  # type: ignore[index]
    budget = MAX_RULE_NOTIFICATIONS_PER_HOUR - recent
    for rule in db.query("SELECT * FROM automation_rules WHERE active=1 ORDER BY created_at"):
        if budget <= 0:
            return
        exc = rule["exceptions"] or {}
        if now.weekday() in exc.get("skip_weekdays", []) or now.date().isoformat() in exc.get("skip_dates", []):
            continue
        cond = rule["condition"] or {}
        if quiet and cond.get("only_outside_quiet_hours", True):
            continue
        for target, idx, title, body, ref in _candidates(db, rule, now, lang):
            if budget <= 0:
                return
            fired = _act(db, rule, target, idx, title, body, ref, now, lang, created)
            if fired:
                db.insert("rule_fires", {"rule_id": rule["id"], "target": target, "fired_at": fmt(now)})
                db.update("automation_rules", rule["id"], {"fire_count": rule["fire_count"] + 1, "last_fired_at": fmt(now)})
                rule["fire_count"] += 1
                budget -= 1


def _candidates(db: Database, rule: dict, now: datetime, lang: str):
    trig, cond = rule["trigger"], rule["condition"] or {}
    kind = trig["type"]
    minutes = int(trig.get("minutes") or 0)

    def task_ok(task: dict) -> bool:
        if cond.get("priority") and task["priority"] != cond["priority"]:
            return False
        if cond.get("title_contains") and cond["title_contains"].casefold() not in task["title"].casefold():
            return False
        return True

    if kind == "schedule":
        at = datetime.combine(now.date(), parse_hhmm(trig["time"]))
        days = trig.get("weekdays")
        if (days is None or now.weekday() in days) and at <= now < at + timedelta(hours=1):
            target = now.date().isoformat()
            idx = _can_fire(db, {**rule, "cooldown_minutes": 0}, target, now, max_fires=1)
            if idx is not None:
                yield target, idx, rule["name"], rule["action"].get("body") or "", None
    elif kind == "task_overdue":
        for task in db.query("SELECT * FROM tasks WHERE status='open' AND due_at IS NOT NULL"):
            due = _due(task["due_at"])
            if due and task_ok(task) and now >= due + timedelta(minutes=minutes):
                idx = _can_fire(db, rule, task["id"], now)
                if idx is not None:
                    yield task["id"], idx, f"{t('still_pending', lang)}: {task['title']}", rule["action"].get("body") or rule["description"], ("task", task["id"])
    elif kind == "reminder_unacknowledged":
        for n in db.query("SELECT * FROM notifications WHERE kind='reminder' AND status!='done'"):
            reminder = db.get("reminders", n["ref_id"]) if n["ref_id"] else None
            if not reminder or reminder["status"] == "done":
                continue
            if cond.get("title_contains") and cond["title_contains"].casefold() not in reminder["title"].casefold():
                continue
            if now >= datetime.fromisoformat(n["created_at"]) + timedelta(minutes=minutes):
                idx = _can_fire(db, rule, n["id"], now)
                if idx is not None:
                    yield n["id"], idx, f"{t('not_done', lang)}: {reminder['title']}", rule["action"].get("body") or "", ("reminder", reminder["id"])
    elif kind == "event_upcoming":
        for e in db.query("SELECT * FROM events WHERE starts_at > ?", (fmt(now),)):
            start = parse_local_datetime(e["starts_at"])
            if start - timedelta(minutes=minutes) <= now < start:
                idx = _can_fire(db, rule, e["id"], now, max_fires=1)
                if idx is not None:
                    yield e["id"], idx, f"{t('upcoming', lang)}: {e['title']} {e['starts_at'][11:16]}", e["location"], ("event", e["id"])
    elif kind == "task_completed":
        since = fmt(max(now - timedelta(minutes=30), datetime.fromisoformat(rule["created_at"])))
        for task in db.query("SELECT * FROM tasks WHERE completed_at IS NOT NULL AND completed_at >= ?", (since,)):
            if task_ok(task):
                target = f"{task['id']}@{task['completed_at']}"
                idx = _can_fire(db, rule, target, now, max_fires=1)
                if idx is not None:
                    yield target, idx, f"{t('completed', lang)}: {task['title']}", rule["action"].get("body") or "", ("task", task["id"])


def _act(db: Database, rule: dict, target: str, idx: int, title: str, body: str, ref: tuple | None,
         now: datetime, lang: str, created: list) -> bool:
    action = rule["action"]
    key = f"rule:{rule['id']}:{target}:{idx}"
    if action["type"] == "daily_briefing":
        from .tools.base import ToolContext
        from .tools.builtin import Plan, get_schedule
        sched = get_schedule(ToolContext(db=db, user=db.user(), source="system"), Plan())["data"]
        body = t("briefing_body", lang).format(events=len(sched["events"]), reminders=len(sched["reminders"]),
                                                tasks=len(sched["tasks_due"]) + len(sched["overdue_tasks"]))
        lines = [f"{e['starts_at'][11:16]} {e['title']}" for e in sched["events"]] + \
                [f"{r['occurs_at'][11:16]} {r['title']}" for r in sched["reminders"]]
        if lines:
            body += " " + "; ".join(lines[:6])
        return bool(_notify(db, kind="briefing", title=action.get("title") or t("briefing", lang), body=body,
                            importance="normal", ref_type=None, ref_id=None, dedupe_key=key, created=created, now=now))
    if action["type"] == "create_task":
        if db.one("SELECT id FROM tasks WHERE title=? AND status='open'", (action.get("title") or rule["name"],)):
            return False  # don't pile up identical open tasks
        db.insert("tasks", {"title": action.get("title") or rule["name"], "notes": f"Created by automation “{rule['name']}”"})
        _notify(db, kind="automation", title=action.get("title") or rule["name"], body=rule["description"],
                importance="normal", ref_type=None, ref_id=None, dedupe_key=key, created=created, now=now)
        return True
    return bool(_notify(db, kind="automation", title=action.get("title") or title, body=body or rule["description"],
                        importance="high" if idx > 0 else "normal", ref_type=ref[0] if ref else None,
                        ref_id=ref[1] if ref else None, dedupe_key=key, created=created, now=now))


def publish_created(created: list[dict[str, Any]]) -> None:
    if not created:
        return
    hub.publish({"type": "changed", "tables": ["notifications", "reminders", "tasks", "automation_rules"],
                 "source": "system", "client_actions": []})
    for n in created:
        hub.publish({"type": "notification", "notification": n})


async def run_forever(db: Database, interval: float) -> None:
    while True:
        try:
            created = await asyncio.to_thread(tick, db)
            publish_created(created)
        except Exception:  # noqa: BLE001 - keep the scheduler alive
            import traceback
            traceback.print_exc()
        await asyncio.sleep(interval)
