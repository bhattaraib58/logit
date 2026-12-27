"""Bounded concurrency with stable ordering and source-local failures."""

import asyncio
import sqlite3
from collections.abc import Mapping, Sequence
from time import perf_counter
from typing import Literal, overload

from logit.domain import HealthStatus, SyncResult
from logit.network import SourceError
from logit.providers.base import Query
from logit.providers.registry import REGISTRY
from logit.services import history
from logit.storage import snapshots


async def discover(query: Query, requested: Sequence[str] | None = None) -> tuple[list[str], dict[str, str]]:
    """Check local configuration in registry order and isolate unreadable accounts."""
    ready, warnings = [], {}
    for name in requested if requested is not None else REGISTRY:
        try:
            if await REGISTRY[name](query).is_configured():
                ready.append(name)
        except SourceError as exc:
            warnings[name] = str(exc)
        except sqlite3.Error:
            warnings[name] = "Cannot read local database"
        except (OSError, UnicodeError):
            warnings[name] = "Cannot read local settings"
        except Exception:
            warnings[name] = "Unexpected account check failure. Check settings and retry."
    return ready, warnings


@overload
async def run(sources: Sequence[str], query: Query, *, diagnose: Literal[True]) -> dict[str, HealthStatus]: ...


@overload
async def run(
    sources: Sequence[str],
    query: Query,
    *,
    diagnose: Literal[False] = False,
    cursors: Mapping[str, str] | None = None,
    mode: str = "live",
) -> dict[str, SyncResult]: ...


async def run(
    sources: Sequence[str],
    query: Query,
    *,
    diagnose: bool = False,
    cursors: Mapping[str, str] | None = None,
    mode: str = "live",
) -> Mapping[str, HealthStatus | SyncResult]:
    """Fetch or diagnose sources concurrently and return results in request order."""
    limit = asyncio.Semaphore(4)
    saved, errors = history.available(query, sources) if mode in ("auto", "refresh") else ({}, {})

    async def execute(name: str) -> HealthStatus | SyncResult:
        """Isolate one provider failure so the other providers can finish."""
        async with limit:
            try:
                if name in errors:
                    return SyncResult(errors=[errors[name]])
                provider = REGISTRY[name](query)
                if diagnose:
                    return await provider.health_check()
                if name != "local" and (name in saved or mode in ("offline", "sync", "full")):
                    key = saved.get(name) or snapshots.scope(name, query)
                    return await history.read(provider, query, mode=mode, key=key)
                return await provider.fetch(query.window, (cursors or {}).get(name))
            except SourceError as exc:
                message = str(exc)
            except Exception:
                # HTTP exceptions can contain private calendar links.
                message = "Unexpected provider failure. Check settings and retry."
            return HealthStatus(False, message) if diagnose else SyncResult(errors=[message])

    async def timed(name: str) -> HealthStatus | SyncResult:
        """Measure collection including time waiting for the concurrency limit."""
        started = perf_counter()
        result = await execute(name)
        if isinstance(result, SyncResult):
            result.elapsed = perf_counter() - started
        return result

    names = tuple(dict.fromkeys(sources))
    results = await asyncio.gather(*(timed(name) for name in names))
    return dict(zip(names, results, strict=True))
