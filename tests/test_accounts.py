import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from logit.domain import Activity, ActivityType, DateRange, SyncResult
from logit.providers.base import Query
from logit.providers.jira import provider as jira
from logit.services.standup import build

WINDOW = DateRange.ending(date(2026, 1, 1), 1, ZoneInfo("UTC"))


class Accounts(unittest.TestCase):
    @patch("logit.providers.jira.client.request")
    def test_jira(self, request):
        issue = {"key": "API-4", "fields": {"summary": "Fix replies"}}
        move = {
            "id": "1",
            "author": {"accountId": "me"},
            "created": "2026-01-01T12:00:00+0000",
            "items": [{"field": "status", "fromString": "Open", "toString": "Review"}],
        }
        request.side_effect = [
            {"accountId": "me"},
            {"issues": [issue], "nextPageToken": "next"},
            {"total": 3, "values": [dict(move, author={"accountId": "bot"})]},
            {"total": 3, "values": [move, dict(move, id="2", created="2026-01-02T00:00:00Z")]},
            {"issues": []},
        ]
        moves = list(
            jira.collect(
                WINDOW, {"token": "example", "site": "example.atlassian.net", "email": "me", "projects": ["API"]}
            )
        )
        self.assertEqual([m.title for m in moves], ["Open → Review"])
        commit = Activity("git", "sha", WINDOW.start, "API-4 fixes", "repo", kind=ActivityType.COMMIT)
        rows = build(WINDOW, {"git": SyncResult([commit]), "jira": SyncResult(moves)})["days"]["2026-01-01"]
        self.assertEqual(rows[0]["group"], rows[1]["group"])

    @patch("logit.providers.calendars.access", return_value="example")
    @patch("logit.providers.calendars.request")
    def test_calendar_privacy(self, request, access):
        from logit.providers.registry import REGISTRY
        from logit.renderers import render

        event = dict(
            id="1",
            iCalUID="common",
            visibility="public",
            summary="Sensitive",
            start={"dateTime": "2025-12-31T23:00:00Z"},
            end={"dateTime": "2026-01-01T01:00:00Z"},
            status="confirmed",
        )
        graph = dict(
            id="2",
            iCalUId="common",
            subject="Sensitive",
            isAllDay=False,
            isCancelled=False,
            start=event["start"],
            end=event["end"],
            sensitivity="private",
        )
        request.side_effect = [
            {
                "items": [
                    dict(event, status="cancelled"),
                    dict(event, start={"date": "2026-01-01"}),
                    dict(event, attendees=[{"self": True, "responseStatus": "declined"}]),
                ],
                "nextPageToken": "second",
            },
            {"items": [event]},
            {"value": [graph], "@odata.nextLink": "https://graph.microsoft.com/v1.0/next"},
            {"value": [dict(graph, responseStatus={"response": "declined"})]},
        ]
        query = Query(WINDOW, Path.cwd(), frozenset(), {})
        sources = {s: SyncResult(list(REGISTRY[s](query).activities(WINDOW, {}))) for s in ("google", "outlook")}
        self.assertEqual([len(r.items) for r in sources.values()], [1, 1])
        report = build(WINDOW, sources)
        self.assertEqual(len(report["days"]["2026-01-01"]), 1)
        for fmt in ("json", "markdown", "text"):
            output = render(report, fmt)
            self.assertNotIn("Sensitive", output)
            self.assertIn("Busy", output)
        self.assertIn("00:00–01:00", render(report, "text"))

    @patch("logit.auth.oauth.request", return_value={"access_token": "access", "refresh_token": "new"})
    def test_refresh(self, request):
        from logit import settings_file
        from logit.auth.oauth import access

        saved = {"client_id": "id", "refresh_token": "previous"}
        settings_file.update("outlook", saved)
        self.assertEqual(access("outlook", saved), "access")
        self.assertEqual(settings_file.read()["outlook"]["refresh_token"], "new")
        self.assertEqual(saved["refresh_token"], "new")

    def test_google_desktop_client(self):
        from logit.auth.registration import oauth_config
        from logit.network import SourceError

        fields = {"client_id": "id", "client_secret": "sample"}
        self.assertEqual(oauth_config("google", {**fields, "token_uri": "ignored"})[-1], fields)
        with self.assertRaises(SourceError):
            oauth_config("google", {"client_id": "id"})

    @patch("logit.providers.calendars.access", return_value="example")
    @patch("logit.providers.calendars.request")
    def test_google_default_visibility_shows_meeting_title(self, request, access):
        from logit.providers.google import GoogleProvider
        from logit.renderers import render

        event = dict(
            id="1",
            summary="Team review",
            status="confirmed",
            start={"dateTime": "2026-01-01T10:00:00Z"},
            end={"dateTime": "2026-01-01T10:30:00Z"},
        )
        for visibility, hide, expected in [
            (None, False, "Team review"),
            ("default", False, "Team review"),
            ("public", False, "Team review"),
            ("private", False, "Busy"),
            ("confidential", False, "Busy"),
            ("unknown", False, "Busy"),
            (None, True, "Busy"),
        ]:
            with self.subTest(visibility=visibility, hide=hide):
                item = dict(event, visibility=visibility) if visibility else event
                request.return_value = {"items": [item]}
                provider = GoogleProvider(Query(WINDOW, Path.cwd(), frozenset(), {}))
                meetings = list(provider.activities(WINDOW, {"hide_titles": hide}))
                report = build(WINDOW, {"google": SyncResult(meetings)})
                self.assertIn(f"10:00–10:30  {expected}", render(report, "text"))
                if expected == "Busy":
                    self.assertNotIn("Team review", render(report, "json"))
