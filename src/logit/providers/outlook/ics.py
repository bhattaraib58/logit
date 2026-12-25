"""Read a published Outlook calendar without storing the feed on disk."""
import os
import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from io import StringIO
import httpx
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.rrule import rrulestr
from dateutil.tz import tzical

from logit import profiles
from logit.auth.credentials import backend, vault
from logit.network import session, SourceError
from logit.auth.oauth import project_root


def subscription(*, include_saved=True):
    if "OUTLOOK_ICS_URL" in os.environ:
        return os.environ["OUTLOOK_ICS_URL"].strip()
    if backend() == "env":
        return ""
    path = project_root() / ".env"
    if not profiles.name() and path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "OUTLOOK_ICS_URL":
                return value.strip().strip("\"'")
    if include_saved and not os.getenv("LOGIT_OUTLOOK_TOKEN"):
        return vault("get", "outlook_ics") or ""
    return ""


def download(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc.lower() not in {
        "outlook.live.com", "outlook.office.com", "outlook.office365.com"
    }:
        raise SourceError("Use an HTTPS Outlook calendar subscription URL")
    limit = 16 * 1024 * 1024
    try:
        with session() as client, client.stream("GET", url, headers={"Accept": "text/calendar"}, timeout=20) as response:
            if not response.is_success:
                raise SourceError(f"Outlook feed returned HTTP {response.status_code}. Check the published ICS link.")
            raw = bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                raw.extend(chunk)
                if len(raw) > limit:
                    raise SourceError("Outlook feed exceeds 16 MiB")
        return raw.decode("utf-8-sig")
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError):
        raise SourceError("Could not download the Outlook ICS feed. Check connectivity and the link.") from None


def properties(block):
    fields = defaultdict(list)
    for line in re.sub(r"(?ms)^BEGIN:VALARM.*?^END:VALARM", "", block).splitlines():
        head, _, value = line.partition(":")
        name = head.split(";")[0].upper()
        fields[name].append((head, value))
    return fields


def value(fields, key, default=""):
    return fields.get(key, [("", default)])[0][1]


def parse(text, window):
    text = re.sub(r"\r?\n[ \t]", "", text).replace("\r\n", "\n").strip()
    if not text.startswith("BEGIN:VCALENDAR") or not text.endswith("END:VCALENDAR"):
        raise SourceError("Expected an Outlook ICS calendar. Check that the link is ICS, not HTML.")
    zones = {}
    for block in re.findall(r"(?ms)^BEGIN:VTIMEZONE\n.*?^END:VTIMEZONE", text):
        name = value(properties(block), "TZID")
        zones[name] = block

    def timestamp(pair):
        head, raw = pair
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo:
            return dt
        match = re.search(r';TZID="?([^";]+)', head, re.I)
        zone = window.zone
        if match:
            name = match[1]
            try:
                zone = ZoneInfo(name)
            except ZoneInfoNotFoundError:
                if name not in zones:
                    raise SourceError("Missing Outlook time zone definition") from None
                zone = tzical(StringIO(zones[name])).get(name)
        return dt.replace(tzinfo=zone)

    events = [properties(block) for block in re.findall(r"(?ms)^BEGIN:VEVENT\n(.*?)^END:VEVENT", text)]
    overrides = {(value(e, "UID"), timestamp(e["RECURRENCE-ID"][0]).astimezone(UTC))
                 for e in events if "RECURRENCE-ID" in e}
    for event in events:
        if value(event, "STATUS") == "CANCELLED" or value(event, "X-MICROSOFT-CDO-ALLDAYEVENT") == "TRUE":
            continue
        if "T" not in value(event, "DTSTART"):
            continue
        start = timestamp(event["DTSTART"][0])
        if "DTEND" in event:
            duration = timestamp(event["DTEND"][0]) - start
        else:
            match = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value(event, "DURATION"))
            if not match:
                raise SourceError("Missing or unsupported Outlook meeting duration")
            days, hours, minutes, seconds = (int(x or 0) for x in match.groups())
            duration = timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)
        uid = value(event, "UID")
        excluded = {timestamp((head, raw)).astimezone(UTC)
                    for head, values in event["EXDATE"] for raw in values.split(",")}
        starts = [start]
        if "RRULE" in event and "RECURRENCE-ID" not in event:
            rule = value(event, "RRULE")
            if not re.search(r"(?:^|;)FREQ=(DAILY|WEEKLY|MONTHLY|YEARLY)(;|$)", rule):
                raise SourceError("Unsupported Outlook recurrence frequency")
            starts = rrulestr(rule, dtstart=start).between(window.start - duration, window.end, inc=True)
        for at in starts:
            instant = at.astimezone(UTC)
            if instant in excluded or ("RECURRENCE-ID" not in event and (uid, instant) in overrides):
                continue
            if instant >= window.end or at + duration <= window.start:
                continue
            title = re.sub(r"\\([nN,;\\])", lambda m: " " if m[1] in "nN" else m[1], value(event, "SUMMARY"))
            private = value(event, "CLASS", "PUBLIC") != "PUBLIC"
            tentative = value(event, "STATUS") == "TENTATIVE" or value(event, "X-MICROSOFT-CDO-BUSYSTATUS") == "TENTATIVE"
            yield (f"{uid}/{instant.isoformat()}", uid, instant.isoformat(),
                   (at + duration).isoformat(), title, private, tentative)
