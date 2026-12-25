"""Incremental date-window sync, independent of provider-specific pagination."""
from datetime import UTC, datetime, timedelta

from logit.domain import DateRange, SyncResult
from logit.storage import snapshots
from logit.network import SourceError


def ranges(days, zone):
    if not days:
        return
    start = previous = days[0]
    for day in days[1:]:
        if day != previous + timedelta(days=1):
            yield DateRange(start, previous, zone)
            start = day
        previous = day
    yield DateRange(start, previous, zone)


def timestamp(stamp):
    return datetime.fromtimestamp(stamp, UTC).isoformat(timespec="seconds")


def available(query, sources=None):
    saved = snapshots.inventory()
    candidates = {name for name, _ in saved if sources is None or name in sources}
    scopes = {name: snapshots.scope(name, query) for name in candidates}
    return {name: key for name, key in scopes.items() if (name, key) in saved}


async def read(provider, query, *, mode, key, now=None):
    window = query.window
    now = now or datetime.now(UTC)
    stamp = int(now.timestamp())
    today = now.astimezone(window.zone).date()
    cached = snapshots.load(provider.name, key, window)
    result = SyncResult()
    pending = []
    for day in snapshots.dates(window):
        age = stamp - cached[day][0] if day in cached else None
        recent = day >= today - timedelta(days=1)
        if mode == "offline":
            if age is None:
                pending.append(day)
        elif (mode in ("full", "refresh") or age is None or age < 0 or age >= (300 if recent else 86400)
              or (mode == "sync" and recent) or (provider.name == "git" and day == today)):
            pending.append(day)

    if mode == "offline" and pending:
        result.errors.append(f"{len(pending)} uncached day(s). Run logit sync with this date range.")
    if mode != "offline":
        for span in ranges(pending, window.zone):
            try:
                fetched = await provider.fetch(span, None)
            except SourceError as exc:
                fetched = SyncResult(errors=[str(exc)])
            except Exception:
                fetched = SyncResult(errors=["Provider refresh failed"])
            if fetched.errors:
                result.errors.extend(fetched.errors)
                # Never replace a complete snapshot with a partial page.
                result.items.extend(fetched.items)
                continue
            if query.cutoff and span.first < query.cutoff:
                # Older dates remain available live but must never be written to disk.
                result.items.extend(item for item in fetched.items
                                    if item.at.astimezone(window.zone).date() < query.cutoff)
                if span.last < query.cutoff:
                    continue
                span = DateRange(query.cutoff, span.last, span.zone)
            snapshots.store(provider.name, key, span, fetched.items, stamp)
            result.fetched_days += (span.last - span.first).days + 1
        if result.fetched_days:
            cached = snapshots.load(provider.name, key, window)
    result.cached_days = len(cached) - result.fetched_days
    if cached:
        result.last_sync = timestamp(max(t for t, _ in cached.values()))
        result.oldest_sync = timestamp(min(t for t, _ in cached.values()))
        if result.errors and result.cached_days:
            result.errors.append(f"Using saved activity from {result.oldest_sync} or later")
    # Overnight events occur in multiple snapshots. Keep the newest copy.
    unique = {}
    for _, rows in sorted(cached.values(), key=lambda entry: entry[0]):
        for item in rows:
            unique[(item.id, item.project if provider.name == "git" else "")] = item
    for item in result.items:
        unique[(item.id, item.project if provider.name == "git" else "")] = item
    result.items = list(unique.values())
    return result
