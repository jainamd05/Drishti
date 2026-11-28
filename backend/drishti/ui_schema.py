"""Validated, declarative interface configuration (the "adaptive UI" schema).

The assistant never produces frontend code. It produces a config that must validate
against these models; the browser renders it with a fixed component registry.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

COMPONENT_TYPES = {
    "greeting": "Personal greeting with the date and a short summary",
    "today_schedule": "Today's timeline: appointments, reminders and dated tasks",
    "reminders": "Upcoming reminders panel",
    "tasks": "Task list (filterable)",
    "contacts": "Contact tiles (pinned/important people) with a call button",
    "quick_actions": "Large buttons for frequent actions",
    "notifications": "Unread notifications",
    "stats": "Counts of open tasks, reminders today, contacts",
    "notes": "Recent notes",
    "shopping_list": "Items from a shopping list",
    "expenses": "This month's spending, with a bar chart by category",
    "calendar_week": "The next 7 days as a compact calendar",
    "memory": "A few things Drishti remembers",
    "weather": "Today's weather for the user's city (needs network)",
}
SCREENS = [
    "home", "tasks", "reminders", "calendar", "contacts", "notes", "lists", "expenses",
    "notifications", "memory", "automations", "activity", "settings", "services",
]
QUICK_ACTIONS = [
    "add_task", "add_reminder", "add_contact", "add_note", "add_expense", "call_pinned",
    "open_calendar", "open_lists", "talk",
]
LANGUAGES = ["en", "hi", "mr", "gu"]


class ComponentProps(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int | None = Field(default=None, ge=1, le=20)
    filter: Literal["all", "today", "overdue", "important", "pinned", "open", "this_week"] | None = None
    sort: Literal["due", "priority", "name", "recent"] | None = None
    actions: list[str] | None = None
    list_name: str | None = None

    @field_validator("actions")
    @classmethod
    def _known_actions(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        unknown = [a for a in v if a not in QUICK_ACTIONS]
        if unknown:
            raise ValueError(f"Unknown quick actions {unknown}. Allowed: {QUICK_ACTIONS}")
        return v


class Component(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str
    title: str | None = Field(default=None, max_length=60)
    size: Literal["full", "half"] = "full"
    emphasis: Literal["normal", "high"] = "normal"
    props: ComponentProps = Field(default_factory=ComponentProps)

    @field_validator("type")
    @classmethod
    def _known_type(cls, v: str) -> str:
        if v not in COMPONENT_TYPES:
            raise ValueError(f"Unknown component '{v}'. Allowed: {sorted(COMPONENT_TYPES)}")
        return v


class Appearance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: Literal["light", "dark"] = "light"
    high_contrast: bool = False
    text_scale: float = Field(default=1.0, ge=0.9, le=1.8)
    button_scale: float = Field(default=1.0, ge=1.0, le=1.8)
    accent: Literal["green", "blue", "orange", "purple", "red"] = "green"


class Navigation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["full", "simple"] = "full"
    items: list[str] = Field(default_factory=lambda: list(SCREENS))

    @field_validator("items")
    @classmethod
    def _known_screens(cls, v: list[str]) -> list[str]:
        unknown = [s for s in v if s not in SCREENS]
        if unknown:
            raise ValueError(f"Unknown screens {unknown}. Allowed: {SCREENS}")
        seen: list[str] = []
        for s in v:
            if s not in seen:
                seen.append(s)
        # Essential entries can never be removed by personalization.
        for essential in ("home", "settings"):
            if essential not in seen:
                seen.append(essential)
        return seen


class UIConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    appearance: Appearance = Field(default_factory=Appearance)
    navigation: Navigation = Field(default_factory=Navigation)
    home: list[Component]

    @model_validator(mode="after")
    def _non_empty(self) -> "UIConfig":
        if not self.home:
            raise ValueError("The home screen needs at least one component.")
        if len(self.home) > 14:
            raise ValueError("At most 14 home components.")
        return self


def default_config() -> dict[str, Any]:
    return UIConfig(home=[
        Component(type="greeting"),
        Component(type="stats"),
        Component(type="today_schedule", size="half"),
        Component(type="contacts", size="half", props=ComponentProps(filter="pinned", limit=4)),
        Component(type="reminders", size="half", props=ComponentProps(limit=4)),
        Component(type="tasks", size="half", props=ComponentProps(filter="open", limit=5)),
        Component(type="notifications", props=ComponentProps(limit=3)),
        Component(type="quick_actions", props=ComponentProps(actions=["add_task", "add_reminder", "add_contact", "add_note"])),
    ]).model_dump()


def simple_config(base: dict[str, Any] | None = None) -> dict[str, Any]:
    """Elderly-friendly preset: fewer components, bigger everything, short navigation."""
    appearance = {**(base or {}).get("appearance", {}), "text_scale": 1.3, "button_scale": 1.4}
    return UIConfig(
        appearance=Appearance(**appearance),
        navigation=Navigation(mode="simple", items=["home", "contacts", "reminders", "tasks", "settings"]),
        home=[
            Component(type="greeting"),
            Component(type="contacts", emphasis="high", props=ComponentProps(filter="pinned", limit=4)),
            Component(type="reminders", props=ComponentProps(filter="today", limit=4)),
            Component(type="tasks", props=ComponentProps(filter="today", limit=4)),
            Component(type="quick_actions", props=ComponentProps(actions=["talk", "call_pinned", "add_reminder"])),
        ],
    ).model_dump()


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    return UIConfig.model_validate(config).model_dump()
