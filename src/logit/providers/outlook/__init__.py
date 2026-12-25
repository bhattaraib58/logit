from urllib.parse import quote, urlsplit

from logit.network import SourceError


def outlook_events(window, calendar, auth, request):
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
