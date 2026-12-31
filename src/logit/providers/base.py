"""Async contract for both native async and blocking activity sources."""

import asyncio
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import ClassVar, Protocol

from logit.domain import DateRange, HealthStatus, SyncResult


@dataclass(frozen=True)
class Query:
    """Describe the requested dates, Git identity, provider settings and retention floor."""

    window: DateRange
    path: Path
    aliases: frozenset[str]
    settings: dict = field(repr=False)
    cutoff: date | None = None


class ActivityProvider(Protocol):
    """Contract for locally discoverable sources that fetch normalized activity."""

    @property
    def name(self) -> str:
        """Identify the provider in reports and saved snapshots."""
        ...

    async def is_configured(self) -> bool:
        """Check local prerequisites without contacting the remote service."""
        ...

    async def health_check(self) -> HealthStatus:
        """Check access and return a safe diagnostic without activity titles."""
        ...

    async def fetch(self, window: DateRange, cursor: str | None = None) -> SyncResult:
        """Read one date window and report partial failures alongside successful activity."""
        ...


@dataclass(frozen=True)
class BlockingProvider:
    """Keep Git, Keychain and paginated HTTP calls off the event loop."""

    name: ClassVar[str]
    query: Query

    def configured(self) -> bool:
        """Inspect local settings in the provider's worker thread."""
        raise NotImplementedError

    def read(self, window: DateRange) -> SyncResult:
        """Perform the blocking provider read for this window."""
        raise NotImplementedError

    async def is_configured(self) -> bool:
        """Check local prerequisites without contacting the remote service."""
        return await asyncio.to_thread(self.configured)

    async def health_check(self) -> HealthStatus:
        """Check access and return a safe diagnostic without activity titles."""
        result = await self.fetch(self.query.window)
        return HealthStatus(
            not result.errors, result.errors[0] if result.errors else f"Connected · {len(result.items)} items today"
        )

    async def fetch(self, window: DateRange, cursor: str | None = None) -> SyncResult:
        """Read one date window and report partial failures alongside successful activity."""
        if cursor is not None:
            return SyncResult(errors=["This provider only supports complete date windows"])
        return await asyncio.to_thread(self.read, window)
