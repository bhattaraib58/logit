from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class DateRange:
    first: date
    last: date
    zone: ZoneInfo

    @classmethod
    def ending(cls, last, days, zone):
        if days < 0:
            raise ValueError("days must be nonnegative")
        return cls(last - timedelta(days=max(1, days) - 1), last, zone)

    @property
    def start(self):
        return datetime.combine(self.first, time.min, self.zone).astimezone(UTC)

    @property
    def end(self):
        return datetime.combine(self.last + timedelta(days=1), time.min, self.zone).astimezone(UTC)
