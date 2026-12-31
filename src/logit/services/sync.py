"""Bounded concurrency with stable ordering and source-local failures."""

import asyncio
import sqlite3
from collections.abc import Awaitable, Callable, Sequence
from time import perf_counter

from logit.domain import HealthStatus, SyncResult
from logit.network import SourceError
from logit.providers.base import Query
from logit.providers.registry import REGISTRY
from logit.services import history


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


async def _parallel[T](
    sources: Sequence[str], operation: Callable[[str], Awaitable[T]], failure: Callable[[str], T]
) -> dict[str, T]:
    """Run each source once, isolating failures and preserving request order."""
    limit = asyncio.Semaphore(4)

    async def execute(name: str) -> T:
        async with limit:
            try:
                return await operation(name)
            except SourceError as exc:
                return failure(str(exc))
            except Exception:
                # Arbitrary exception messages may contain credentials or private URLs.
                return failure("Unexpected provider failure. Check settings and retry.")

    names = tuple(dict.fromkeys(sources))
    results = await asyncio.gather(*(execute(name) for name in names))
    return dict(zip(names, results, strict=True))


async def diagnose(sources: Sequence[str], query: Query) -> dict[str, HealthStatus]:
    """Check provider health without consulting the activity cache."""
    return await _parallel(
        sources, lambda name: REGISTRY[name](query).health_check(), lambda error: HealthStatus(False, error)
    )


async def collect(sources: Sequence[str], query: Query, *, mode: str = "live") -> dict[str, SyncResult]:
    """Collect live or saved activity and include queue time in source timings."""
    scopes, errors = history.plan(query, sources, mode)
    started = perf_counter()

    def failed(message: str) -> SyncResult:
        return SyncResult(errors=[message], elapsed=perf_counter() - started)

    async def fetch(name: str) -> SyncResult:
        if name in errors:
            return failed(errors[name])
        provider = REGISTRY[name](query)
        if name in scopes:
            result = await history.read(provider, query, mode=mode, key=scopes[name])
        else:
            result = await provider.fetch(query.window)
        result.elapsed = perf_counter() - started
        return result

    return await _parallel(sources, fetch, failed)
