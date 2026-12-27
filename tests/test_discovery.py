import json
import os
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from logit.cli import main
from logit.domain import Result
from logit.network import SourceError


@patch.dict(os.environ, {f"LOGIT_{name}_TOKEN": "" for name in ("GOOGLE", "OUTLOOK", "JIRA", "GITHUB", "GITLAB")})
@patch("logit.providers.outlook.ics.subscription", return_value="")
@patch("logit.providers.account.vault", return_value=None)
class Discovery(unittest.TestCase):
    def report(self, *args, status=0):
        output = StringIO()
        with (
            redirect_stdout(output),
            patch("logit.providers.git.repository.collect", return_value=Result()),
            patch("logit.providers.account.AccountProvider.fetch", return_value=Result()),
        ):
            self.assertEqual(main(["standup", "-d", "10", "--tz", "UTC", "--format", "json", *args]), status)
        report = json.loads(output.getvalue())
        self.assertEqual(len(report["days"]), 10)
        return list(report["complete"])

    def test_default(self, vault, subscription):
        self.assertEqual(self.report(), ["git"])
        subscription.return_value = "configured"
        vault.side_effect = lambda action, source: "saved" if source == "google" else None
        self.assertEqual(self.report(), ["git", "google", "outlook"])
        os.environ["LOGIT_JIRA_TOKEN"] = "configured"
        self.assertEqual(self.report(), ["git", "google", "outlook", "jira"])

    def test_saved_graph(self, vault, subscription):
        vault.side_effect = lambda action, source: "saved" if source == "outlook" else None
        self.assertEqual(self.report(), ["git", "outlook"])

    def test_explicit(self, vault, subscription):
        self.assertEqual(self.report("--sources", "git"), ["git"])
        self.assertEqual(self.report("--sources", "jira, google"), ["jira", "google"])
        vault.assert_not_called()
        subscription.assert_not_called()

    def test_unavailable_keyring(self, vault, subscription):
        vault.side_effect = SourceError("Keyring unavailable")
        subscription.return_value = "configured"
        with patch("sys.stderr", new_callable=StringIO) as errors:
            self.assertEqual(self.report(status=3), ["git", "outlook", "google", "jira"])
            self.assertIn("Keyring unavailable", errors.getvalue())
