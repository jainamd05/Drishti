from datetime import datetime

import pytest

from drishti.timeutil import (
    DateError, in_quiet_hours, next_occurrence, normalize_recurrence, parse_local_datetime,
)


def test_parse_requires_time_for_reminders():
    with pytest.raises(DateError, match="time is needed"):
        parse_local_datetime("2026-11-28")
    assert parse_local_datetime("2026-11-28 09:30") == datetime(2026, 11, 28, 9, 30)
    assert parse_local_datetime("2026-11-28T09:30:45+05:30") == datetime(2026, 11, 28, 9, 30)


@pytest.mark.parametrize("bad", ["", "tomorrow", "2026-13-01T10:00", "28/11/2026 9am"])
def test_parse_rejects_garbage(bad):
    with pytest.raises(DateError):
        parse_local_datetime(bad)


def test_daily_twice_a_day():
    anchor = datetime(2026, 11, 28, 8, 0)
    rec = normalize_recurrence({"freq": "daily", "times": ["20:00", "08:00"]}, anchor)
    assert rec["times"] == ["08:00", "20:00"]
    assert next_occurrence(rec, anchor, anchor) == datetime(2026, 11, 28, 20, 0)
    assert next_occurrence(rec, anchor, datetime(2026, 11, 28, 20, 0)) == datetime(2026, 11, 29, 8, 0)


def test_every_other_day():
    anchor = datetime(2026, 11, 28, 9, 0)
    rec = normalize_recurrence({"freq": "daily", "interval": 2}, anchor)
    assert next_occurrence(rec, anchor, anchor) == datetime(2026, 11, 30, 9, 0)


def test_weekly_weekdays():
    anchor = datetime(2026, 11, 30, 18, 0)  # Monday
    rec = normalize_recurrence({"freq": "weekly", "weekdays": ["mon", "thu"]}, anchor)
    assert rec["weekdays"] == [0, 3]
    assert next_occurrence(rec, anchor, anchor) == datetime(2026, 12, 3, 18, 0)


def test_monthly_clamps_short_months():
    anchor = datetime(2026, 1, 31, 10, 0)
    rec = normalize_recurrence({"freq": "monthly"}, anchor)
    assert next_occurrence(rec, anchor, anchor) == datetime(2026, 2, 28, 10, 0)


def test_until_stops_series():
    anchor = datetime(2026, 11, 28, 9, 0)
    rec = normalize_recurrence({"freq": "daily", "until": "2026-11-29"}, anchor)
    assert next_occurrence(rec, anchor, datetime(2026, 11, 29, 9, 0)) is None


def test_bad_recurrence():
    with pytest.raises(DateError):
        normalize_recurrence({"freq": "fortnightly"}, datetime(2026, 1, 1, 9))
    with pytest.raises(DateError):
        normalize_recurrence({"freq": "daily", "times": ["25:00"]}, datetime(2026, 1, 1, 9))


def test_quiet_hours_overnight():
    q = {"enabled": True, "start": "22:00", "end": "07:00"}
    assert in_quiet_hours(datetime(2026, 1, 1, 23, 0), q)
    assert in_quiet_hours(datetime(2026, 1, 1, 6, 59), q)
    assert not in_quiet_hours(datetime(2026, 1, 1, 7, 0), q)
    assert not in_quiet_hours(datetime(2026, 1, 1, 23, 0), {**q, "enabled": False})
