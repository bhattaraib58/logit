import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from logit.auth.registration import oauth_config
from logit.domain import Window
from logit.network import SourceError
from logit.providers.base import Query
from logit.providers.outlook import OutlookProvider


class Outlook(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    @patch("logit.auth.registration.project_root")
    def test_desktop_registration(self, root):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root.return_value = Path(folder.name)
        env = root.return_value / ".env"
        tenant = "11111111-1111-1111-1111-111111111111"
        app = "22222222-2222-2222-2222-222222222222"
        for value in ("common", "consumers", "organizations", tenant):
            env.write_text(f'LOGIT_OUTLOOK_CLIENT_ID="{app}"\nLOGIT_OUTLOOK_TENANT_ID={value}\n')
            login, token, scope, fields = oauth_config("outlook")
            self.assertIn(f"/{value}/oauth2/v2.0/authorize", login)
            self.assertIn(f"/{value}/oauth2/v2.0/token", token)
            self.assertIn("Calendars.ReadBasic", scope)
            self.assertEqual(fields, {"client_id": app})
        env.write_text(f"LOGIT_OUTLOOK_CLIENT_ID={app}\nLOGIT_OUTLOOK_TENANT_ID=invalid/path")
        with self.assertRaises(SourceError):
            oauth_config("outlook")

        os.environ.update(LOGIT_OUTLOOK_CLIENT_ID="override", LOGIT_OUTLOOK_TENANT_ID="")
        login, _, _, fields = oauth_config("outlook")
        self.assertIn("/common/", login)
        self.assertEqual(fields, {"client_id": "override"})

    @patch.dict(os.environ, {}, clear=True)
    def test_json_registration_is_ignored(self):
        with TemporaryDirectory() as folder, patch("logit.auth.registration.project_root", return_value=Path(folder)):
            Path(folder, "outlook-credentials.json").write_text('{"client_id":"22222222-2222-2222-2222-222222222222"}')
            with self.assertRaisesRegex(SourceError, "LOGIT_OUTLOOK_CLIENT_ID.*logit auth login outlook --ics"):
                oauth_config("outlook")

    @patch.dict("os.environ", {"OUTLOOK_ICS_URL": ""})
    @patch("logit.providers.calendars.access", return_value="test")
    @patch("logit.providers.calendars.request")
    def test_meeting_titles_and_time(self, request, access):
        zone = ZoneInfo("America/Los_Angeles")
        window = Window.ending(date(2026, 12, 23), 1, zone)
        meeting = dict(
            id="1",
            subject="Sprint review",
            sensitivity="normal",
            start={"dateTime": "2026-12-23T18:00:00.0000000", "timeZone": "UTC"},
            end={"dateTime": "2026-12-23T18:30:00.0000000", "timeZone": "UTC"},
            isCancelled=False,
            isAllDay=False,
        )
        request.return_value = {
            "value": [
                meeting,
                dict(meeting, id="2", sensitivity="confidential"),
                dict(meeting, id="3", isCancelled=True),
                dict(meeting, id="4", isAllDay=True),
            ]
        }
        provider = OutlookProvider(Query(window, Path.cwd(), frozenset(), {}))
        events = list(provider.activities(window, {}))
        self.assertEqual([e.title for e in events], ["Sprint review", "Busy"])
        self.assertEqual(events[0].at.astimezone(zone).hour, 10)
        self.assertEqual(request.call_args.kwargs["params"]["startDateTime"], "2026-12-23T08:00:00+00:00")
