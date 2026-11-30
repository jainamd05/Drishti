"""SQLite persistence with ordered, versioned schema migrations.

SQL is kept to the portable subset (TEXT/INTEGER/REAL, ISO-8601 timestamps, JSON stored as
TEXT) so the same schema can move to PostgreSQL later. One connection is shared behind a
re-entrant lock; this is a single-user prototype, so that is simpler and safe.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

MIGRATIONS: list[tuple[int, str]] = [
    (1, """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL DEFAULT '',
        language TEXT NOT NULL DEFAULT 'en',
        timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
        prefs TEXT NOT NULL DEFAULT '{}',
        onboarded INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE contacts (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        name_local TEXT NOT NULL DEFAULT '',
        phone TEXT NOT NULL DEFAULT '',
        relationship TEXT NOT NULL DEFAULT '',
        nicknames TEXT NOT NULL DEFAULT '[]',
        notes TEXT NOT NULL DEFAULT '',
        pinned INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_contacts_name ON contacts(name);
    CREATE INDEX idx_contacts_phone ON contacts(phone);
    CREATE TABLE tasks (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        notes TEXT NOT NULL DEFAULT '',
        due_at TEXT,
        priority TEXT NOT NULL DEFAULT 'normal',
        status TEXT NOT NULL DEFAULT 'open',
        parent_id TEXT,
        depends_on TEXT NOT NULL DEFAULT '[]',
        recurrence TEXT,
        completed_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_tasks_status_due ON tasks(status, due_at);
    CREATE TABLE reminders (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        notes TEXT NOT NULL DEFAULT '',
        due_at TEXT NOT NULL,
        recurrence TEXT,
        importance TEXT NOT NULL DEFAULT 'normal',
        status TEXT NOT NULL DEFAULT 'active',
        snoozed_until TEXT,
        last_fired_at TEXT,
        last_completed_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_reminders_status_due ON reminders(status, due_at);
    CREATE TABLE events (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        starts_at TEXT NOT NULL,
        ends_at TEXT,
        location TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '',
        contact_id TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_events_start ON events(starts_at);
    CREATE TABLE notes (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL DEFAULT '',
        body TEXT NOT NULL DEFAULT '',
        tags TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE lists (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE list_items (
        id TEXT PRIMARY KEY,
        list_id TEXT NOT NULL REFERENCES lists(id) ON DELETE CASCADE,
        text TEXT NOT NULL,
        quantity TEXT NOT NULL DEFAULT '',
        done INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_list_items_list ON list_items(list_id);
    CREATE TABLE expenses (
        id TEXT PRIMARY KEY,
        amount REAL NOT NULL,
        category TEXT NOT NULL DEFAULT 'other',
        note TEXT NOT NULL DEFAULT '',
        spent_on TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_expenses_date ON expenses(spent_on);
    CREATE TABLE memories (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'fact',
        subject TEXT NOT NULL DEFAULT '',
        content TEXT NOT NULL,
        source TEXT NOT NULL DEFAULT 'user',
        ref_id TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_memories_kind ON memories(kind);
    CREATE TABLE automation_rules (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        trigger TEXT NOT NULL,
        condition TEXT NOT NULL DEFAULT '{}',
        action TEXT NOT NULL,
        exceptions TEXT NOT NULL DEFAULT '{}',
        active INTEGER NOT NULL DEFAULT 1,
        cooldown_minutes INTEGER NOT NULL DEFAULT 30,
        max_fires_per_target INTEGER NOT NULL DEFAULT 3,
        fire_count INTEGER NOT NULL DEFAULT 0,
        last_fired_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE rule_fires (
        id TEXT PRIMARY KEY,
        rule_id TEXT NOT NULL,
        target TEXT NOT NULL,
        fired_at TEXT NOT NULL
    );
    CREATE INDEX idx_rule_fires ON rule_fires(rule_id, target);
    CREATE TABLE notifications (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        title TEXT NOT NULL,
        body TEXT NOT NULL DEFAULT '',
        importance TEXT NOT NULL DEFAULT 'normal',
        ref_type TEXT,
        ref_id TEXT,
        dedupe_key TEXT NOT NULL UNIQUE,
        status TEXT NOT NULL DEFAULT 'unread',
        created_at TEXT NOT NULL,
        acted_at TEXT
    );
    CREATE INDEX idx_notifications_status ON notifications(status, created_at);
    CREATE TABLE ui_configs (
        id TEXT PRIMARY KEY,
        version INTEGER NOT NULL UNIQUE,
        config TEXT NOT NULL,
        reason TEXT NOT NULL DEFAULT '',
        is_current INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    );
    CREATE TABLE conversations (
        id TEXT PRIMARY KEY,
        language TEXT NOT NULL DEFAULT 'en',
        started_at TEXT NOT NULL,
        last_active_at TEXT NOT NULL,
        ended_at TEXT
    );
    CREATE TABLE conversation_turns (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        role TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX idx_turns_conv ON conversation_turns(conversation_id, created_at);
    CREATE TABLE tool_executions (
        id TEXT PRIMARY KEY,
        operation_id TEXT NOT NULL UNIQUE,
        tool TEXT NOT NULL,
        args TEXT NOT NULL,
        source TEXT NOT NULL DEFAULT 'touch',
        status TEXT NOT NULL,
        risk TEXT NOT NULL DEFAULT 'low',
        summary TEXT NOT NULL DEFAULT '',
        result TEXT,
        error TEXT,
        undo TEXT,
        conversation_id TEXT,
        created_at TEXT NOT NULL,
        completed_at TEXT
    );
    CREATE INDEX idx_exec_status ON tool_executions(status, created_at);
    CREATE TABLE connected_services (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        status TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL
    );
    """),
]

# Tables whose rows can be snapshotted/restored generically (used by undo).
ENTITY_TABLES = {
    "contacts", "tasks", "reminders", "events", "notes", "lists", "list_items",
    "expenses", "memories", "automation_rules",
}
JSON_COLUMNS = {
    "nicknames", "depends_on", "recurrence", "tags", "trigger", "condition", "action",
    "exceptions", "prefs", "config", "args", "result", "undo",
}
BOOL_COLUMNS = {"pinned", "done", "active", "onboarded", "is_current"}


def local_now() -> datetime:
    """Wall-clock time in the configured timezone (naive), used for every stored timestamp,
    so history, reminders and the scheduler agree even when the server runs on UTC."""
    from zoneinfo import ZoneInfo

    from .config import settings
    return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None, microsecond=0)


def now_iso() -> str:
    return local_now().isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out: dict[str, Any] = {}
    for key in row.keys():
        value = row[key]
        if key in JSON_COLUMNS and isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                pass
        elif key in BOOL_COLUMNS and value is not None:
            value = bool(value)
        out[key] = value
    return out


def _encode(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return int(value)
    return value


class Database:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.lock = threading.RLock()
        self._depth = 0
        self.migrate()

    # ---- schema -------------------------------------------------------------
    def migrate(self) -> None:
        with self.lock:
            self.conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            applied = {r[0] for r in self.conn.execute("SELECT version FROM schema_migrations")}
            for version, sql in MIGRATIONS:
                if version in applied:
                    continue
                self.conn.execute("BEGIN")
                try:
                    for statement in [s for s in sql.split(";") if s.strip()]:
                        self.conn.execute(statement)
                    self.conn.execute(
                        "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)", (version, now_iso())
                    )
                    self.conn.execute("COMMIT")
                except Exception:
                    self.conn.execute("ROLLBACK")
                    raise

    def schema_version(self) -> int:
        row = self.conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        return int(row[0] or 0)

    # ---- transactions -------------------------------------------------------
    @contextmanager
    def tx(self) -> Iterator["Database"]:
        """Atomic block. Nested calls join the outer transaction."""
        with self.lock:
            outer = self._depth == 0
            if outer:
                self.conn.execute("BEGIN")
            self._depth += 1
            try:
                yield self
            except Exception:
                self._depth -= 1
                if outer:
                    self.conn.execute("ROLLBACK")
                raise
            else:
                self._depth -= 1
                if outer:
                    self.conn.execute("COMMIT")

    # ---- helpers ------------------------------------------------------------
    def query(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        with self.lock:
            return [_decode(r) for r in self.conn.execute(sql, params).fetchall()]  # type: ignore[misc]

    def one(self, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
        with self.lock:
            return _decode(self.conn.execute(sql, params).fetchone())

    def execute(self, sql: str, params: tuple | list = ()) -> int:
        with self.lock:
            return self.conn.execute(sql, params).rowcount

    def get(self, table: str, row_id: str) -> dict[str, Any] | None:
        return self.one(f"SELECT * FROM {table} WHERE id = ?", (row_id,))

    def insert(self, table: str, values: dict[str, Any]) -> dict[str, Any]:
        values = dict(values)
        values.setdefault("id", new_id())
        stamp = now_iso()
        cols = self.columns(table)
        if "created_at" in cols:
            values.setdefault("created_at", stamp)
        if "updated_at" in cols:
            values.setdefault("updated_at", stamp)
        keys = [k for k in values if k in cols]
        with self.lock:
            self.conn.execute(
                f"INSERT INTO {table} ({', '.join(keys)}) VALUES ({', '.join('?' for _ in keys)})",
                [_encode(values[k]) for k in keys],
            )
        return self.get(table, values["id"])  # type: ignore[return-value]

    def update(self, table: str, row_id: str, values: dict[str, Any]) -> dict[str, Any] | None:
        cols = self.columns(table)
        values = {k: v for k, v in values.items() if k in cols and k != "id"}
        if "updated_at" in cols:
            values["updated_at"] = now_iso()
        if values:
            with self.lock:
                self.conn.execute(
                    f"UPDATE {table} SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?",
                    [*[_encode(v) for v in values.values()], row_id],
                )
        return self.get(table, row_id)

    def delete(self, table: str, row_id: str) -> int:
        return self.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))

    def upsert_raw(self, table: str, row: dict[str, Any]) -> None:
        """Restore a previously snapshotted row exactly (used by undo)."""
        cols = self.columns(table)
        keys = [k for k in row if k in cols]
        with self.lock:
            self.conn.execute(
                f"INSERT OR REPLACE INTO {table} ({', '.join(keys)}) VALUES ({', '.join('?' for _ in keys)})",
                [_encode(row[k]) for k in keys],
            )

    _columns_cache: dict[str, set[str]] = {}

    def columns(self, table: str) -> set[str]:
        if table not in self._columns_cache:
            with self.lock:
                self._columns_cache[table] = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
        return self._columns_cache[table]

    # ---- user ---------------------------------------------------------------
    def user(self) -> dict[str, Any]:
        row = self.one("SELECT * FROM users WHERE id = 1")
        if row is None:
            stamp = now_iso()
            with self.lock:
                # OR IGNORE: another thread (e.g. a new device's first scheduler tick) may have
                # created the row between the check above and this insert.
                self.conn.execute(
                    "INSERT OR IGNORE INTO users (id, name, language, timezone, prefs, created_at, updated_at) VALUES (1, '', 'en', ?, ?, ?, ?)",
                    (_configured_tz(), json.dumps(default_prefs()), stamp, stamp),
                )
            row = self.one("SELECT * FROM users WHERE id = 1")
        prefs = {**default_prefs(), **(row.get("prefs") or {})}  # type: ignore[union-attr]
        row["prefs"] = prefs  # type: ignore[index]
        return row  # type: ignore[return-value]

    def update_user(self, **values: Any) -> dict[str, Any]:
        self.user()
        prefs_patch = values.pop("prefs", None)
        if prefs_patch is not None:
            merged = {**self.user()["prefs"], **prefs_patch}
            values["prefs"] = merged
        self.update("users", 1, values)  # type: ignore[arg-type]
        return self.user()

    def close(self) -> None:
        self.conn.close()


def _configured_tz() -> str:
    from .config import settings
    return settings.timezone


def default_prefs() -> dict[str, Any]:
    return {
        "quiet_hours": {"enabled": False, "start": "22:00", "end": "07:00"},
        "proactive": True,
        "speak_notifications": True,
        "max_followups": 3,
        "city": "",
        "permissions": {"device": True, "network": True, "delete_by_voice": True},
        "memory_consent": True,
    }
