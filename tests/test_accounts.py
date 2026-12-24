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

    @patch("logit.sources.calendars.access", return_value="example")
    @patch("logit.sources.calendars.request")
    def test_calendar_privacy(self, request, access):
        from logit.sources import calendars
        from logit.report import render

        event = dict(id="1", iCalUID="common", visibility="public", summary="Sensitive",
                     start={"dateTime": "2025-12-31T23:00:00Z"},
                     end={"dateTime": "2026-01-01T01:00:00Z"}, status="confirmed")
        graph = dict(id="2", iCalUId="common", subject="Sensitive", isAllDay=False,
                     isCancelled=False, start=event["start"], end=event["end"], sensitivity="private")
        request.side_effect = [
            {"items": [dict(event, status="cancelled"), dict(event, start={"date": "2026-01-01"}),
                       dict(event, attendees=[{"self": True, "responseStatus": "declined"}])],
             "nextPageToken": "second"},
            {"items": [event]},
            {"value": [graph], "@odata.nextLink": "https://graph.microsoft.com/v1.0/next"},
            {"value": [dict(graph, responseStatus={"response": "declined"})]},
        ]
        sources = {s: Result(list(calendars.collect(WINDOW, s, {}))) for s in ("google", "outlook")}
        self.assertEqual([len(r.items) for r in sources.values()], [1, 1])
        report = build(WINDOW, sources)
        self.assertEqual(len(report["days"]["2026-01-01"]), 1)
        for fmt in ("json", "markdown", "text"):
            output = render(report, fmt)
            self.assertNotIn("Sensitive", output)
            self.assertIn("Busy", output)
        self.assertIn("00:00–01:00", render(report, "text"))

    @patch("logit.oauth.vault")
    @patch("logit.oauth.request", return_value={"access_token": "access", "refresh_token": "new"})
    @patch.dict("os.environ", {"LOGIT_OUTLOOK_CLIENT_ID": "id"}, clear=True)
    def test_refresh(self, request, vault):
        from logit.oauth import access
        vault.return_value = "previous"
        self.assertEqual(access("outlook"), "access")
        vault.assert_called_with("set", "outlook", "new")
