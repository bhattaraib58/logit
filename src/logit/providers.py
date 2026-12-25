"""Built-in providers and bounded, deterministic collection for reports and diagnostics."""
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .credentials import vault
from .domain import Result, Window
from .network import SourceError
from .sources import calendars, git, ics, jira


@dataclass(frozen=True)
class Query:
    window: Window
    path: Path
    aliases: frozenset[str]
    settings: dict


class Provider(Protocol):
    def configured(self) -> bool: ...
    def fetch(self, query: Query) -> Result: ...


class Git:
    def configured(self):
        return True

    def fetch(self, query):
        return git.collect(query.window, query.path, query.aliases)


@dataclass(frozen=True)
class Account:
    name: str

    def configured(self):
        return bool(os.getenv(f"LOGIT_{self.name.upper()}_TOKEN") or vault("get", self.name))

    def activities(self, window, options):
        raise NotImplementedError

    def fetch(self, query):
        result = Result()
        seen = set()
        try:
            for item in self.activities(query.window, query.settings.get(self.name, {})):
                if item.id not in seen:
                    result.items.append(item)
                    seen.add(item.id)
        except SourceError as exc:
            result.errors.append(str(exc))
        except (KeyError, TypeError, AttributeError, ValueError, OSError, OverflowError):
            result.errors.append("Invalid account configuration or unexpected API response")
        return result


class Calendar(Account):
    def configured(self):
        if self.name == "outlook" and ics.subscription():
            return True
        return super().configured()

    def activities(self, window, options):
        return calendars.collect(window, self.name, options)


class Jira(Account):
    def activities(self, window, options):
        return jira.collect(window, options)


REGISTRY: dict[str, Provider] = {
    "git": Git(),
    "google": Calendar("google"),
    "outlook": Calendar("outlook"),
    "jira": Jira("jira"),
}
CONNECTED = tuple(name for name in REGISTRY if name != "git")


def names(value):
    selected = tuple(dict.fromkeys(s.strip() for s in value.split(",")))
    if any(s not in REGISTRY for s in selected):
        raise ValueError("Choose from " + ", ".join(REGISTRY))
    return selected


def discover(requested=None):
    """Probe credentials locally before launching any network operations."""
    ready, warnings = [], {}
    for name in requested if requested is not None else REGISTRY:
        try:
            if REGISTRY[name].configured():
                ready.append(name)
        except SourceError as exc:
            warnings[name] = str(exc)
        except (OSError, UnicodeError):
            warnings[name] = "Cannot read local settings"
    return ready, warnings


def _fetch(provider, query):
    try:
        return provider.fetch(query)
    except SourceError as exc:
        return Result(errors=[str(exc)])
    except Exception:
        # Third-party exceptions can include private URLs or response data.
        return Result(errors=["Unexpected provider failure. Check settings and retry."])


def collect(sources, query):
    """One job per source. Preserve requested order regardless of completion time."""
    providers = {name: REGISTRY[name] for name in sources}
    if len(providers) <= 1:
        return {name: _fetch(provider, query) for name, provider in providers.items()}
    with ThreadPoolExecutor(max_workers=min(len(providers), 4), thread_name_prefix="logit") as pool:
        jobs = {name: pool.submit(_fetch, provider, query) for name, provider in providers.items()}
        return {name: job.result() for name, job in jobs.items()}
