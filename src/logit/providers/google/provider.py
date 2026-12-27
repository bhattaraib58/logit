from urllib.parse import quote

from logit.network import SourceError
from logit.providers import calendars
from logit.providers.account import AccountProvider


class GoogleProvider(AccountProvider):
    """Retrieve timed Google Calendar events for the active profile."""

    name = "google"

    def activities(self, window, options):
        """Normalize Google events using the shared calendar privacy policy."""
        return calendars.collect(window, self.name, options, google_events)


def google_events(window, calendar, auth, request):
    """Page through expanded instances, skipping cancelled, all-day and declined events."""
    url = f"https://www.googleapis.com/calendar/v3/calendars/{quote(calendar, safe='')}/events"
    params = dict(
        timeMin=window.start.isoformat(),
        timeMax=window.end.isoformat(),
        singleEvents="true",
        fields="nextPageToken,items(id,iCalUID,status,visibility,summary,start,end,attendees(self,responseStatus))",
    )
    seen = set()
    while True:
        page = request(url, auth=auth, params=params)
        for event in page.get("items", []):
            if event["status"] == "cancelled" or "dateTime" not in event["start"]:
                continue
            reply = next((a.get("responseStatus") for a in event.get("attendees", []) if a.get("self")), None)
            if reply == "declined":
                continue
            yield calendars.CalendarEvent(
                event["id"],
                event.get("iCalUID"),
                calendars.instant(event["start"]["dateTime"]),
                calendars.instant(event["end"]["dateTime"]),
                event.get("summary"),
                private=event.get("visibility", "default") not in ("public", "default"),
                tentative=reply == "tentative" or event["status"] == "tentative",
            )
        if not page.get("nextPageToken"):
            break
        token = page["nextPageToken"]
        if token in seen:
            raise SourceError("Repeated Google Calendar page")
        seen.add(token)
        params["pageToken"] = token
