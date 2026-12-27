import asyncio
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from logit.domain import Activity, ActivityType, Result, Window
from logit.network import SourceError
from logit.providers.base import Query
from logit.providers.registry import REGISTRY
from logit.services import sync


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        window = Window.ending(date(2026, 12, 25), 1, ZoneInfo("UTC"))
        self.query = Query(window, Path.cwd(), frozenset(), {})

    async def test_parallel_fetch_preserves_order_and_isolates_failure(self):
        gate = asyncio.Barrier(4)

        async def fetch(window, cursor):
            await asyncio.wait_for(gate.wait(), 3)
            return Result()

        async def fail(window, cursor):
            await asyncio.wait_for(gate.wait(), 3)
            raise RuntimeError("sensitive response")

        order = ["outlook", "git", "jira", "google"]
        registry = {name: Mock() for name in order}
        for name, provider in registry.items():
            provider.return_value.fetch = fail if name == "jira" else fetch
        with patch.dict(REGISTRY, registry):
            results = await sync.run(order + ["git"], self.query)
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
            result = (await sync.run(["jira"], self.query))["jira"]
        self.assertEqual(len(result.items), 1)
        self.assertEqual(result.errors, ["Page unavailable"])
