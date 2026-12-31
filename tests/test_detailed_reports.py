import json
import re
from datetime import UTC, date, timedelta

import pytest
from rich.console import Console

from logit.cli import main
from logit.domain import Activity, DateRange, SyncResult
from logit.domain import ActivityType as Kind
from logit.renderers import render, terminal
from logit.services.standup import build


def test_detailed_exports_keep_individual_commits_and_transitions():
    window = DateRange.ending(date(2026, 12, 24), 2, UTC)
    now = window.start
    events = [
        Activity("jira", "1", now, "Open → Review", "Refund", ticket="PAY-5", kind=Kind.TICKET_TRANSITION),
        Activity(
            "jira",
            "2",
            now + timedelta(minutes=1),
            "Review → Done",
            "Refund",
            ticket="PAY-5",
            kind=Kind.TICKET_TRANSITION,
        ),
        Activity("git", "abc", now, "Guard retries", "repo", branch="PAY-5", kind=Kind.COMMIT),
        Activity("git", "def", now, "Second commit", "repo", branch="PAY-5", kind=Kind.COMMIT),
        Activity("local", "3", now, "Waiting on deployment", kind=Kind.BLOCKER),
        Activity("local", "4", now + timedelta(days=1), "Check metrics", kind=Kind.PLAN),
        Activity("google", "5", now, "Planning (tentative)", end=now + timedelta(hours=1), kind=Kind.MEETING),
    ]
    report = build(window, {"fixture": SyncResult(events), "outlook": SyncResult(errors=["unavailable"])})
    console = Console(width=100, record=True)
    terminal.show(report, compact=True, console=console)
    rich = console.export_text()
    terminal.show(report, console=console, show_time=False)
    hidden = [console.export_text()]
    hidden.extend(render(report, fmt, show_time=False) for fmt in ("text", "markdown", "slack"))
    assert "• 00:00–01:00  Planning" in rich
    assert "• Planning\n\n" in hidden[0]
    assert "    - Planning\n\n" in hidden[1]
    assert "Planning (tentative)" in render(report, "json")
    for output in hidden:
        assert "(tentative)" not in output
        assert not re.search(r"\d{2}:\d{2}", output)
        for detail in ("Open → Review", "Guard retries", "Planning"):
            assert detail in output
    for detail in ("Open → Review", "Review → Done", "Guard retries", "Second commit"):
        assert rich.count(detail) == 1
    for fmt in ("text", "markdown", "slack"):
        output = render(report, fmt)
        assert "Incomplete data for outlook" in output
        for detail in ("Open → Review", "Review → Done", "Guard retries", "Second commit", "Planning"):
            assert output.count(detail) == 1
        assert output.count("Check metrics") == 1
        assert output.count("Waiting on deployment") == 1


def test_standup_cli_formats(capsys):
    assert main(["plan", "Inspect logs", "--ticket", "PAY-7"]) == 0
    capsys.readouterr()
    for fmt in ["rich", "json", "text", "markdown", "slack"]:
        assert main(["standup", "--format", fmt, "--sources", "local"]) == 0
        text = capsys.readouterr().out
        assert "Inspect logs" in text
        assert main(["standup", "--format", fmt, "--sources", "local", "--no-time"]) == 0
        hidden = capsys.readouterr().out
        assert "Inspect logs" in hidden
        if fmt == "json":
            assert json.loads(hidden) == json.loads(text)
            data = json.loads(text)
            assert len(data["days"]) == 2
            assert "standup" not in data
            assert data["open"][0]["work_item"] == "PAY-7"
        else:
            assert text.count("Inspect logs") == 1
            assert re.search(r"\d{2}:\d{2}", text)
            assert not re.search(r"\d{2}:\d{2}", hidden)


@pytest.mark.parametrize(
    "args", [["ui"], ["standup", "--summary"], ["standup", "--details"], ["standup", "--no-input"]]
)
def test_removed_modes(args):
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2


def test_ticket_details_and_statistics():
    window = DateRange.ending(date(2026, 12, 24), 2, UTC)
    events = [
        Activity(
            "jira",
            str(i),
            window.start + timedelta(minutes=i),
            title,
            "Refund",
            ticket=key,
            link="https://example.org/" + key,
            kind=Kind.TICKET_TRANSITION,
        )
        for i, (key, title) in enumerate(
            [
                ("PAY-1", "Open → In Progress"),
                ("PAY-1", "In Progress → Done"),
                ("PAY-2", "Done → Reopened"),
                ("PAY-3", "Review → Blocked"),
                ("PAY-4", "Open → In Progress"),
            ]
        )
    ]
    events.extend(
        [
            Activity("local", "1", window.start + timedelta(days=1), "Testing", ticket="PAY-4", kind=Kind.PLAN),
            Activity(
                "google", "1", window.start, "[red]Review", end=window.start + timedelta(minutes=75), kind=Kind.MEETING
            ),
        ]
    )
    report = build(window, {"jira": SyncResult(events)})
    for width in (36, 90):
        console = Console(width=width, record=True)
        terminal.show(report, console=console)
        output = console.export_text()
        assert "✓ PAY-1" in output and "4 tickets" in output and "1h 15m" in output
        assert "MEETINGS" in output and "[red]Review" in output
        assert max(map(len, output.splitlines())) <= width


@pytest.mark.parametrize("command", ["week", "month", "standup"])
def test_date_shortcuts_share_the_detailed_report(command, capsys):
    assert main(["add", "First change", "--ticket", "PAY-1"]) == 0
    assert main(["add", "Second change", "--ticket", "PAY-1"]) == 0
    capsys.readouterr()
    for fmt in ("rich", "text", "json"):
        assert main([command, "-s", "local", "-f", fmt]) == 0
        text = capsys.readouterr().out
        assert "First change" in text and "Second change" in text
        if fmt == "json":
            assert "standup" not in json.loads(text)


def test_interactive_standup_prints_details_and_exits(monkeypatch, capsys):
    import sys

    from logit.cli import interactive

    for title in ("Inspect logs", "Verify retries"):
        assert main(["add", title]) == 0
    capsys.readouterr()
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setattr(interactive, "key", lambda: pytest.fail("Standup requested a keypress"))
    assert main(["standup", "--sources", "local"]) == 0
    output = capsys.readouterr().out
    assert "Inspect logs" in output and "Verify retries" in output
    assert "Copy" not in output and "Details" not in output


def test_saved_time_preference_and_one_report_override(capsys):
    from dataclasses import replace

    from logit import config

    config.save(replace(config.load(), show_time=False))
    assert main(["add", "Inspect logs"]) == 0
    capsys.readouterr()
    for flags, visible in [([], False), (["--time"], True), ([], False)]:
        assert main(["today", "-s", "local", "-f", "text", *flags]) == 0
        output = capsys.readouterr().out
        assert "Inspect logs" in output
        assert bool(re.search(r"\d{2}:\d{2}", output)) is visible
