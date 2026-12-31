import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from logit.cli import main
from logit.domain import Activity, ActivityType, SyncResult
from logit.domain.dates import select


class Shortcuts(unittest.TestCase):
    def test_monday(self):
        monday = date(2026, 12, 28)
        zone = ZoneInfo("UTC")
        self.assertEqual(select("standup", monday, zone)[1], {"2026-12-25", "2026-12-28"})
        self.assertEqual(select("week", monday, zone)[0].first, monday)
        self.assertEqual(select("last monday", monday, zone)[0].first, date(2026, 12, 21))
        self.assertIsNone(select("standup", monday, zone, days=10)[1])

    @patch("logit.providers.git.repository.collect", return_value=SyncResult())
    def test_cli_dates(self, git):
        def days(*args):
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(main([*args, "--sources", "git", "--format", "json"]), 0)
            return list(json.loads(output.getvalue())["days"])

        self.assertEqual(len(days()), 1)
        self.assertEqual(len(days("standup")), 2)
        self.assertEqual(days("last", "10"), days("standup", "-d", "10"))
        self.assertEqual(days("last Friday"), days("last", "friday"))
        self.assertEqual(days("2025-01-10"), ["2025-01-10"])

    @patch("logit.providers.git.repository.collect")
    def test_rich_literal_text(self, git):
        def collect(window, *args):
            return SyncResult([Activity("git", "hash", window.start, "[red]subject", "repo", kind=ActivityType.COMMIT)])

        git.side_effect = collect
        with redirect_stdout(StringIO()) as output:
            main(["last", "2", "--sources", "git", "--format", "rich"])
        self.assertIn("[red]subject", output.getvalue())
        self.assertIn("1 commit", output.getvalue())
        self.assertNotIn("No activity", output.getvalue())

    @patch("logit.providers.git.repository.collect", return_value=SyncResult())
    @patch("logit.renderers.terminal.copy")
    @patch("logit.renderers.terminal.edit", return_value="edited")
    def test_edit_before_copy(self, edit, copy, git):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            main(["standup", "--sources", "git", "--edit", "--copy"])
        copy.assert_called_once_with("edited")

    @patch("logit.providers.git.repository.collect", return_value=SyncResult())
    def test_empty_ranges(self, git):
        for flags, count in [([], 1), (["--show-empty"], 10)]:
            with redirect_stdout(StringIO()) as output:
                main(["last", "10", "--sources", "git", "--format", "rich", *flags])
            self.assertEqual(output.getvalue().count("No activity found"), count)
