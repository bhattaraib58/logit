import subprocess
import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from logit.domain import Activity, DateRange
from logit.domain import ActivityType as Kind
from logit.providers.git import repository as git
from logit.services.correlation import correlate


class Correlation(unittest.TestCase):
    def test_work_item(self):
        now = datetime.now(UTC)
        items = [
            Activity("jira", "1", now, "Review", "Refund", ticket="PAY-142", kind=Kind.TICKET_TRANSITION),
            Activity("git", "2", now, "Update", "repo", branch="feature/pay-142-fix", kind=Kind.COMMIT),
            Activity("github", "3", now, "PAY-142 ship", "repo", change_id="4", kind=Kind.PULL_REQUEST),
            Activity("github", "4", now, "Reviewed", "repo", change_id="4", kind=Kind.CODE_REVIEW),
            Activity("local", "5", now, "Investigate", kind=Kind.NOTE, references=("PAY-142", "SUP-2")),
            Activity("local", "6", now, "Awaiting deploy", kind=Kind.BLOCKER),
        ]
        (work,) = correlate(reversed(items), {"local:6": "PAY-142"})
        self.assertEqual(work.title, "PAY-142 · Refund")
        self.assertEqual(work.references[items[4]], ("PAY-142", "SUP-2"))
        self.assertCountEqual(items, work.references)

    def test_issue_scoping_and_manual_priority(self):
        now = datetime.now(UTC)
        a = Activity("local", "1", now, "fix #8", "alpha", kind=Kind.NOTE)
        b = Activity("local", "2", now, "beta#8", "other", kind=Kind.NOTE)
        c = Activity("git", "3", now, "PAY-9", "repo", kind=Kind.COMMIT, association="alpha#8")
        groups = {w.key: w for w in correlate([a, b, c])}
        self.assertCountEqual(groups["alpha#8"].references, [a, c])
        self.assertEqual(groups["beta#8"].references[b], ("beta#8",))

    def test_branch_stops_at_shared_history(self):
        with TemporaryDirectory() as folder:

            def run(*args):
                subprocess.run(["git", "-C", folder, *args], capture_output=True, check=True)

            run("init", "-b", "main")
            run("config", "user.name", "Example")
            run("config", "user.email", "test@example.org")
            run("commit", "--allow-empty", "-m", "Shared")
            run("checkout", "-b", "feature/PAY-123")
            for name in ("First", "Second"):
                run("commit", "--allow-empty", "-m", name)
            result = git.collect(DateRange.ending(datetime.now(UTC).date(), 2, UTC), Path(folder), set())
            self.assertFalse(result.errors)
            self.assertEqual(
                {i.title: i.branch for i in result.items},
                {"Shared": "", "First": "feature/PAY-123", "Second": "feature/PAY-123"},
            )

    def test_explicit_issue_url_and_project_reference_match(self):
        now = datetime.now(UTC)
        first = Activity("git", "sha", now, "Fix https://github.com/acme/repo-2/issues/17", kind=Kind.COMMIT)
        second = Activity("local", "note", now, "Check #17", "acme/repo-2", kind=Kind.NOTE)
        (work,) = correlate([first, second])
        self.assertEqual(work.key, "acme/repo-2#17")


def test_one_reference_scan_per_event_and_no_cross_row_references():
    from unittest.mock import patch

    from logit.domain import SyncResult
    from logit.renderers import render
    from logit.services import correlation
    from logit.services.standup import build

    now = datetime.now(UTC)
    window = DateRange.ending(now.date(), 1, UTC)
    events = [
        Activity("github", "1/review/2", now, "Check OPS-7", "repo", change_id="1", kind=Kind.CODE_REVIEW),
        Activity("github", "1", now, "PAY-5 and OPS-8", "repo", change_id="1", kind=Kind.PULL_REQUEST),
        Activity("local", "3", now, "Retry OPS-9 and OPS-9", kind=Kind.NOTE),
    ]
    with patch.object(correlation, "references", wraps=correlation.references) as scan:
        report = build(window, {"fixture": SyncResult(events)}, {"local:3": "PAY-5"})
        for fmt in ("text", "markdown", "json", "slack"):
            render(report, fmt)
        assert scan.call_count == len(events)
    rows = report["days"][str(now.date())]
    assert {row["id"]: row["related"] for row in rows} == {
        "1": ["PAY-5", "OPS-8"],
        "1/review/2": ["PAY-5", "OPS-7"],
        "3": ["PAY-5", "OPS-9"],
    }
