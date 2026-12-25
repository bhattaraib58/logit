from datetime import UTC, datetime
from logit.providers.google import google_events
from logit.providers.outlook import outlook_events

from logit.domain import Activity, ActivityType
from logit.network import SourceError, request
from logit.auth.oauth import access


def instant(value):
    dt = datetime.fromisoformat(value)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def collect(window, source, config):
    if source == "outlook":
        from logit.providers.outlook import ics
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
        yield from meetings(window, source, config, calendar, events(window, calendar, auth, request))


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
