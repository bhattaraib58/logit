"""Local calendar dates with half-open UTC boundaries for provider queries."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Self


@dataclass(frozen=True)
class DateRange:
    """An inclusive range of calendar dates in the user's report time zone."""

    first: date
    last: date
    zone: tzinfo

    @classmethod
    def ending(cls, last: date, days: int, zone: tzinfo) -> Self:
        """Count back from last, treating both zero and one as a single day."""
        if days < 0:
            raise ValueError("days must be nonnegative")
        return cls(last - timedelta(days=max(1, days) - 1), last, zone)

    def __iter__(self) -> Iterator[date]:
        """Visit each requested day, including days without activity."""
        for offset in range((self.last - self.first).days + 1):
            yield self.first + timedelta(days=offset)

    @property
    def start(self) -> datetime:
        """Return the first included instant in UTC."""
        return datetime.combine(self.first, time.min, self.zone).astimezone(UTC)

    @property
    def end(self) -> datetime:
        """Return the first excluded instant in UTC."""
        # Add one calendar day before converting. A DST change can make a day 23 or 25 hours.
        tomorrow = self.last + timedelta(days=1)
        return datetime.combine(tomorrow, time.min, self.zone).astimezone(UTC)
