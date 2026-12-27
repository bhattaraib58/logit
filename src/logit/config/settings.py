"""Load one settings snapshot per invocation. Never put secrets in the wizard block."""

import json
import os
import tomllib
from dataclasses import dataclass, field
from datetime import tzinfo
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

from logit.domain.dates import WEEKDAYS
from logit.paths import config as location
from logit.providers.registry import REGISTRY

DAYS = tuple(day[:3] for day in WEEKDAYS)
START = "# >>> logit setup >>>"
END = "# <<< logit setup <<<"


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
    path = location()
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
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
    """Replace the managed defaults block only after verifying other TOML values survive."""
    path = location()
    original = path.read_text(encoding="utf-8") if path.exists() else ""
    before, marker, tail = original.partition(START)
    if marker:
        _, end, after = tail.partition(END)
        if not end:
            raise ValueError("Incomplete setup block. Check the configuration file.")
    else:
        after = ""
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
    block = "\n".join(f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in values.items())
    content = (
        before.rstrip() + ("\n\n" if before.strip() else "") + f"{START}\n[defaults]\n{block}\n{END}" + (after or "\n")
    )
    try:
        parsed = tomllib.loads(content)
    except tomllib.TOMLDecodeError:
        raise ValueError("Cannot merge settings. Check for a manually defined [defaults] table.") from None
    if parsed != {**settings.providers, "defaults": values}:
        raise ValueError("Configuration changed during setup. Retry without editing it.")
    _write(path, content)


def add_repositories(source, names):
    """Add a first code-host section without rewriting hand-edited provider tables."""
    if source not in ("github", "gitlab"):
        raise ValueError("Expected github or gitlab")
    path = location()
    original = path.read_text(encoding="utf-8") if path.exists() else ""
    if source in tomllib.loads(original):
        raise ValueError(f"Edit the existing [{source}] table in {path}")
    content = original.rstrip() + f"\n\n[{source}]\nrepositories = {json.dumps(names)}\n"
    tomllib.loads(content)
    _write(path, content)


def _write(path, content):
    """Write a complete settings file before atomically replacing the original."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as file:
        file.write(content)
    Path(file.name).replace(path)


def save_backend(backend):
    """Change just auth.backend, preserving manually maintained tables and comments."""
    import re

    path = location()
    original = path.read_text(encoding="utf-8") if path.exists() else ""
    expected = tomllib.loads(original)
    if not isinstance(expected.setdefault("auth", {}), dict):
        raise ValueError("Expected an [auth] table")
    expected["auth"]["backend"] = backend
    lines = original.splitlines(keepends=True)
    active = False
    insert = None
    assignment = f'backend = "{backend}"\n'
    for i, line in enumerate(lines):
        if line.lstrip().startswith("["):
            active = bool(re.fullmatch(r"\s*\[auth\]\s*(?:#.*)?", line))
            if active:
                insert = i + 1
        elif active and re.match(r"\s*backend\s*=", line):
            lines[i] = assignment
            break
    else:
        if insert is None:
            lines.append("\n[auth]\n" + assignment)
        else:
            lines.insert(insert, "\n" + assignment)
    content = "".join(lines)
    if tomllib.loads(content) != expected:
        raise ValueError("Edit [auth] backend in the settings file directly")
    _write(path, content)
