import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from logit.domain import Window
from logit.network import SourceError
from logit.providers.base import Query
from logit.providers.outlook import OutlookProvider, ics

FEED = r"""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VTIMEZONE
TZID:Pacific Standard Time
BEGIN:STANDARD
DTSTART:16011104T020000
TZOFFSETFROM:-0700
TZOFFSETTO:-0800
RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU
END:STANDARD
BEGIN:DAYLIGHT
DTSTART:16010311T020000
TZOFFSETFROM:-0800
TZOFFSETTO:-0700
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU
END:DAYLIGHT
END:VTIMEZONE
BEGIN:VEVENT
UID:weekly
DTSTART;TZID=Pacific Standard Time:20260302T100000
DTEND;TZID=Pacific Standard Time:20260302T103000
RRULE:FREQ=WEEKLY;COUNT=4
EXDATE;TZID=Pacific Standard Time:20260316T100000
SUMMARY:Standup\, engin
 eering
BEGIN:VALARM
SUMMARY:Reminder
END:VALARM
END:VEVENT
BEGIN:VEVENT
UID:weekly
RECURRENCE-ID:20260323T170000Z
DTSTART:20260323T180000Z
DURATION:PT30M
SUMMARY:Hidden title
CLASS:PRIVATE
END:VEVENT
BEGIN:VEVENT
UID:holiday
DTSTART;VALUE=DATE:20260303
END:VEVENT
BEGIN:VEVENT
UID:dropped
DTSTART:20260304T123000Z
STATUS:CANCELLED
END:VEVENT
END:VCALENDAR"""


class Subscription(unittest.TestCase):
    @patch.dict("os.environ", {"OUTLOOK_ICS_URL": "https://outlook.live.com/example.ics"})
    @patch("logit.providers.calendars.access", side_effect=AssertionError)
    @patch("logit.providers.outlook.ics.download", return_value=FEED.replace("\n", "\r\n"))
    def test_ics_overrides_graph(self, download, access):
        window = Window.ending(date(2026, 3, 31), 31, ZoneInfo("America/Los_Angeles"))
        provider = OutlookProvider(Query(window, Path.cwd(), frozenset(), {}))
        events = list(provider.activities(window, {}))
        self.assertEqual([e.at.strftime("%d %H:%M") for e in events], ["02 18:00", "09 17:00", "23 18:00"])
        self.assertEqual([e.title for e in events], ["Standup, engineering"] * 2 + ["Busy"])
        self.assertNotIn("Hidden title", repr(events))

    @patch.dict("os.environ", {}, clear=True)
    def test_dotenv(self):
        with TemporaryDirectory() as folder, patch("logit.auth.registration.project_root", return_value=Path(folder)):
            self.assertEqual(ics.subscription(include_saved=False), "")
            Path(folder, ".env").write_text('# comment\nOUTLOOK_ICS_URL="https://outlook.live.com/test"\n')
            self.assertEqual(ics.subscription(), "https://outlook.live.com/test")

    def test_bad_url(self):
        with self.assertRaises(SourceError) as error:
            ics.download("https://outlook.live.com.example.org/secret")
        self.assertNotIn("secret", str(error.exception))


def test_calendar_pagination_rejects_repeated_cursors():
    import pytest

    from logit.providers.google.provider import google_events
    from logit.providers.outlook.provider import outlook_events

    window = Window.ending(date(2026, 3, 31), 1, ZoneInfo("UTC"))
    for events, page in (
        (google_events, {"nextPageToken": "again"}),
        (outlook_events, {"value": [], "@odata.nextLink": "https://graph.microsoft.com/again"}),
    ):
        with patch("logit.network.request", side_effect=[page, page, AssertionError]) as request:
            with pytest.raises(SourceError, match="Repeated"):
                list(events(window, "primary", "mock", request))
