"""Async contract for both native async and blocking activity sources."""
import asyncio
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import ClassVar, Protocol

from logit.domain import DateRange, HealthStatus, SyncResult


@dataclass(frozen=True)
class Query:
    window: DateRange
    path: Path
    aliases: frozenset[str]
    settings: dict
    cutoff: date | None = None


class ActivityProvider(Protocol):
    name: str

    async def is_configured(self) -> bool: ...
    async def health_check(self) -> HealthStatus: ...
    async def fetch(self, window: DateRange, cursor: str | None = None) -> SyncResult: ...


@dataclass(frozen=True)
class BlockingProvider:
    """Keep Git, Keychain and paginated HTTP calls off the event loop."""
    name: ClassVar[str]
    query: Query

    def configured(self) -> bool:
        raise NotImplementedError

    def read(self, window: DateRange) -> SyncResult:
        raise NotImplementedError

    async def is_configured(self) -> bool:
        return await asyncio.to_thread(self.configured)

    async def health_check(self) -> HealthStatus:
        result = await self.fetch(self.query.window)
        return HealthStatus(not result.errors, result.errors[0] if result.errors else
                            f"Connected · {len(result.items)} items today")

    async def fetch(self, window: DateRange, cursor: str | None = None) -> SyncResult:
        if cursor is not None:
            return SyncResult(errors=["This provider only supports complete date windows"])
        return await asyncio.to_thread(self.read, window)
