import json
from datetime import UTC, date, timedelta

from logit.cli import main
from logit.domain import Activity, ActivityType as Kind, DateRange, SyncResult
from logit.renderers import render
from logit.services.brief import generate
from logit.services.standup import build


def test_workday_summary_separates_plans_meetings_and_blockers():
    window = DateRange.ending(date(2026, 12, 24), 2, UTC)
    now = window.start
    events = [
        Activity("jira", "1", now, "Open → Review", "Refund", ticket="PAY-5", kind=Kind.TICKET_TRANSITION),
        Activity("jira", "2", now + timedelta(minutes=1), "Review → Done", "Refund",
                 ticket="PAY-5", kind=Kind.TICKET_TRANSITION),
        Activity("git", "abc", now, "Guard retries", "repo", branch="PAY-5", kind=Kind.COMMIT),
        Activity("local", "3", now, "Waiting on deployment", kind=Kind.BLOCKER),
        Activity("local", "4", now + timedelta(days=1), "Check metrics", kind=Kind.PLAN),
        Activity("google", "5", now, "Planning", end=now + timedelta(hours=1), kind=Kind.MEETING),
    ]
    report = build(window, {"fixture": SyncResult(events), "outlook": SyncResult(errors=["unavailable"])})
    report["standup"] = generate(report, "2026-12-24", True)
    assert report["standup"][0]["lines"] == ["PAY-5 · Refund — Open → Review → Done · 1 commit — Guard retries"]
    for fmt in ("text", "markdown", "slack"):
        output = render(report, fmt)
        assert "Incomplete data for outlook" in output
        assert "Scheduled meetings" in output and output.count("Planning") == 1
        assert "Plans" in output and output.count("Check metrics") == 1
        assert "Blockers reported" in output and output.count("Waiting on deployment") == 1


def test_standup_cli_formats(capsys):
    assert main(["plan", "Inspect logs", "--ticket", "PAY-7"]) == 0
    capsys.readouterr()
    for fmt in ["rich", "json", "text", "markdown", "slack"]:
        assert main(["standup", "--format", fmt, "--sources", "local"]) == 0
        text = capsys.readouterr().out
        assert "Previous workday" in text and "Inspect logs" in text
        if fmt == "json":
            data = json.loads(text)
            assert len(data["days"]) == 2
            assert data["standup"][-1]["heading"] == "Plans"
    for args in [["--details"], ["-d", "2"]]:
        assert main(["standup", "--format", "json", "--sources", "local", *args]) == 0
        assert "standup" not in json.loads(capsys.readouterr().out)
    assert main(["standup", "--format", "json", "--sources", "local", "-d", "2", "--summary"]) == 0
    assert "standup" in json.loads(capsys.readouterr().out)
