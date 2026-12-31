"""Incremental date-window sync, independent of provider-specific pagination."""

from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta, tzinfo
from itertools import chain

from logit.domain import Activity, DateRange, SyncResult
from logit.network import SourceError
from logit.providers.base import ActivityProvider, Query
from logit.storage import snapshots

RECENT_TTL = 5 * 60
HISTORY_TTL = 24 * 60 * 60
type Snapshots = dict[date, tuple[int, list[Activity]]]


def ranges(days: Sequence[date], zone: tzinfo) -> Iterator[DateRange]:
    """Coalesce sorted dates so each contiguous gap needs only one fetch."""
    if not days:
        return
    start = previous = days[0]
    for day in days[1:]:
        if day != previous + timedelta(days=1):
            yield DateRange(start, previous, zone)
            start = day
        previous = day
    yield DateRange(start, previous, zone)


def timestamp(stamp: int) -> str:
    """Format a stored Unix timestamp as an ISO 8601 UTC instant."""
    return datetime.fromtimestamp(stamp, UTC).isoformat(timespec="seconds")


def plan(query: Query, sources: Sequence[str], mode: str) -> tuple[dict[str, str], dict[str, str]]:
    """Choose cache keys up front, isolating any source whose scope cannot be verified."""
    if mode == "live":
        return {}, {}
    if mode not in ("auto", "refresh", "offline", "sync", "full"):
        raise ValueError(f"Unknown collection mode: {mode}")
    # Normal reports use history only for profiles that already synced this source.
    saved = snapshots.inventory() if mode in ("auto", "refresh") else None
    candidates = set(sources) - {"local"}
    if saved is not None:
        candidates.intersection_update(name for name, _ in saved)
    scopes, errors = {}, {}
    for name in sorted(candidates):
        try:
            key = snapshots.scope(name, query)
        except (OSError, TypeError, ValueError, SourceError):
            errors[name] = "Cannot verify saved history against local settings"
            continue
        if saved is None or (name, key) in saved:
            scopes[name] = key
    return scopes, errors


def _needs_fetch(source: str, mode: str, day: date, today: date, age: int | None) -> bool:
    """Decide whether an online request needs a fresh copy of one local date."""
    if mode in ("full", "refresh") or age is None or age < 0:
        return True
    if source == "git" and day == today:
        return True
    recent = day >= today - timedelta(days=1)
    if mode == "sync" and recent:
        return True
    return age >= (RECENT_TTL if recent else HISTORY_TTL)


async def _refresh(
    provider: ActivityProvider, span: DateRange, key: str, stamp: int, cutoff: date | None, result: SyncResult
) -> None:
    """Save a complete fetch and keep failed or out-of-retention results in memory only."""
    try:
        fetched = await provider.fetch(span)
    except SourceError as exc:
        result.errors.append(str(exc))
        return
    except Exception:
        # Arbitrary exception text may include an authenticated calendar URL.
        result.errors.append("Provider refresh failed")
        return
    if fetched.errors:
        result.errors.extend(fetched.errors)
        result.items.extend(fetched.items)
        return
    if cutoff and span.first < cutoff:
        result.items.extend(item for item in fetched.items if item.at.astimezone(span.zone).date() < cutoff)
        if span.last < cutoff:
            return
        span = DateRange(cutoff, span.last, span.zone)
    snapshots.store(provider.name, key, span, fetched.items, stamp)
    result.fetched_days += (span.last - span.first).days + 1


def _merge(cached: Snapshots, result: SyncResult) -> None:
    """Combine saved days and live rows, preferring the newest copy of overnight events."""
    result.cached_days = len(cached) - result.fetched_days
    ordered = sorted(cached.values(), key=lambda entry: entry[0])
    if ordered:
        result.oldest_sync = timestamp(ordered[0][0])
        result.last_sync = timestamp(ordered[-1][0])
        if result.errors and result.cached_days:
            result.errors.append(f"Using saved activity from {result.oldest_sync} or later")

    saved = (item for _, rows in ordered for item in rows)
    unique = {}
    for item in chain(saved, result.items):
        # A cherry-picked or mirrored commit can appear in multiple local repositories.
        identity = (item.id, item.project if item.source == "git" else "")
        unique[identity] = item
    result.items = list(unique.values())


async def read(
    provider: ActivityProvider, query: Query, *, mode: str, key: str, now: datetime | None = None
) -> SyncResult:
    """Read matching saved history, refreshing stale spans unless explicitly offline."""
    window = query.window
    now = now or datetime.now(UTC)
    stamp = int(now.timestamp())
    today = now.astimezone(window.zone).date()
    cached = snapshots.load(provider.name, key, window)
    result = SyncResult()
    if mode == "offline":
        missing = sum(day not in cached for day in window)
        if missing:
            result.errors.append(f"{missing} uncached day(s). Run logit sync with this date range.")
    else:
        pending = []
        for day in window:
            age = stamp - cached[day][0] if day in cached else None
            if _needs_fetch(provider.name, mode, day, today, age):
                pending.append(day)
        for span in ranges(pending, window.zone):
            await _refresh(provider, span, key, stamp, query.cutoff, result)
        if result.fetched_days:
            cached = snapshots.load(provider.name, key, window)
    _merge(cached, result)
    return result
