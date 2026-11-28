from drishti import executor
from drishti.tools import registry

FUTURE = "2099-01-01T08:00"


def ex(db, tool, args, **kw):
    return executor.execute(db, tool, args, **kw)


def test_every_tool_has_valid_schema():
    for tool in registry.all():
        schema = tool.json_schema()
        assert schema["type"] == "object"
        assert "$ref" not in str(schema) and "$defs" not in schema, tool.name
        assert tool.description


def test_validation_rejects_unknown_and_bad_fields(db):
    r = ex(db, "create_contact", {"name": "A", "shoe_size": 9})
    assert r["status"] == "invalid" and "shoe_size" in r["error"]
    r = ex(db, "create_contact", {"name": "A", "phone": "call me"})
    assert r["status"] == "invalid"
    assert ex(db, "no_such_tool", {})["status"] == "unknown_tool"


def test_contact_relationship_lookup_multilingual(db):
    ex(db, "create_contact", {"name": "Rahul", "phone": "9876543210", "relationship": "son"})
    ex(db, "create_contact", {"name": "Dr Mehta", "phone": "02012345678", "relationship": "doctor"})
    for q in ["son", "बेटा", "मुलगा", "દીકરો", "beta", "Rahul", "43210"]:
        found = ex(db, "find_contacts", {"query": q})["data"]
        assert [c["name"] for c in found] == ["Rahul"], q
    assert [c["name"] for c in ex(db, "find_contacts", {"query": "डॉक्टर"})["data"]] == ["Dr Mehta"]


def test_duplicate_contact_is_refused(db):
    ex(db, "create_contact", {"name": "Rahul", "phone": "+91 98765 43210"})
    r = ex(db, "create_contact", {"name": "Rahul S", "phone": "9876543210"})
    assert r["status"] == "failed" and r["code"] == "duplicate"
    assert len(db.query("SELECT * FROM contacts")) == 1


def test_consequential_actions_need_confirmation(db):
    c = ex(db, "create_contact", {"name": "Asha", "phone": "9999999999"})["data"]
    r = ex(db, "contact_person", {"contact_id": c["id"], "channel": "call"}, source="voice")
    assert r["status"] == "needs_confirmation"
    assert r["summary"] == "Call Asha"
    assert not r.get("client_actions")
    done = executor.confirm_pending(db, r["operation_id"])
    assert done["status"] == "succeeded"
    assert done["client_actions"][0]["url"] == "tel:9999999999"


def test_cancel_and_amend_pending(db):
    c = ex(db, "create_contact", {"name": "Asha", "phone": "9999999999"})["data"]
    r = ex(db, "contact_person", {"contact_id": c["id"], "channel": "sms", "message": "Hi"}, source="voice")
    amended = executor.amend_pending(db, r["operation_id"], {"message": "Reaching at 5"})
    assert "Reaching at 5" in amended["summary"]
    assert executor.cancel_pending(db, r["operation_id"])["status"] == "cancelled"
    again = executor.confirm_pending(db, r["operation_id"])
    assert again["status"] == "failed"


def test_idempotent_operation_ids(db):
    a = ex(db, "create_task", {"title": "Buy milk"}, operation_id="op-1")
    b = ex(db, "create_task", {"title": "Buy milk"}, operation_id="op-1")
    assert a["status"] == "succeeded" and b["status"] == "duplicate"
    assert len(db.query("SELECT * FROM tasks")) == 1


def test_never_reports_success_on_failure(db):
    r = ex(db, "update_contact", {"contact_id": "missing", "name": "X"})
    assert r["status"] == "failed" and r["code"] == "not_found"
    row = db.one("SELECT * FROM tool_executions WHERE operation_id=?", (r["operation_id"],))
    assert row["status"] == "failed"


def test_reminder_rules(db):
    assert ex(db, "create_reminder", {"title": "x", "due_at": "2099-01-01"})["code"] == "invalid_datetime"
    assert ex(db, "create_reminder", {"title": "x", "due_at": "2001-01-01T09:00"})["code"] == "past_time"
    r = ex(db, "create_reminder", {"title": "BP tablet", "due_at": FUTURE, "recurrence": {"freq": "daily", "times": ["08:00", "20:00"]}})
    assert r["status"] == "succeeded" and r["data"]["recurrence"]["times"] == ["08:00", "20:00"]


def test_task_dependencies_and_breakdown(db):
    plan = ex(db, "break_down_goal", {"goal": "Visit Pune", "steps": ["Book ticket", "Pack bag"]})["data"]
    second = plan["steps"][1]
    blocked = ex(db, "complete_task", {"task_id": second["id"]})
    assert blocked["status"] == "failed" and blocked["code"] == "blocked"
    ex(db, "complete_task", {"task_id": plan["steps"][0]["id"]})
    assert ex(db, "complete_task", {"task_id": second["id"]})["status"] == "succeeded"


def test_permissions_block_voice_deletes(db):
    db.update_user(prefs={"permissions": {"device": True, "network": True, "delete_by_voice": False}})
    t = ex(db, "create_task", {"title": "x"})["data"]
    r = ex(db, "delete_task", {"id": t["id"]}, source="voice")
    assert r["status"] == "forbidden"
    r = ex(db, "delete_task", {"id": t["id"]}, source="touch", confirmed=True)
    assert r["status"] == "succeeded"


def test_undo_restores_deleted_contact_and_memory(db):
    c = ex(db, "create_contact", {"name": "Rahul", "relationship": "son"})["data"]
    assert db.query("SELECT * FROM memories")[0]["content"] == "Rahul is the user's son"
    ex(db, "delete_contact", {"id": c["id"]}, confirmed=True)
    assert not db.query("SELECT * FROM contacts") and not db.query("SELECT * FROM memories")
    r = ex(db, "undo_last_action", {})
    assert r["status"] == "succeeded"
    assert db.get("contacts", c["id"])["name"] == "Rahul"
    assert len(db.query("SELECT * FROM memories")) == 1


def test_undo_preference_change(db):
    ex(db, "update_preferences", {"language": "mr", "name": "Aaji"})
    assert db.user()["language"] == "mr"
    ex(db, "undo_last_action", {})
    assert db.user()["language"] == "en"


def test_calculate_is_safe(db):
    assert ex(db, "calculate", {"expression": "(450*3)+120"})["data"] == 1470
    assert ex(db, "calculate", {"expression": "__import__('os')"})["status"] == "failed"
    assert ex(db, "calculate", {"expression": "1/0"})["status"] == "failed"


def test_lists_and_expenses(db):
    r = ex(db, "add_list_items", {"items": ["2 kg rice", "milk"]})
    assert [(i["quantity"], i["text"]) for i in r["data"]["items"]] == [("2 kg", "rice"), ("", "milk")]
    ex(db, "add_expense", {"amount": 250, "category": "Groceries", "spent_on": "2026-11-02"})
    ex(db, "add_expense", {"amount": 100, "category": "medicine", "spent_on": "2026-11-03"})
    s = ex(db, "expense_summary", {"month": "2026-11", "budget": 1000})["data"]
    assert s["total"] == 350 and s["remaining"] == 650


def test_schedule_detects_conflicts(db):
    ex(db, "create_event", {"title": "Doctor", "starts_at": "2099-01-01T10:00"})
    r = ex(db, "create_event", {"title": "Bank", "starts_at": "2099-01-01T10:30"})
    assert "overlaps" in r["summary"]
    plan = ex(db, "get_schedule", {"day": "2099-01-01"})["data"]
    assert plan["conflicts"]


def test_automation_validation(db):
    r = ex(db, "create_automation", {"name": "x", "trigger": {"type": "task_overdue"}, "action": {"type": "notify"}})
    assert r["status"] == "failed" and r["code"] == "missing_minutes"
    r = ex(db, "create_automation", {"name": "Nudge", "trigger": {"type": "task_overdue", "minutes": 30}, "action": {"type": "notify"}})
    assert r["status"] == "succeeded" and "30 min" in r["data"]["description"]
