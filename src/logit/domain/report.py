from dataclasses import dataclass, field

from logit.domain.activity import Activity


@dataclass
class SyncResult:
    items: list[Activity] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cursor: str | None = None


@dataclass(frozen=True)
class HealthStatus:
    ok: bool
    detail: str
