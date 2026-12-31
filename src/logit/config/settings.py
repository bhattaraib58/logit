"""Load one settings snapshot per invocation. Keep credentials out of settings summaries."""

import os
from dataclasses import dataclass, field
from datetime import tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

from logit import settings_file
from logit.auth import state
from logit.domain.dates import WEEKDAYS
from logit.paths import config as location
from logit.providers.registry import CONNECTED, REGISTRY

__all__ = ["DAYS", "Settings", "add_repositories", "load", "location", "save", "timezone"]

DAYS = tuple(day[:3] for day in WEEKDAYS)


def timezone(name: str) -> tzinfo:
    """Resolve an explicit IANA name or the platform's local time zone."""
    if name and name != "local":
        return ZoneInfo(name)
    if os.getenv("TZ"):
        return ZoneInfo(os.environ["TZ"])
    if os.name == "nt":
        from dateutil.tz import tzlocal

        return tzlocal()
    with open("/etc/localtime", "rb") as local:
        return ZoneInfo.from_file(local)


@dataclass(frozen=True)
class Settings:
    """Validated defaults and provider tables for one profile and invocation."""

    path: Path = field(default_factory=Path.cwd)
    zone: str = "local"
    workdays: tuple[str, ...] = DAYS[:5]
    sources: tuple[str, ...] = ()
    compact: bool = False
    providers: dict = field(default_factory=dict, repr=False)

    persistence: bool = True
    retention_days: int = 0
    emails: tuple[str, ...] = ()

    @property
    def weekdays(self) -> tuple[int, ...]:
        """Translate the saved weekday names to Python's Monday-based numbering."""
        return tuple(DAYS.index(day) for day in self.workdays)


def load() -> Settings:
    """Validate defaults and retain provider-specific sections for the receiving integrations."""
    data = {k: v for k, v in settings_file.read().items() if v != {}}
    for source in CONNECTED:
        state.validate(source, data.get(source, {}))
    links = data.get("associations", {})
    if not isinstance(links, dict) or not all(isinstance(v, str) and v.strip() for v in links.values()):
        raise ValueError("Associations must map source:id strings to work item keys")
    defaults = data.pop("defaults", {})
    if not isinstance(defaults, dict):
        raise ValueError("Expected a [defaults] table")
    persist = defaults.get("persistence", True)
    retention = defaults.get("retention_days", 0)
    if not isinstance(persist, bool) or type(retention) is not int or not 0 <= retention <= 36500:
        raise ValueError("Use true/false for persistence and 0–36500 for retention_days")
    emails = defaults.get("emails", [])
    if not isinstance(emails, list) or any(not isinstance(e, str) or "@" not in e for e in emails):
        raise ValueError("Expected a list of Git author emails")
    root = defaults.get("path", ".")
    zone = defaults.get("zone", "local")
    compact = defaults.get("compact", False)
    days = defaults.get("workdays", list(DAYS[:5]))
    sources = defaults.get("sources", [])
    if not isinstance(root, str) or not isinstance(zone, str) or not isinstance(compact, bool):
        raise ValueError("Check path, zone and compact settings")
    if not isinstance(days, list) or not days or any(day not in DAYS for day in days):
        raise ValueError("Select at least one workday from mon through sun")
    if not isinstance(sources, list) or any(not isinstance(s, str) or s not in REGISTRY for s in sources):
        raise ValueError("Unknown default sources")
    return Settings(
        path=Path(root).expanduser(),
        zone=zone,
        workdays=tuple(days),
        sources=tuple(dict.fromkeys(sources)),
        compact=compact,
        providers=data,
        persistence=persist,
        retention_days=retention,
        emails=tuple(email.strip().casefold() for email in emails),
    )


def save(settings: Settings) -> None:
    """Update defaults while preserving provider tables and comments."""
    values = dict(
        path=str(settings.path),
        zone=settings.zone,
        workdays=list(settings.workdays),
        sources=list(settings.sources),
        compact=settings.compact,
        persistence=settings.persistence,
        retention_days=settings.retention_days,
        emails=list(settings.emails),
    )
    settings_file.update("defaults", values)


def add_repositories(source, names):
    """Save the selected projects alongside the account token."""
    if source not in ("github", "gitlab"):
        raise ValueError("Expected github or gitlab")
    settings_file.update(source, {"repositories": names})
