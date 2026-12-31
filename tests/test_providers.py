import asyncio
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from logit.domain import Activity, ActivityType, DateRange, SyncResult
from logit.network import SourceError
from logit.providers.base import Query
from logit.providers.registry import REGISTRY
from logit.services import sync


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        window = DateRange.ending(date(2026, 12, 25), 1, ZoneInfo("UTC"))
        self.query = Query(window, Path.cwd(), frozenset(), {})

    async def test_parallel_fetch_preserves_order_and_isolates_failure(self):
        gate = asyncio.Barrier(4)

        async def fetch(window):
            await asyncio.wait_for(gate.wait(), 3)
            return SyncResult()

        async def fail(window):
            await asyncio.wait_for(gate.wait(), 3)
            raise RuntimeError("sensitive response")

        order = ["outlook", "git", "jira", "google"]
        registry = {name: Mock() for name in order}
        for name, provider in registry.items():
            provider.return_value.fetch = fail if name == "jira" else fetch
        with patch.dict(REGISTRY, registry):
            results = await sync.collect(order + ["git"], self.query)
        self.assertEqual(list(results), order)
        self.assertEqual([name for name, result in results.items() if result.errors], ["jira"])
        self.assertNotIn("sensitive", str(results))
        for provider in registry.values():
            provider.assert_called_once_with(self.query)

    async def test_partial_page_failure(self):
        def items(*args):
            event = Activity("jira", "1", self.query.window.start, "Done", kind=ActivityType.TICKET_TRANSITION)
            yield event
            yield event
            raise SourceError("Page unavailable")

        with patch("logit.providers.jira.provider.collect", items):
            result = (await sync.collect(["jira"], self.query))["jira"]
        self.assertEqual(len(result.items), 1)
        self.assertEqual(result.errors, ["Page unavailable"])

    async def test_diagnostics_skip_history_and_isolate_errors(self):
        from unittest.mock import AsyncMock

        from logit.domain import HealthStatus

        ready = Mock()
        ready.health_check = AsyncMock(return_value=HealthStatus(True, "Connected"))
        failed = Mock()
        failed.health_check = AsyncMock(side_effect=RuntimeError("private URL"))
        with (
            patch.dict(REGISTRY, {"git": Mock(return_value=ready), "jira": Mock(return_value=failed)}),
            patch("logit.services.history.plan", side_effect=AssertionError),
        ):
            results = await sync.diagnose(["jira", "git", "git"], self.query)
        assert list(results) == ["jira", "git"]
        assert not results["jira"].ok and "private URL" not in results["jira"].detail
        assert results["git"].ok
        ready.health_check.assert_awaited_once()
        ready.fetch.assert_not_called()

    async def test_parallel_limit_and_error_timings(self):
        active = peak = 0

        async def fetch(window):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0)
            active -= 1
            return SyncResult()

        providers = {name: Mock() for name in REGISTRY}
        for provider in providers.values():
            provider.return_value.fetch = fetch
        providers["jira"].side_effect = SourceError("Unavailable")
        with patch.dict(REGISTRY, providers):
            results = await sync.collect(list(providers), self.query)
        assert peak == 4
        assert results["jira"].errors == ["Unavailable"]
        assert all(result.elapsed is not None for result in results.values())
