import unittest
from datetime import date
from unittest.mock import patch
from zoneinfo import ZoneInfo

from logit.domain import Activity, Result, Window
from logit.report import build
from logit.sources import jira

WINDOW = Window.ending(date(2026, 1, 1), 1, ZoneInfo("UTC"))


class Accounts(unittest.TestCase):
    @patch("logit.sources.jira.credential", return_value="example")
    @patch("logit.sources.jira.request")
    def test_jira(self, request, credential):
        issue = {"key": "API-4", "fields": {"summary": "Fix replies"}}
        move = {"id": "1", "author": {"accountId": "me"}, "created": "2026-01-01T12:00:00+0000",
                "items": [{"field": "status", "fromString": "Open", "toString": "Review"}]}
        request.side_effect = [
            {"accountId": "me"}, {"issues": [issue], "nextPageToken": "next"},
            {"total": 3, "values": [dict(move, author={"accountId": "bot"})]},
            {"total": 3, "values": [move, dict(move, id="2", created="2026-01-02T00:00:00Z")]},
            {"issues": []},
        ]
        moves = list(jira.collect(WINDOW, {"site": "example.atlassian.net", "email": "me", "projects": ["API"]}))
        self.assertEqual([m.title for m in moves], ["Open → Review"])
        commit = Activity("git", "sha", WINDOW.start, "API-4 fixes", "repo")
        rows = build(WINDOW, {"git": Result([commit]), "jira": Result(moves)})["days"]["2026-01-01"]
        self.assertEqual(rows[0]["group"], rows[1]["group"])
