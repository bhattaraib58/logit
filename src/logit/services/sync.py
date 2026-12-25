"""Bounded concurrency with stable ordering and source-local failures."""
import asyncio

from logit.domain import HealthStatus, SyncResult
from logit.network import SourceError
from logit.providers.registry import REGISTRY


async def discover(query, requested=None):
    ready, warnings = [], {}
    for name in requested if requested is not None else REGISTRY:
        try:
            if await REGISTRY[name](query).is_configured():
                ready.append(name)
        except SourceError as exc:
            warnings[name] = str(exc)
        except (OSError, UnicodeError):
            warnings[name] = "Cannot read local settings"
    return ready, warnings


async def run(sources, query, *, diagnose=False, cursors=None):
    limit = asyncio.Semaphore(4)

    async def execute(name):
        async with limit:
            try:
                provider = REGISTRY[name](query)
                if diagnose:
                    return await provider.health_check()
                return await provider.fetch(query.window, (cursors or {}).get(name))
            except SourceError as exc:
                message = str(exc)
            except Exception:
                # HTTP exceptions can contain private calendar links.
                message = "Unexpected provider failure. Check settings and retry."
            return HealthStatus(False, message) if diagnose else SyncResult(errors=[message])

    names = tuple(dict.fromkeys(sources))
    results = await asyncio.gather(*(execute(name) for name in names))
    return dict(zip(names, results, strict=True))
