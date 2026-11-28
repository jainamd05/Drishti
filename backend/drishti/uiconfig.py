"""Versioned storage for the interface configuration (every change = new version)."""
from __future__ import annotations

from typing import Any

from . import ui_schema
from .db import Database


def current_ui(db: Database) -> dict[str, Any]:
    row = db.one("SELECT * FROM ui_configs WHERE is_current = 1")
    if row is None:
        row = save_ui(db, ui_schema.default_config(), "initial layout")
    return row


def save_ui(db: Database, config: dict[str, Any], reason: str) -> dict[str, Any]:
    config = ui_schema.validate_config(config)
    with db.tx():
        last = db.one("SELECT MAX(version) AS v FROM ui_configs")
        version = int((last or {}).get("v") or 0) + 1
        db.execute("UPDATE ui_configs SET is_current = 0 WHERE is_current = 1")
        return db.insert("ui_configs", {"version": version, "config": config, "reason": reason[:120], "is_current": True})


def ui_versions(db: Database, limit: int = 30) -> list[dict[str, Any]]:
    return db.query("SELECT * FROM ui_configs ORDER BY version DESC LIMIT ?", (limit,))
