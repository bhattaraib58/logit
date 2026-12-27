import json
import unittest
from datetime import date
from unittest.mock import patch
from zoneinfo import ZoneInfo

from logit.auth.credentials import manage
from logit.domain import Window
from logit.network import SourceError
from logit.providers.jira import provider as jira


class JiraLogin(unittest.TestCase):
    @patch("logit.providers.jira.client.request")
    @patch("logit.auth.credentials.vault")
    @patch("logit.providers.jira.auth.getpass", return_value="example")
    @patch("builtins.input", side_effect=["https://test.atlassian.net/", "user@example.org", "app, ops", ""])
    def test_scoped_login_and_history(self, prompt, password, vault, request):
        cloud = "11111111-1111-1111-1111-111111111111"
        info = {"cloudId": cloud}
        account = {"accountId": "test:123"}
        page = {"issues": [{"key": "APP-7", "fields": {"summary": "Fix login"}}]}
        change = {
            "created": "2026-01-01T09:00:00Z",
            "author": account,
            "id": "1",
            "items": [{"field": "status", "fromString": "Review", "toString": "Done"}],
        }
        reopen = dict(
            change,
            id="2",
            created="2026-01-01T10:00:00Z",
            items=[{"field": "status", "fromString": "Done", "toString": "Open"}],
        )
        request.side_effect = [info, account, page, info, account, page, {"values": [change, reopen], "total": 2}]
        with patch("builtins.print") as output:
            manage("login", "jira")
        self.assertNotIn("example", str(output.call_args_list))
        self.assertEqual(request.call_args_list[0].kwargs, {})
        self.assertEqual(
            request.call_args_list[1].args[0], f"https://api.atlassian.com/ex/jira/{cloud}/rest/api/3/myself"
        )
        saved = vault.call_args.args[2]
        self.assertEqual(json.loads(saved)["config"]["projects"], ["APP", "OPS"])
        with patch("logit.providers.jira.provider.credential", return_value=saved):
            moves = list(jira.collect(Window.ending(date(2026, 1, 1), 1, ZoneInfo("UTC")), {}))
        self.assertEqual([m.title for m in moves], ["Review → Done", "Done → Open"])
        self.assertIn('CHANGED BY "test:123" DURING', request.call_args_list[5].kwargs["params"]["jql"])

    @patch("logit.providers.jira.client.request", side_effect=SourceError("HTTP 401"))
    @patch("logit.auth.credentials.vault")
    @patch("logit.providers.jira.auth.getpass", return_value="example")
    @patch("builtins.input", side_effect=["test.atlassian.net", "user@example.org", "APP", "n"])
    def test_failed_login_preserves_previous_account(self, prompt, password, vault, request):
        with self.assertRaises(SourceError):
            manage("login", "jira")
        vault.assert_called_once_with("get", "jira")
        self.assertEqual(request.call_args.args[0], "https://test.atlassian.net/rest/api/3/myself")
