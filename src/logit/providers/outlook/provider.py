import asyncio
from urllib.parse import quote, urlsplit

from logit.domain import HealthStatus
from logit.network import SourceError
from logit.providers import calendars
from logit.providers.account import AccountProvider
from logit.providers.outlook import ics, recurrence


class OutlookProvider(AccountProvider):
    """Read Outlook through a published calendar subscription or Microsoft Graph."""

    name = "outlook"

    def configured(self):
        """Check for a subscription before looking up Graph credentials."""
        return bool(ics.subscription()) or super().configured()

    async def health_check(self):
        """Verify calendar access and identify an active subscription in diagnostics."""
        feed = await asyncio.to_thread(ics.subscription)
        status = await super().health_check()
        return HealthStatus(True, "ICS subscription active") if feed and status.ok else status

    def activities(self, window, options):
        """Prefer a configured ICS feed over Graph for the same account."""
        url = ics.subscription()
        if url:
            entries = recurrence.parse(ics.download(url), window)
            return calendars.meetings(window, self.name, options, "ics", entries)
        return calendars.collect(window, self.name, options, outlook_events)


def outlook_events(window, calendar, auth, request):
    """Follow Graph calendar-view pages and yield timed, non-declined occurrences."""
    prefix = "" if calendar == "primary" else f"calendars/{quote(calendar, safe='')}/"
    url = f"https://graph.microsoft.com/v1.0/me/{prefix}calendarView"
    params = {
        "startDateTime": window.start.isoformat(),
        "endDateTime": window.end.isoformat(),
        "$select": "id,iCalUId,start,end,subject,sensitivity,isCancelled,isAllDay,responseStatus,showAs",
    }
    seen = set()
    while url:
        if url in seen:
            raise SourceError("Repeated Graph calendar page")
        seen.add(url)
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != "graph.microsoft.com":
            raise SourceError("Invalid Graph pagination URL")
        page = request(url, auth=auth, params=params)
        for event in page["value"]:
            reply = event.get("responseStatus", {}).get("response")
            if event["isCancelled"] or event["isAllDay"] or reply == "declined":
                continue
            # Graph returns UTC unless an alternate response time zone is requested.
            yield calendars.CalendarEvent(
                event["id"],
                event.get("iCalUId"),
                calendars.instant(event["start"]["dateTime"]),
                calendars.instant(event["end"]["dateTime"]),
                event.get("subject"),
                private=event.get("sensitivity") != "normal",
                tentative=reply == "tentativelyAccepted" or event.get("showAs") == "tentative",
            )
        url = page.get("@odata.nextLink")
        params = None
