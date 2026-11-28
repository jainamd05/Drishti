from datetime import datetime, timedelta

from drishti import executor
from drishti.scheduler import MAX_RULE_NOTIFICATIONS_PER_HOUR, tick

T0 = datetime(2099, 1, 1, 8, 0)


def reminder(db, title="Medicine", due="2099-01-01T08:00", **kw):
    return executor.execute(db, "create_reminder", {"title": title, "due_at": due, **kw})["data"]


def test_reminder_fires_once(db):
    r = reminder(db)
    assert tick(db, T0 - timedelta(minutes=1)) == []
    fired = tick(db, T0)
    assert [n["title"] for n in fired] == ["Medicine"]
    assert tick(db, T0 + timedelta(minutes=1)) == []  # no duplicates
    assert db.get("reminders", r["id"])["last_fired_at"] == "2099-01-01T08:00"


def test_recurring_reminder_advances_and_completion(db):
    r = reminder(db, recurrence={"freq": "daily", "times": ["08:00", "20:00"]})
    tick(db, T0)
    assert db.get("reminders", r["id"])["due_at"] == "2099-01-01T20:00"
    executor.execute(db, "complete_reminder", {"id": r["id"]})
    assert db.get("reminders", r["id"])["due_at"] == "2099-01-01T20:00"  # done for this time, next stays
    assert db.query("SELECT status FROM notifications") == [{"status": "done"}]
    assert len(tick(db, datetime(2099, 1, 1, 20, 0))) == 1


def test_snooze(db):
    r = reminder(db)
    tick(db, T0)
    executor.execute(db, "snooze_reminder", {"reminder_id": r["id"], "minutes": 10})
    snoozed = db.get("reminders", r["id"])["snoozed_until"]
    assert tick(db, datetime.fromisoformat(snoozed)) != []


def test_quiet_hours_hold_normal_but_not_high(db):
    db.update_user(prefs={"quiet_hours": {"enabled": True, "start": "22:00", "end": "07:00"}})
    reminder(db, "normal", "2099-01-01T23:00")
    reminder(db, "urgent", "2099-01-01T23:00", importance="high")
    assert [n["title"] for n in tick(db, datetime(2099, 1, 1, 23, 0))] == ["urgent"]
    assert [n["title"] for n in tick(db, datetime(2099, 1, 2, 7, 0))] == ["normal"]


def test_overdue_task_rule_with_cooldown_and_cap(db):
    executor.execute(db, "create_task", {"title": "Pay bill", "due_at": "2099-01-01T09:00"})
    executor.execute(db, "create_automation", {"name": "Nudge", "trigger": {"type": "task_overdue", "minutes": 30},
                                               "action": {"type": "notify"}, "cooldown_minutes": 30, "max_fires_per_target": 2})
    assert tick(db, datetime(2099, 1, 1, 9, 29)) == []
    assert len(tick(db, datetime(2099, 1, 1, 9, 30))) == 1
    assert tick(db, datetime(2099, 1, 1, 9, 45)) == []        # cooldown
    assert len(tick(db, datetime(2099, 1, 1, 10, 0))) == 1     # second nudge
    assert tick(db, datetime(2099, 1, 1, 11, 0)) == []         # capped: no endless loop


def test_completed_task_stops_followups(db):
    t = executor.execute(db, "create_task", {"title": "Walk", "due_at": "2099-01-01T09:00"})["data"]
    executor.execute(db, "create_automation", {"name": "Nudge", "trigger": {"type": "task_overdue", "minutes": 10}, "action": {"type": "notify"}})
    executor.execute(db, "complete_task", {"task_id": t["id"]})
    assert tick(db, datetime(2099, 1, 1, 10, 0)) == []


def test_unacknowledged_reminder_followup(db):
    reminder(db)
    executor.execute(db, "create_automation", {"name": "Again", "trigger": {"type": "reminder_unacknowledged", "minutes": 30},
                                               "action": {"type": "notify"}, "max_fires_per_target": 1})
    with_created = tick(db, T0)
    assert len(with_created) == 1
    db.execute("UPDATE notifications SET created_at=?", ("2099-01-01T08:00:00",))
    follow = tick(db, T0 + timedelta(minutes=30))
    assert len(follow) == 1 and "Medicine" in follow[0]["title"]
    assert tick(db, T0 + timedelta(minutes=90)) == []


def test_daily_briefing_once_per_day(db):
    executor.execute(db, "create_automation", {"name": "Morning", "trigger": {"type": "schedule", "time": "08:00"}, "action": {"type": "daily_briefing"}})
    assert [n["kind"] for n in tick(db, T0)] == ["briefing"]
    assert tick(db, T0 + timedelta(minutes=20)) == []
    assert len(tick(db, T0 + timedelta(days=1))) == 1


def test_global_rate_limit(db):
    for i in range(10):
        executor.execute(db, "create_task", {"title": f"t{i}", "due_at": "2099-01-01T09:00"})
    executor.execute(db, "create_automation", {"name": "Nudge", "trigger": {"type": "task_overdue", "minutes": 1}, "action": {"type": "notify"}})
    assert len(tick(db, datetime(2099, 1, 1, 10, 0))) == MAX_RULE_NOTIFICATIONS_PER_HOUR


def test_paused_rule_does_nothing_and_proactive_off(db):
    executor.execute(db, "create_task", {"title": "x", "due_at": "2099-01-01T09:00"})
    rule = executor.execute(db, "create_automation", {"name": "N", "trigger": {"type": "task_overdue", "minutes": 1}, "action": {"type": "notify"}})["data"]
    executor.execute(db, "update_automation", {"rule_id": rule["id"], "active": False})
    assert tick(db, datetime(2099, 1, 1, 10, 0)) == []
    executor.execute(db, "update_automation", {"rule_id": rule["id"], "active": True})
    executor.execute(db, "update_preferences", {"proactive": False})
    assert tick(db, datetime(2099, 1, 1, 10, 0)) == []
