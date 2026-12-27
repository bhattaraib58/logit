"""Build the shared daily report consumed by every renderer."""

from collections.abc import Iterable, Iterator, Mapping
from datetime import UTC, datetime, time, timedelta
from typing import Any

from logit.domain import Activity, DateRange, SyncResult, WorkItem
from logit.services.correlation import correlate, references


def _deduplicate(items: Iterable[Activity]) -> list[Activity]:
    """Keep one copy of each calendar occurrence and all non-calendar activity."""
    work = []
    meetings = {}
    for item in items:
        if not item.end:
            work.append(item)
            continue
        # Calendar mirrors share a UID, but each occurrence in a series needs its own start.
        identity = (item.uid, item.at) if item.uid else (item.source, item.id)
        if identity not in meetings or item.private:
            # A private copy must win even if the other account disclosed the title.
            meetings[identity] = item
    return [*work, *meetings.values()]


def _row(item: Activity, work: WorkItem) -> dict[str, Any]:
    """Attach the primary work item and secondary references to a report row."""
    row = item.as_record()
    row.update(
        identity=item.identity,
        work_item=work.key,
        related=list(dict.fromkeys((work.key, *references(item)))) if work.key else [],
        work_link=work.link,
        group=work.title,
        link=item.link or work.link,
    )
    return row


def _segments(item: Activity, window: DateRange) -> Iterator[tuple[datetime, datetime | None]]:
    """Clip a meeting to the window and split it at local midnight."""
    if item.end is None:
        yield item.at.astimezone(window.zone), None
        return

    cursor = max(window.start, item.at)
    end = min(window.end, item.end)
    while cursor < end:
        local = cursor.astimezone(window.zone)
        tomorrow = datetime.combine(local.date() + timedelta(days=1), time.min, window.zone)
        # Compare instants in UTC even when the local clock repeats an hour.
        stop = min(tomorrow.astimezone(UTC), end)
        yield local, stop.astimezone(window.zone)
        cursor = stop


def build(
    window: DateRange,
    results: Mapping[str, SyncResult],
    associations: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Correlate the entire window before allocating activity to individual days."""
    days: dict[str, list[dict[str, Any]]] = {str(day): [] for day in window}
    items = _deduplicate(item for result in results.values() for item in result.items)
    groups = {item: work for work in correlate(items, associations) for item in work.activities}
    for item in sorted(items, key=lambda event: (event.at, event.source, event.id)):
        row = _row(item, groups[item])
        for start, end in _segments(item, window):
            days[str(start.date())].append(dict(row, at=start.isoformat(), end=end.isoformat() if end else None))
    return {
        "version": 1,
        "days": days,
        "complete": {name: not result.errors for name, result in results.items()},
    }
