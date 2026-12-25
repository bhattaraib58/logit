from dataclasses import dataclass, field

from logit.domain.activity import Activity


@dataclass
class SyncResult:
    items: list[Activity] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cursor: str | None = None
    cached_days: int = 0
    fetched_days: int = 0
    oldest_sync: str | None = None
    last_sync: str | None = None


@dataclass(frozen=True)
class HealthStatus:
    ok: bool
    detail: str
