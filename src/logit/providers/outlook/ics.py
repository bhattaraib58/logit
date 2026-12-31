"""Read a published Outlook calendar without storing the feed on disk."""

from urllib.parse import urlsplit

import httpx

from logit.auth.credentials import vault
from logit.network import SourceError, session


def subscription():
    """Read the active profile's private calendar URL."""
    return vault("get", "outlook_ics") or ""


def download(url):
    """Read a size-limited Outlook feed without disclosing its private URL in errors."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc.lower() not in {
        "outlook.live.com",
        "outlook.office.com",
        "outlook.office365.com",
    }:
        raise SourceError("Use an HTTPS Outlook calendar subscription URL")
    limit = 16 * 1024 * 1024
    try:
        with (
            session() as client,
            client.stream("GET", url, headers={"Accept": "text/calendar"}, timeout=20) as response,
        ):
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
