import asyncio
import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch
from zoneinfo import ZoneInfo

from logit.cli import main
from logit.domain import Activity, ActivityType, DateRange, SyncResult
from logit.providers.base import Query
from logit.services import history
from logit.storage import database, repositories, snapshots
from logit.storage.migrations import MIGRATIONS


def test_incremental_missing_stale_and_failure(tmp_path):
    zone = ZoneInfo("America/Los_Angeles")
    window = DateRange.ending(date(2026, 3, 10), 5, zone)
    query = Query(window, tmp_path, frozenset(), {})
    provider = Mock()
    provider.name = "google"
    now = datetime(2026, 3, 10, 18, tzinfo=UTC)
    event = Activity("google", "one", window.start, "Secret", end=window.start + timedelta(hours=1),
                     private=True, kind=ActivityType.MEETING)
    provider.fetch = AsyncMock(return_value=SyncResult([event]))

    def run(mode, seconds=0):
        return asyncio.run(history.read(provider, query, mode=mode, key="key", now=now + timedelta(seconds=seconds)))

    first = run("sync")
    assert first.fetched_days == 5 and first.items[0].title == "Busy"
    assert b"Secret" not in database.location().read_bytes()
    assert run("auto").cached_days == 5
    provider.fetch.assert_awaited_once_with(window, None)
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
    with patch("logit.providers.account.vault", side_effect=AssertionError), \
            patch("logit.providers.git.repository.collect", side_effect=AssertionError):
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
    monkeypatch.setenv("LOGIT_GOOGLE_TOKEN", "private-token")
    key = snapshots.scope("google", query)
    assert "private-token" not in key
    query.settings["google"] = {"hide_titles": True}
    assert snapshots.scope("google", query) != key
    query.settings.clear()
    monkeypatch.setenv("LOGIT_GOOGLE_TOKEN", "second")
    assert snapshots.scope("google", query) != key


def test_version_one_upgrade():
    with sqlite3.connect(database.location()) as db:
        for statement in MIGRATIONS[0]:
            db.execute(statement)
        db.execute("INSERT INTO associations VALUES ('git:abc','PAY-142')")
        db.execute("PRAGMA user_version=1")
    assert snapshots.inventory() == {}
    assert repositories.links() == {"git:abc": "PAY-142"}
