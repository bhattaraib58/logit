import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from logit import settings_file
from logit.cli import main
from logit.domain import SyncResult
from logit.network import SourceError


class Discovery(unittest.TestCase):
    def report(self, *args, status=0):
        output = StringIO()
        with (
            redirect_stdout(output),
            patch("logit.providers.git.repository.collect", return_value=SyncResult()),
            patch("logit.providers.account.AccountProvider.fetch", return_value=SyncResult()),
        ):
            self.assertEqual(main(["standup", "-d", "10", "--tz", "UTC", "--format", "json", *args]), status)
        report = json.loads(output.getvalue())
        self.assertEqual(len(report["days"]), 10)
        return list(report["complete"])

    def test_default(self):
        self.assertEqual(self.report(), ["git"])
        settings_file.update("outlook", {"ics_url": "configured"})
        settings_file.update("google", {"refresh_token": "saved"})
        self.assertEqual(self.report(), ["git", "google", "outlook"])
        settings_file.update("jira", {"token": "saved"})
        self.assertEqual(self.report(), ["git", "google", "outlook", "jira"])

    def test_saved_graph(self):
        settings_file.update("outlook", {"refresh_token": "saved"})
        self.assertEqual(self.report(), ["git", "outlook"])

    @patch("logit.providers.account.state.configured", side_effect=AssertionError)
    def test_explicit(self, configured):
        self.assertEqual(self.report("--sources", "git"), ["git"])
        self.assertEqual(self.report("--sources", "jira, google"), ["jira", "google"])
        configured.assert_not_called()

    def test_unavailable_config(self):
        settings_file.update("outlook", {"ics_url": "configured"})
        with (
            patch(
                "logit.providers.google.provider.GoogleProvider.configured",
                side_effect=SourceError("Config unavailable"),
            ),
            patch("sys.stderr", new_callable=StringIO) as errors,
        ):
            self.assertEqual(self.report(status=3), ["git", "outlook", "google"])
            self.assertIn("Config unavailable", errors.getvalue())
