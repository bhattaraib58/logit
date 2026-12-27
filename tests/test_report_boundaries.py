"""Regression cases for local calendar boundaries, privacy and workday selection."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from logit.domain import Activity, ActivityType, DateRange, SyncResult
from logit.domain.dates import select
from logit.renderers.activity import statistics
from logit.services.standup import build


def test_fall_back_meeting_uses_elapsed_time_and_private_mirror():
    window = DateRange.ending(date(2026, 11, 1), 1, ZoneInfo("America/Los_Angeles"))
    start = datetime(2026, 11, 1, 6, tzinfo=UTC)
    end = datetime(2026, 11, 1, 10, tzinfo=UTC)
    events = {
        source: SyncResult(
            [
                Activity(
                    source,
                    "event",
                    start,
                    title,
                    end=end,
                    uid="shared",
                    kind=ActivityType.MEETING,
                    private=source == "outlook",
                )
            ]
        )
        for source, title in (("outlook", "Busy"), ("google", "Private title"))
    }
    rows = build(window, events)["days"]["2026-11-01"]
    assert len(rows) == 1 and rows[0]["title"] == "Busy"
    assert rows[0]["at"] == "2026-11-01T00:00:00-07:00"
    assert rows[0]["end"] == "2026-11-01T02:00:00-08:00"
    assert "3h scheduled" in statistics(rows)


def test_impossible_workweek_does_not_search_indefinitely():
    with pytest.raises(ValueError, match="workday"):
        select("standup", date(2026, 11, 1), UTC, workdays=[])
