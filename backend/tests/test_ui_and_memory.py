import pytest
from pydantic import ValidationError

from drishti import executor, ui_schema
from drishti.memory import relevant_memories
from drishti.uiconfig import current_ui, ui_versions


def test_default_and_simple_configs_validate():
    ui_schema.validate_config(ui_schema.default_config())
    ui_schema.validate_config(ui_schema.simple_config())


@pytest.mark.parametrize("bad", [
    {"home": []},
    {"home": [{"type": "iframe"}]},
    {"home": [{"type": "tasks", "props": {"onclick": "alert(1)"}}]},
    {"home": [{"type": "tasks"}], "appearance": {"text_scale": 5}},
    {"home": [{"type": "quick_actions", "props": {"actions": ["format_phone"]}}]},
])
def test_invalid_layouts_rejected(bad):
    with pytest.raises(ValidationError):
        ui_schema.UIConfig.model_validate(bad)


def test_essential_navigation_is_kept():
    cfg = ui_schema.validate_config({"home": [{"type": "tasks"}], "navigation": {"mode": "simple", "items": ["contacts"]}})
    assert cfg["navigation"]["items"] == ["contacts", "home", "settings"]


def test_interface_versions_undo_reset(db):
    v1 = current_ui(db)["version"]
    r = executor.execute(db, "update_interface", {"home": [
        {"type": "contacts", "props": {"filter": "pinned"}}, {"type": "reminders"}, {"type": "tasks", "props": {"filter": "today"}}],
        "button_scale": 1.5, "reason": "only important things"}, source="voice")
    assert r["status"] == "succeeded"
    cur = current_ui(db)
    assert [c["type"] for c in cur["config"]["home"]] == ["contacts", "reminders", "tasks"]
    assert cur["config"]["appearance"]["button_scale"] == 1.5
    executor.execute(db, "restore_interface", {"action": "undo"})
    assert current_ui(db)["config"]["home"] == ui_schema.default_config()["home"]
    executor.execute(db, "restore_interface", {"action": "restore", "version": cur["version"]})
    assert [c["type"] for c in current_ui(db)["config"]["home"]] == ["contacts", "reminders", "tasks"]
    executor.execute(db, "restore_interface", {"action": "reset"})
    assert current_ui(db)["config"] == ui_schema.default_config()
    assert len(ui_versions(db)) == 5 and v1 == 1


def test_invalid_layout_from_ai_is_rejected_without_change(db):
    before = current_ui(db)
    r = executor.execute(db, "update_interface", {"home": [{"type": "script"}]})
    assert r["status"] == "failed" and r["code"] == "invalid_layout"
    assert current_ui(db)["version"] == before["version"]


def test_interface_change_preserves_data(db):
    executor.execute(db, "create_task", {"title": "Keep me"})
    executor.execute(db, "update_interface", {"preset": "simple"})
    assert db.query("SELECT title FROM tasks") == [{"title": "Keep me"}]


def test_memory_retrieval_is_relevant(db):
    for content, kind in [("Rahul is the user's son", "relationship"), ("Takes BP medicine after breakfast", "routine"),
                          ("Favourite temple is Dagdusheth", "fact"), ("Wedding anniversary is 14 February", "important_date")]:
        executor.execute(db, "remember", {"content": content, "kind": kind})
    got = [m["content"] for m in relevant_memories(db, "remind me about my medicine", include_core=False)]
    assert got == ["Takes BP medicine after breakfast"]
    got = [m["content"] for m in relevant_memories(db, "बेटे को फोन करो", include_core=False)]
    assert got == ["Rahul is the user's son"]


def test_memory_correction_and_consent(db):
    m = executor.execute(db, "remember", {"content": "Likes tea", "kind": "preference"})["data"]
    executor.execute(db, "update_memory", {"memory_id": m["id"], "content": "Likes coffee"})
    assert db.get("memories", m["id"])["content"] == "Likes coffee"
    executor.execute(db, "forget_memory", {"id": m["id"]}, confirmed=True)
    assert db.get("memories", m["id"]) is None
    executor.execute(db, "update_preferences", {"memory_consent": False})
    assert executor.execute(db, "remember", {"content": "x"})["code"] == "no_consent"
