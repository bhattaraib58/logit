from datetime import UTC, datetime
from urllib.parse import quote, urlsplit

from ..domain import Activity, ActivityType
from ..network import SourceError, request
from ..oauth import access


def google_events(window, calendar, auth):
    url = f"https://www.googleapis.com/calendar/v3/calendars/{quote(calendar, safe='')}/events"
    params = dict(timeMin=window.start.isoformat(), timeMax=window.end.isoformat(),
                  singleEvents="true", fields="nextPageToken,items(id,iCalUID,status,visibility,summary,start,end,attendees(self,responseStatus))")
    while True:
        page = request(url, auth=auth, params=params)
        for event in page.get("items", []):
            if event["status"] == "cancelled" or "dateTime" not in event["start"]:
                continue
            reply = next((a.get("responseStatus") for a in event.get("attendees", []) if a.get("self")), None)
            if reply == "declined":
                continue
            yield (event["id"], event.get("iCalUID"), event["start"]["dateTime"], event["end"]["dateTime"],
                   event.get("summary"), event.get("visibility", "default") not in ("public", "default"),
                   reply == "tentative" or event["status"] == "tentative")
        if not page.get("nextPageToken"):
            break
        params["pageToken"] = page["nextPageToken"]


def outlook_events(window, calendar, auth):
    prefix = "" if calendar == "primary" else f"calendars/{quote(calendar, safe='')}/"
    url = f"https://graph.microsoft.com/v1.0/me/{prefix}calendarView"
    params = {"startDateTime": window.start.isoformat(), "endDateTime": window.end.isoformat(),
              "$select": "id,iCalUId,start,end,subject,sensitivity,isCancelled,isAllDay,responseStatus,showAs"}
    while url:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != "graph.microsoft.com":
            raise SourceError("Invalid Graph pagination URL")
        page = request(url, auth=auth, params=params)
        for event in page["value"]:
            reply = event.get("responseStatus", {}).get("response")
            if event["isCancelled"] or event["isAllDay"] or reply == "declined":
                continue
            # Graph returns UTC unless an alternate response time zone is requested.
            yield (event["id"], event.get("iCalUId"), event["start"]["dateTime"], event["end"]["dateTime"],
                   event.get("subject"), event.get("sensitivity") != "normal",
                   reply == "tentativelyAccepted" or event.get("showAs") == "tentative")
        url = page.get("@odata.nextLink")
        params = None


def instant(value):
    dt = datetime.fromisoformat(value)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def collect(window, source, config):
    if source == "outlook":
        from . import ics
        url = ics.subscription()
        if url:
            yield from meetings(window, source, config, "ics", ics.parse(ics.download(url), window))
            return
    auth = "Bearer " + access(source)
    events = google_events if source == "google" else outlook_events
    calendars = config.get("calendars", ["primary"])
    if not isinstance(calendars, list) or not calendars:
        raise SourceError("Provide a list of calendar IDs")
    for calendar in calendars:
        yield from meetings(window, source, config, calendar, events(window, calendar, auth))


def meetings(window, source, config, calendar, entries):
    for native, uid, start, end, title, private, tentative in entries:
        at, until = instant(start), instant(end)
        if until <= window.start or at >= window.end:
            continue
        private = private or config.get("hide_titles", False)
        label = "Busy" if private else title or "Untitled"
        if tentative:
            label += " (tentative)"
        yield Activity(source, f"{calendar}/{native}", at, label, "Scheduled meetings",
                       end=until, uid=uid or "", private=private, kind=ActivityType.MEETING)
