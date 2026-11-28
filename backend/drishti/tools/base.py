"""Tool registry primitives.

A tool is a typed, self-describing capability. The agent discovers tools from the registry
(name, description, JSON schema) and the executor enforces validation, permissions,
confirmation, idempotency and recording. Adding a capability = registering one more Tool.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import BaseModel

from ..db import Database

Risk = Literal["low", "medium", "high"]


class ToolError(Exception):
    """Expected, user-explainable failure (not found, ambiguous, invalid date ...)."""

    def __init__(self, message: str, *, code: str = "failed", data: Any = None):
        super().__init__(message)
        self.code = code
        self.data = data


@dataclass
class ToolContext:
    db: Database
    user: dict[str, Any]
    source: str = "touch"  # "touch" | "voice" | "system"
    conversation_id: str | None = None
    # Filled by handlers: rows changed (for undo) and side effects for the client.
    snapshots: list[dict[str, Any]] = field(default_factory=list)
    changed: set[str] = field(default_factory=set)
    client_actions: list[dict[str, Any]] = field(default_factory=list)

    @property
    def tz(self) -> str:
        return self.user.get("timezone") or "Asia/Kolkata"

    def snapshot(self, table: str, row_id: str) -> None:
        """Record a row's state before changing it, so the change can be undone."""
        self.snapshots.append({"table": table, "id": row_id, "before": self.db.get(table, row_id)})
        self.changed.add(table)


@dataclass
class Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[ToolContext, Any], dict[str, Any]]
    category: str
    risk: Risk = "low"
    requires_confirmation: bool = False
    permissions: tuple[str, ...] = ()
    undoable: bool = False
    read_only: bool = False
    # Short human summary of what a call will do (shown in confirmations/history).
    describe: Callable[[Any, ToolContext], str] | None = None
    # For voice only: some tools need confirmation from voice but not from an explicit tap.
    confirm_from_touch: bool = False
    # Checks run before asking for confirmation, so the user is never asked to approve
    # something that cannot work (e.g. calling a contact that does not exist).
    precheck: Callable[[Any, ToolContext], None] | None = None

    def json_schema(self) -> dict[str, Any]:
        return clean_schema(self.input_model.model_json_schema())

    def summary(self, args: Any, ctx: ToolContext) -> str:
        if self.describe:
            try:
                return self.describe(args, ctx)
            except Exception:  # noqa: BLE001 - descriptions must never break execution
                pass
        return self.name.replace("_", " ")


def clean_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Inline $refs and drop pydantic titles so every provider accepts the schema."""
    defs = schema.pop("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                ref = node["$ref"].split("/")[-1]
                merged = {**defs[ref], **{k: v for k, v in node.items() if k != "$ref"}}
                return walk(merged)
            # "title" is schema metadata here, but inside properties it is a real
            # argument name (tasks, reminders, notes and appointments all use it).
            return {
                k: {name: walk(prop) for name, prop in v.items()} if k == "properties" else walk(v)
                for k, v in node.items() if k != "title"
            }
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    out = walk(schema)
    out.setdefault("type", "object")
    out.setdefault("properties", {})
    return out


class Registry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> Tool:
        if tool.name in self._tools:
            raise ValueError(f"Duplicate tool {tool.name}")
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def all(self) -> list[Tool]:
        return list(self._tools.values())

    def catalog(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name, "description": t.description, "category": t.category, "risk": t.risk,
                "requires_confirmation": t.requires_confirmation, "permissions": list(t.permissions),
                "undoable": t.undoable, "input_schema": t.json_schema(),
            }
            for t in self._tools.values()
        ]


registry = Registry()
