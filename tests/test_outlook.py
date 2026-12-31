import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from logit.auth.registration import oauth_config
from logit.domain import DateRange
from logit.network import SourceError
from logit.providers.base import Query
from logit.providers.outlook import OutlookProvider


class Outlook(unittest.TestCase):
    def test_desktop_registration(self):
        app = "example"
        for value in ("common", "consumers", "organizations", "11111111-1111-1111-1111-111111111111"):
            login, token, scope, fields = oauth_config("outlook", {"client_id": app, "tenant_id": value})
            self.assertIn(f"/{value}/oauth2/v2.0/authorize", login)
            self.assertIn(f"/{value}/oauth2/v2.0/token", token)
            self.assertIn("Calendars.ReadBasic", scope)
            self.assertEqual(fields, {"client_id": app})
        with self.assertRaises(SourceError):
            oauth_config("outlook", {"client_id": app, "tenant_id": "invalid/path"})
        self.assertIn("/common/", oauth_config("outlook", {"client_id": app})[0])
        with self.assertRaisesRegex(SourceError, "outlook.client_id"):
            oauth_config("outlook", {})

    @patch("logit.providers.calendars.access", return_value="test")
    @patch("logit.providers.calendars.request")
    def test_meeting_titles_and_time(self, request, access):
        zone = ZoneInfo("America/Los_Angeles")
        window = DateRange.ending(date(2026, 12, 23), 1, zone)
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
