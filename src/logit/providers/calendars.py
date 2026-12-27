from datetime import UTC, datetime

from logit.auth.oauth import access
from logit.domain import Activity, ActivityType
from logit.network import SourceError, request


def instant(value):
    """Normalize a calendar timestamp to UTC, treating offset-free Graph values as UTC."""
    dt = datetime.fromisoformat(value)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def collect(window, source, config, events):
    """Authorize once and read the configured calendars, defaulting to the primary calendar."""
    auth = "Bearer " + access(source)
    calendars = config.get("calendars", ["primary"])
    if not isinstance(calendars, list) or not calendars:
        raise SourceError("Provide a list of calendar IDs")
    for calendar in calendars:
        yield from meetings(window, source, config, calendar, events(window, calendar, auth, request))


def meetings(window, source, config, calendar, entries):
    """Filter by overlap and redact meeting titles before building shared activity objects."""
    for native, uid, start, end, title, private, tentative in entries:
        at, until = instant(start), instant(end)
        if until <= window.start or at >= window.end:
            continue
        private = private or config.get("hide_titles", False)
        label = "Busy" if private else title or "Untitled"
        if tentative:
            label += " (tentative)"
        yield Activity(
            source,
            f"{calendar}/{native}",
            at,
            label,
            "Scheduled meetings",
            end=until,
            uid=uid or "",
            private=private,
            kind=ActivityType.MEETING,
        )
