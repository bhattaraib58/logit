from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Window:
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


@dataclass(frozen=True)
class Activity:
    source: str
    id: str
    at: datetime
    title: str
    project: str = ""
    ticket: str = ""
    end: datetime | None = None
    uid: str = ""
    private: bool = False
    link: str = ""


@dataclass
class Result:
    items: list[Activity] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
