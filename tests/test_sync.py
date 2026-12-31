import asyncio
import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch
from zoneinfo import ZoneInfo

import pytest

from logit.cli import main
from logit.domain import Activity, ActivityType, DateRange, SyncResult
from logit.providers.base import Query
from logit.services import history
from logit.storage import database, repositories, snapshots


def test_incremental_missing_stale_and_failure(tmp_path):
    zone = ZoneInfo("America/Los_Angeles")
    window = DateRange.ending(date(2026, 3, 10), 5, zone)
    query = Query(window, tmp_path, frozenset(), {})
    provider = Mock()
    provider.name = "google"
    now = datetime(2026, 3, 10, 18, tzinfo=UTC)
    event = Activity(
        "google",
        "one",
        window.start,
        "Secret",
        end=window.start + timedelta(hours=1),
        private=True,
        kind=ActivityType.MEETING,
    )
    provider.fetch = AsyncMock(return_value=SyncResult([event]))

    def run(mode, seconds=0):
        return asyncio.run(history.read(provider, query, mode=mode, key="key", now=now + timedelta(seconds=seconds)))

    first = run("sync")
    assert first.fetched_days == 5 and first.items[0].title == "Busy"
    assert b"Secret" not in database.location().read_bytes()
    assert run("auto").cached_days == 5
    provider.fetch.assert_awaited_once_with(window)
    assert run("sync").fetched_days == 2
    assert provider.fetch.await_args.args[0].first == date(2026, 3, 9)
    provider.fetch.return_value = SyncResult(errors=["timeout"])
    failed = run("full")
    assert failed.errors and failed.cached_days == 5 and len(failed.items) == 1
    assert run("offline").items == first.items
    provider.fetch.return_value = SyncResult()
    assert run("full").items == []
    assert run("auto", 301).fetched_days == 2
    assert run("auto", 90000).fetched_days == 5


def test_cache_holes_and_overnight(tmp_path):
    window = DateRange.ending(date(2026, 3, 10), 4, UTC)
    query = Query(window, tmp_path, frozenset(), {})
    start = window.start + timedelta(hours=23)
    item = Activity("google", "1", start, "Call", end=start + timedelta(hours=2), kind=ActivityType.MEETING)
    span = DateRange.ending(date(2026, 3, 8), 2, UTC)
    snapshots.store("google", "key", span, [item], int(datetime.now(UTC).timestamp()))
    provider = Mock()
    provider.name = "google"
    provider.fetch = AsyncMock(return_value=SyncResult())
    offline = asyncio.run(history.read(provider, query, mode="offline", key="key"))
    assert offline.errors and offline.items == [item]
    provider.fetch.assert_not_called()
    result = asyncio.run(history.read(provider, query, mode="auto", key="key"))
    assert result.fetched_days == 2 and result.cached_days == 2
    assert provider.fetch.await_args.args[0].first == date(2026, 3, 9)


def test_cli_offline_and_clear(capsys, tmp_path):
    assert main(["add", "Keep me", "--ticket", "APP-1"]) == 0
    with patch("logit.providers.git.repository.collect", return_value=SyncResult()):
        assert main(["sync", "--source", "git", "-d", "3"]) == 0
    capsys.readouterr()
    with (
        patch("logit.providers.account.state.configured", side_effect=AssertionError),
        patch("logit.providers.git.repository.collect", side_effect=AssertionError),
    ):
        assert main(["last", "3", "--offline", "--format", "json"]) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["sync"]["git"]["cached_days"] == 3
        assert main(["--offline", "-p", str(tmp_path), "--sources", "git"]) == 1
    assert main(["cache", "clear"]) == 0
    assert snapshots.inventory() == {}
    assert repositories.links()
    assert main(["--sources", "local", "--format", "text"]) == 0
    assert "Keep me" in capsys.readouterr().out


def test_change_account_and_visibility_isolation(monkeypatch, tmp_path):
    window = DateRange.ending(date(2026, 1, 1), 1, UTC)
    query = Query(window, tmp_path, frozenset(), {})
    query.settings["google"] = {"refresh_token": "private-token"}
    key = snapshots.scope("google", query)
    assert "private-token" not in key
    query.settings["google"] = {"hide_titles": True}
    assert snapshots.scope("google", query) != key
    query.settings.clear()
    query.settings["google"] = {"refresh_token": "second"}
    assert snapshots.scope("google", query) != key


def test_initial_schema_and_reopen():
    with database.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone() == (database.SCHEMA_VERSION,)
        columns = {row[1] for row in db.execute("PRAGMA table_info(entries)")}
        assert "closed_at" in columns
        db.execute("INSERT INTO associations VALUES ('git:abc','PAY-142')")
    assert snapshots.inventory() == {}
    assert repositories.links() == {"git:abc": "PAY-142"}


def test_incompatible_database_is_untouched():
    from contextlib import closing

    with closing(sqlite3.connect(database.location())) as db:
        db.execute("PRAGMA user_version=1")
        with pytest.raises(sqlite3.DatabaseError, match="Unsupported Logit database version"):
            with database.connect():
                pytest.fail("Opened an incompatible database")
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_multi_provider_report_matches_offline_with_local_entries(monkeypatch, capsys):
    from logit.providers.registry import REGISTRY

    day = "2026-12-25"
    start = datetime(2026, 12, 25, 14, tzinfo=UTC)
    sources = ",".join(REGISTRY)
    events = {
        "git": Activity("git", "abc", start, "Protect retries", "backend", branch="topic", kind=ActivityType.COMMIT),
        "jira": Activity(
            "jira", "PAY-5/7", start, "Review → Done", "Retry", ticket="PAY-5", kind=ActivityType.TICKET_TRANSITION
        ),
        "github": Activity(
            "github",
            "org/backend#4",
            start,
            "PAY-5 Fix",
            "org/backend",
            branch="topic",
            kind=ActivityType.PULL_REQUEST,
            change_id="4",
        ),
        "gitlab": Activity(
            "gitlab",
            "org/backend!1/review/6",
            start,
            "PAY-5 Reviewed",
            "org/backend",
            kind=ActivityType.CODE_REVIEW,
            change_id="1",
        ),
    }
    for calendar in ("google", "outlook"):
        events[calendar] = Activity(
            calendar,
            "event",
            start,
            "Sync",
            "Scheduled meetings",
            end=start + timedelta(hours=1),
            uid="mirror",
            kind=ActivityType.MEETING,
        )
    for name, event in events.items():
        provider = Mock()
        provider.name = name
        provider.fetch = AsyncMock(return_value=SyncResult([event]))
        monkeypatch.setitem(REGISTRY, name, Mock(return_value=provider))
    assert main(["add", "Pairing", "--ticket", "PAY-5", "--date", day, "--tz", "UTC"]) == 0
    options = ["--date", day, "--tz", "UTC", "--sources", sources]
    assert main(["sync", *options]) == 0
    capsys.readouterr()
    for name in events:
        REGISTRY[name].return_value.fetch = AsyncMock(side_effect=AssertionError("unexpected fetch"))
    assert main(["standup", *options, "--offline", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert all(report["complete"].values())
    assert len(report["days"][day]) == 6
    work = [row for row in report["days"][day] if row["work_item"] == "PAY-5"]
    assert len(work) == 5
    assert {"Protect retries", "PAY-5 Reviewed", "Pairing", "Review → Done"} <= {row["title"] for row in work}
    for name in events:
        REGISTRY[name].return_value.fetch.assert_not_called()


def test_retention_clips_sync_preserves_old_live_results_and_notes(capsys):
    def collect(window, *args):
        return SyncResult(
            [
                Activity(
                    "git",
                    str(day),
                    datetime.combine(day, datetime.min.time(), window.zone),
                    "Change",
                    "repo",
                    kind=ActivityType.COMMIT,
                )
                for day in window
            ]
        )

    with patch("logit.providers.git.repository.collect", side_effect=collect):
        assert main(["add", "Permanent", "--date", "2021-01-01"]) == 0
        assert main(["sync", "--source", "git", "-d", "5"]) == 0
        assert main(["config", "--retention-days", "2"]) == 0
        assert next(iter(snapshots.inventory().values()))[0] == 2
        assert main(["sync", "--source", "git", "--full"]) == 0
        capsys.readouterr()
        assert main(["last", "5", "--sources", "git", "--format", "json"]) == 0
        data = json.loads(capsys.readouterr().out)
        assert all(len(rows) == 1 for rows in data["days"].values())
        assert data["sync"]["git"]["last_sync"]
        assert next(iter(snapshots.inventory().values()))[0] == 2
        assert main(["2021-01-01", "--sources", "local", "--format", "text"]) == 0
        assert "Permanent" in capsys.readouterr().out


def test_no_persistence_is_live_only_and_preserves_existing_history(capsys):
    with patch("logit.providers.git.repository.collect", return_value=SyncResult()):
        assert main(["sync", "--source", "git", "-d", "1"]) == 0
        stored = snapshots.inventory()
        assert main(["config", "--no-persistence"]) == 0
        assert main(["sync", "--source", "git"]) == 1
        assert main(["last", "10", "--sources", "git"]) == 0
        assert snapshots.inventory() == stored
        assert main(["config", "--persistence"]) == 0
        assert main(["sync", "--source", "git", "-d", "3"]) == 0
        assert next(iter(snapshots.inventory().values()))[0] == 3


def test_yesterday_refresh_empty_calendar_and_live_only(capsys):
    def meeting(window, options):
        return [
            Activity(
                "google",
                "1",
                window.start,
                "Morning check-in",
                end=window.start + timedelta(minutes=30),
                kind=ActivityType.MEETING,
            )
        ]

    args = ["yesterday", "--sources", "google", "--format", "rich"]
    with patch("logit.providers.google.provider.GoogleProvider.activities", return_value=[]) as fetch:
        assert main(["sync", "-d", "2", "--source", "google"]) == 0
        assert main(args) == 0
        assert "No timed meetings found" in capsys.readouterr().out
        assert fetch.call_count == 1
        fetch.side_effect = meeting
        assert main([*args, "--refresh"]) == 0
        assert fetch.call_count == 2
        assert main([*args, "--offline"]) == 0
        output = capsys.readouterr().out
        assert output.count("Morning check-in") == 2 and "No timed meetings" not in output
        assert main(["cache", "clear"]) == 0
        assert main([*args, "--refresh"]) == 0
        assert not snapshots.inventory()


def test_verbose_keeps_json_clean_and_normal_reports_quiet(capsys):
    with patch("logit.providers.git.repository.collect", return_value=SyncResult()):
        assert main(["sync", "-s", "git", "-d", "2"]) == 0
    capsys.readouterr()
    args = ["yesterday", "--offline", "-s", "git"]
    assert main(args) == 0
    assert not capsys.readouterr().err
    assert main(["-v", *args, "-f", "json"]) == 0
    output = capsys.readouterr()
    assert "1 cached days" in output.err and "last sync" in output.err
    assert json.loads(output.out)["complete"]["git"]
