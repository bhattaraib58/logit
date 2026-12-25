import unittest
from datetime import date
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from logit import providers
from logit.domain import Activity, Result, Window
from logit.network import SourceError


class ProviderTests(unittest.TestCase):
    def setUp(self):
        window = Window.ending(date(2026, 12, 25), 1, ZoneInfo("UTC"))
        self.query = providers.Query(window, Path.cwd(), frozenset(), {})

    def test_parallel_fetch_preserves_order_and_isolates_failure(self):
        gate = Barrier(4, timeout=3)

        def fetch(query):
            gate.wait()
            return Result()

        def fail(query):
            gate.wait()
            raise RuntimeError("sensitive response")

        order = ["outlook", "git", "jira", "google"]
        registry = {name: Mock() for name in order}
        for name, provider in registry.items():
            provider.fetch.side_effect = fail if name == "jira" else fetch
        with patch.dict(providers.REGISTRY, registry):
            results = providers.collect(order + ["git"], self.query)
        self.assertEqual(list(results), order)
        self.assertEqual([name for name, result in results.items() if result.errors], ["jira"])
        self.assertNotIn("sensitive", str(results))
        for provider in registry.values():
            provider.fetch.assert_called_once_with(self.query)

    def test_partial_page_failure(self):
        def items(*args):
            event = Activity("jira", "1", self.query.window.start, "Done")
            yield event
            yield event
            raise SourceError("Page unavailable")

        with patch("logit.sources.jira.collect", items):
            result = providers.collect(["jira"], self.query)["jira"]
        self.assertEqual(len(result.items), 1)
        self.assertEqual(result.errors, ["Page unavailable"])
