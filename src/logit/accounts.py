import os

from .credentials import vault
from .domain import Result
from .network import SourceError


CONNECTED = ("google", "outlook", "jira")


def discover(requested=CONNECTED):
    """Select configured sources locally. Collection verifies access and refreshes tokens."""
    from .sources.ics import subscription

    sources = ["git"]
    warnings = []
    for source in CONNECTED:
        if source not in requested:
            continue
        if source == "outlook":
            try:
                if subscription():
                    sources.append(source)
                    continue
            except (OSError, UnicodeError, SourceError):
                warnings.append("Cannot read Outlook subscription settings")
        try:
            if os.getenv(f"LOGIT_{source.upper()}_TOKEN") or vault("get", source):
                sources.append(source)
        except SourceError as exc:
            warnings.append(f"{source}: {exc}")
    return sources, warnings


def collect(source, window, config):
    result = Result()
    try:
        if source == "jira":
            from .sources import jira
            items = jira.collect(window, config.get(source, {}))
        else:
            from .sources import calendars
            items = calendars.collect(window, source, config.get(source, {}))
        seen = set()
        for item in items:
            if item.id not in seen:
                result.items.append(item)
                seen.add(item.id)
    except SourceError as exc:
        result.errors.append(str(exc))
    except (KeyError, TypeError, AttributeError, ValueError, OSError, OverflowError):
        result.errors.append("Invalid account configuration or unexpected API response")
    return result
