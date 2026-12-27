import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from logit.domain import Activity, ActivityType, Result, Window
from logit.providers.base import Query
from logit.providers.jira import provider as jira
from logit.services.standup import build

WINDOW = Window.ending(date(2026, 1, 1), 1, ZoneInfo("UTC"))


class Accounts(unittest.TestCase):
    @patch("logit.providers.jira.provider.credential", return_value="example")
    @patch("logit.providers.jira.client.request")
    def test_jira(self, request, credential):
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
        moves = list(jira.collect(WINDOW, {"site": "example.atlassian.net", "email": "me", "projects": ["API"]}))
        self.assertEqual([m.title for m in moves], ["Open → Review"])
        commit = Activity("git", "sha", WINDOW.start, "API-4 fixes", "repo", kind=ActivityType.COMMIT)
        rows = build(WINDOW, {"git": Result([commit]), "jira": Result(moves)})["days"]["2026-01-01"]
        self.assertEqual(rows[0]["group"], rows[1]["group"])

    @patch.dict("os.environ", {"OUTLOOK_ICS_URL": ""})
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
        sources = {s: Result(list(REGISTRY[s](query).activities(WINDOW, {}))) for s in ("google", "outlook")}
        self.assertEqual([len(r.items) for r in sources.values()], [1, 1])
        report = build(WINDOW, sources)
        self.assertEqual(len(report["days"]["2026-01-01"]), 1)
        for fmt in ("json", "markdown", "text"):
            output = render(report, fmt)
            self.assertNotIn("Sensitive", output)
            self.assertIn("Busy", output)
        self.assertIn("00:00–01:00", render(report, "text"))

    @patch("logit.auth.oauth.vault")
    @patch("logit.auth.oauth.request", return_value={"access_token": "access", "refresh_token": "new"})
    @patch.dict("os.environ", {"LOGIT_OUTLOOK_CLIENT_ID": "id"}, clear=True)
    def test_refresh(self, request, vault):
        from logit.auth.oauth import access

        vault.return_value = "previous"
        self.assertEqual(access("outlook"), "access")
        vault.assert_called_with("set", "outlook", "new")

    @patch.dict("os.environ", {}, clear=True)
    @patch("logit.auth.registration.Path.read_text")
    def test_google_desktop_client(self, read):
        from logit.auth.registration import client
        from logit.network import SourceError

        read.return_value = '{"installed":{"client_id":"id","client_secret":"sample","token_uri":"ignored"}}'
        self.assertEqual(client("google"), {"client_id": "id", "client_secret": "sample"})
        read.return_value = '{"web":{"client_secret":"sample"}}'
        with self.assertRaisesRegex(SourceError, "Desktop app"):
            client("google")
        read.return_value = '{"installed":{}}'
        with self.assertRaises(SourceError):
            client("google")

    def test_project_google_credentials(self):
        import os

        environment = patch.dict(os.environ, {"LOGIT_HOME": ""})
        environment.start()
        self.addCleanup(environment.stop)
        from contextlib import chdir
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from logit.auth.registration import google_credentials_path

        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            package = root / "src/logit"
            package.mkdir(parents=True)
            local = root / "google-credentials.json"
            legacy = root / ".config/logit/google-credentials.json"
            with (
                chdir(package),
                patch("logit.auth.registration.__file__", str(package / "auth/oauth.py")),
                patch("logit.auth.registration.Path.home", return_value=root),
            ):
                self.assertEqual(google_credentials_path(), local)
                legacy.parent.mkdir(parents=True)
                legacy.touch()
                self.assertEqual(google_credentials_path(), legacy)
                local.touch()
                self.assertEqual(google_credentials_path(), local)

    @patch.dict("os.environ", {"OUTLOOK_ICS_URL": ""})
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
                report = build(WINDOW, {"google": Result(meetings)})
                self.assertIn(f"10:00–10:30  {expected}", render(report, "text"))
                if expected == "Busy":
                    self.assertNotIn("Team review", render(report, "json"))
