"""Calendar shortcuts resolve in the report's local time zone."""

from collections.abc import Collection, Sequence
from datetime import date, timedelta, tzinfo

from logit.domain import DateRange

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def select(
    command: str,
    today: date,
    zone: tzinfo,
    *,
    days: int | None = None,
    on: date | None = None,
    workdays: Collection[int] = range(5),
) -> tuple[DateRange, set[str] | None]:
    """Resolve a shortcut to a fetch window and, for standups, the dates to display."""
    if days is not None:
        return DateRange.ending(today, days, zone), None
    if on:
        return DateRange(on, on, zone), None
    if command == "standup":
        if not any(day in workdays for day in range(7)):
            raise ValueError("Select at least one workday")
        previous = today - timedelta(days=1)
        while previous.weekday() not in workdays:
            previous -= timedelta(days=1)
        return DateRange(previous, today, zone), {str(previous), str(today)}
    if command == "month":
        return DateRange(today.replace(day=1), today, zone), None
    if command == "week":
        return DateRange.ending(today, today.weekday() + 1, zone), None
    if command == "yesterday":
        today -= timedelta(days=1)
    elif command.startswith("last "):
        weekday = WEEKDAYS.index(command[5:])
        # Asking for last Friday on a Friday means seven days ago.
        today -= timedelta(days=(today.weekday() - weekday) % 7 or 7)
    return DateRange(today, today, zone), None


def normalize(argv: Sequence[str]) -> list[str]:
    """Allow bare flags, ISO dates and both quoted and unquoted last Friday."""
    argv = list(argv)
    if not argv or (argv[0].startswith("-") and argv[0] not in ("-h", "--help")):
        return ["today", *argv]
    if argv[0].lower().startswith("last "):
        argv[:1] = argv[0].split()
    try:
        date.fromisoformat(argv[0])
    except ValueError:
        return argv
    return ["today", "--date", *argv]
