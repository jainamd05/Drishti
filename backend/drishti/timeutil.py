"""Date/time parsing, recurrence expansion and quiet-hours logic.

The language model resolves relative phrases ("tomorrow evening", "कल सुबह") into ISO-8601
local datetimes using the current date/time we give it. This module validates what it
produced and never invents a missing time: callers get a clear error instead.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

WEEKDAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


class DateError(ValueError):
    """A date/time value is missing, malformed or not acceptable."""


def now_local(tz: str) -> datetime:
    """Current wall-clock time in the user's timezone, as a naive datetime."""
    return datetime.now(ZoneInfo(tz)).replace(tzinfo=None, microsecond=0)


def parse_local_datetime(value: str, *, require_time: bool = True) -> datetime:
    """Parse an ISO-ish local datetime ('2026-11-28T09:00', '2026-11-28 09:00').

    A bare date is rejected when a time is required, so the assistant must ask for it.
    """
    if value is None or not str(value).strip():
        raise DateError("A date and time are required.")
    raw = str(value).strip().replace(" ", "T", 1)
    if len(raw) == 10:
        try:
            d = date.fromisoformat(raw)
        except ValueError as exc:
            raise DateError(f"'{value}' is not a valid date.") from exc
        if require_time:
            raise DateError(f"A time is needed for {d.isoformat()}. Please ask the user what time.")
        return datetime.combine(d, time(9, 0))
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise DateError(f"'{value}' is not a valid date/time. Use YYYY-MM-DDTHH:MM.") from exc
    if dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return dt.replace(second=0, microsecond=0)


def parse_hhmm(value: str) -> time:
    try:
        hh, mm = str(value).strip().split(":")[:2]
        return time(int(hh), int(mm))
    except Exception as exc:  # noqa: BLE001
        raise DateError(f"'{value}' is not a valid time. Use HH:MM (24-hour).") from exc


def fmt(dt: datetime | None) -> str | None:
    return dt.replace(second=0, microsecond=0).isoformat(timespec="minutes") if dt else None


# ---- recurrence --------------------------------------------------------------

VALID_FREQ = {"hourly", "daily", "weekly", "monthly", "yearly"}


def normalize_recurrence(rec: dict[str, Any] | None, anchor: datetime) -> dict[str, Any] | None:
    """Validate a recurrence dict and fill defaults from the first occurrence."""
    if not rec:
        return None
    freq = str(rec.get("freq", "")).lower()
    if freq in {"", "none", "never"}:
        return None
    if freq not in VALID_FREQ:
        raise DateError(f"Unsupported repeat frequency '{freq}'. Use one of {sorted(VALID_FREQ)}.")
    interval = int(rec.get("interval") or 1)
    if interval < 1 or interval > 366:
        raise DateError("Repeat interval must be between 1 and 366.")
    out: dict[str, Any] = {"freq": freq, "interval": interval}
    if freq in {"daily", "weekly"}:
        times = rec.get("times") or [anchor.strftime("%H:%M")]
        out["times"] = sorted({parse_hhmm(t).strftime("%H:%M") for t in times})
    if freq == "weekly":
        days = rec.get("weekdays")
        if days:
            parsed = []
            for d in days:
                if isinstance(d, str) and d.lower()[:3] in [w[:3] for w in WEEKDAY_NAMES]:
                    parsed.append([w[:3] for w in WEEKDAY_NAMES].index(d.lower()[:3]))
                else:
                    n = int(d)
                    if not 0 <= n <= 6:
                        raise DateError("Weekdays are 0 (Monday) to 6 (Sunday).")
                    parsed.append(n)
            out["weekdays"] = sorted(set(parsed))
        else:
            out["weekdays"] = [anchor.weekday()]
    if rec.get("until"):
        try:
            out["until"] = date.fromisoformat(str(rec["until"])[:10]).isoformat()
        except ValueError as exc:
            raise DateError("'until' must be a date like 2026-12-31.") from exc
    return out


def _add_months(d: date, months: int, day: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    return date(y, m, min(day, calendar.monthrange(y, m)[1]))


def next_occurrence(rec: dict[str, Any] | None, anchor: datetime, after: datetime) -> datetime | None:
    """First occurrence strictly after `after`. `anchor` is the series' first occurrence."""
    if not rec:
        return None
    freq, interval = rec["freq"], int(rec.get("interval", 1))
    until = date.fromisoformat(rec["until"]) if rec.get("until") else None
    result: datetime | None = None

    if freq == "hourly":
        step = timedelta(hours=interval)
        if after < anchor:
            result = anchor
        else:
            k = int((after - anchor) / step) + 1
            result = anchor + k * step
    elif freq in {"daily", "weekly"}:
        times = [parse_hhmm(t) for t in rec.get("times", [anchor.strftime("%H:%M")])]
        weekdays = rec.get("weekdays")
        start_day = max(after.date(), anchor.date())
        anchor_week = anchor.date() - timedelta(days=anchor.weekday())
        for offset in range(0, 366 * interval + 8):
            d = start_day + timedelta(days=offset)
            if freq == "daily":
                if (d - anchor.date()).days % interval:
                    continue
            else:
                if d.weekday() not in weekdays:
                    continue
                week_start = d - timedelta(days=d.weekday())
                if ((week_start - anchor_week).days // 7) % interval:
                    continue
            for t in times:
                cand = datetime.combine(d, t)
                if cand > after and cand >= anchor:
                    result = cand
                    break
            if result:
                break
    elif freq == "monthly":
        for k in range(0, 12 * 50):
            if k % interval:
                continue
            cand = datetime.combine(_add_months(anchor.date(), k, anchor.day), anchor.time())
            if cand > after:
                result = cand
                break
    elif freq == "yearly":
        for k in range(0, 200, interval):
            cand = datetime.combine(_add_months(anchor.date(), 12 * k, anchor.day), anchor.time())
            if cand > after:
                result = cand
                break

    if result and until and result.date() > until:
        return None
    return result


def describe_recurrence(rec: dict[str, Any] | None) -> str:
    if not rec:
        return "once"
    freq, n = rec["freq"], rec.get("interval", 1)
    unit = {"hourly": "hour", "daily": "day", "weekly": "week", "monthly": "month", "yearly": "year"}[freq]
    base = f"every {unit}" if n == 1 else f"every {n} {unit}s"
    if freq == "weekly":
        base += " on " + ", ".join(WEEKDAY_NAMES[d].title() for d in rec.get("weekdays", []))
    if rec.get("times"):
        base += " at " + ", ".join(rec["times"])
    if rec.get("until"):
        base += f" until {rec['until']}"
    return base


# ---- quiet hours -------------------------------------------------------------

def in_quiet_hours(now: datetime, quiet: dict[str, Any] | None) -> bool:
    if not quiet or not quiet.get("enabled"):
        return False
    start, end, t = parse_hhmm(quiet.get("start", "22:00")), parse_hhmm(quiet.get("end", "07:00")), now.time()
    if start == end:
        return False
    if start < end:
        return start <= t < end
    return t >= start or t < end
