import asyncio
from datetime import UTC, date
from unittest.mock import patch

import pytest

from logit.cli import main
from logit.cli.timeline import Timeline, browse
from logit.domain import Activity, ActivityType, DateRange, SyncResult
from logit.services.standup import build


def report():
    window = DateRange.ending(date(2026, 2, 3), 2, UTC)
    item = Activity("git", "a", window.start, "PAY-8 [test] Fix", "app", kind=ActivityType.COMMIT)
    return build(window, {"git": SyncResult([item]), "jira": SyncResult(errors=["failed"])})


def test_timeline_filter_expand_and_collapse():
    timeline = Timeline(report())
    assert "No recorded" in timeline.view(24, 80).plain
    timeline.move("left")
    assert "PAY-8" in timeline.view(24, 80).plain
    timeline.move("enter")
    timeline.move("down")
    assert "[test] Fix" in timeline.view(24, 80).plain
    timeline.move("enter")
    assert timeline.cursor == 0 and len(timeline.rows()) == 1
    timeline.move("s")
    assert len(timeline.rows()) == 1
    timeline.move("s")
    assert not timeline.rows()
    assert "Incomplete data" in timeline.view(24, 80).plain


def test_rich_navigation():
    with patch("logit.cli.interactive.key", side_effect=["left", "\r", "s", "right", "q"]):
        browse(report(), rich=True)
    with patch("logit.cli.interactive.enabled", return_value=True), patch("logit.cli.timeline.browse") as show:
        assert main(["ui", "--sources", "local", "-d", "12"]) == 0
        assert len(show.call_args.args[0]["days"]) == 12


def test_textual():
    pytest.importorskip("textual")
    from logit.cli.dashboard import Dashboard

    async def exercise():
        model = Timeline(report())
        async with Dashboard(model).run_test() as pilot:
            await pilot.press("left", "enter", "down")
            assert model.cursor == 1
            await pilot.press("s", "s")
            assert not model.rows()

    asyncio.run(exercise())


def test_search_navigation_and_help():
    model = Timeline(report())
    for key in ("/", "f", "q", "backspace", "i", "x", "enter"):
        assert model.handle(key)
    assert model.index == 0 and model.search == "fix"
    assert len(model.rows()) == 2
    model.handle("a")
    assert len(model.rows()) == 1
    model.handle("t")
    assert "No matching" in model.view(12, 34).plain
    model.handle("p")
    assert model.index == 0
    model.handle("n")
    assert model.index == 0
    model.handle("?")
    assert "Active dates" in model.view(18, 60).plain
    model.handle("escape")
    model.handle("escape")
    assert not model.help and not model.search
    assert not model.handle("q")
