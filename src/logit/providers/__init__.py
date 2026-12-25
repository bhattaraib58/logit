import asyncio
import os
from functools import partial
from shutil import which
from typing import Callable

from logit.auth.credentials import vault
from logit.domain import HealthStatus, SyncResult
from logit.storage import database, repositories
from logit.network import SourceError, session
from logit.providers import calendars, git, github, gitlab, jira
from logit.providers.base import ActivityProvider, BlockingProvider, Query
from logit.providers.outlook import ics


class Git(BlockingProvider):
    def configured(self):
        return True

    def read(self, window):
        return git.collect(window, self.query.path, self.query.aliases)

    async def health_check(self):
        return await asyncio.to_thread(self.check_repository)

    def check_repository(self):
        path = self.query.path
        errors = []
        count = sum(1 for _ in git.discover(path, errors)) if path.is_dir() else 0
        if not which("git") or not count or errors:
            return HealthStatus(False, f"Check Git installation and projects directory {path}")
        label = "repository" if count == 1 else "repositories"
        return HealthStatus(True, f"{count} {label} in {path}")


class Local(BlockingProvider):
    def configured(self):
        return database.location().is_file()

    def read(self, window):
        return SyncResult(items=repositories.activities(window))


class Account(BlockingProvider):
    def configured(self):
        return bool(os.getenv(f"LOGIT_{self.name.upper()}_TOKEN") or vault("get", self.name))

    def activities(self, window, options):
        raise NotImplementedError

    def read(self, window):
        result = SyncResult()
        seen = set()
        try:
            with session():
                for item in self.activities(window, self.query.settings.get(self.name, {})):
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


class CodeHost(Account):
    def configured(self):
        return bool(self.query.settings.get(self.name)) and super().configured()

    def activities(self, window, options):
        provider = github if self.name == "github" else gitlab
        return provider.collect(window, options)


class Jira(Account):
    def activities(self, window, options):
        return jira.collect(window, options)


REGISTRY: dict[str, Callable[[Query], ActivityProvider]] = {
    "git": partial(Git, "git"),
    "google": partial(Calendar, "google"),
    "outlook": partial(Calendar, "outlook"),
    "jira": partial(Jira, "jira"),
    "github": partial(CodeHost, "github"),
    "gitlab": partial(CodeHost, "gitlab"),
    "local": partial(Local, "local"),
}
CONNECTED = tuple(name for name in REGISTRY if name not in ("git", "local"))


def names(value):
    selected = tuple(dict.fromkeys(s.strip() for s in value.split(",")))
    if any(s not in REGISTRY for s in selected):
        raise ValueError("Choose from " + ", ".join(REGISTRY))
    return selected
