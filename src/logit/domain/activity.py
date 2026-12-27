from dataclasses import dataclass, field, fields
from datetime import datetime
from enum import StrEnum
from typing import Any


class ActivityType(StrEnum):
    """Identify what happened independently of the provider that reported it."""

    COMMIT = "commit"
    TICKET_TRANSITION = "ticket_transition"
    MEETING = "meeting"
    PULL_REQUEST = "pull_request"
    ISSUE = "issue"
    CODE_REVIEW = "code_review"
    NOTE = "note"
    PLAN = "plan"
    BLOCKER = "blocker"


@dataclass(frozen=True, slots=True)
class Activity:
    """An immutable provider event with an aware timestamp and optional work references."""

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
    kind: ActivityType = field(kw_only=True)
    branch: str = ""
    references: tuple[str, ...] = ()
    change_id: str = ""
    association: str = ""

    def __post_init__(self) -> None:
        """Reject ambiguous timestamps and meetings with invalid durations at ingestion."""
        if not isinstance(self.kind, ActivityType):
            raise TypeError("Expected ActivityType")
        if self.at.utcoffset() is None or (self.end and self.end.utcoffset() is None):
            raise ValueError("Activities require timezone-aware timestamps")
        if self.kind == ActivityType.MEETING and (not self.end or self.end <= self.at):
            raise ValueError("Meeting must end after its start")

    @property
    def identity(self) -> str:
        """Namespace the native ID so manual links survive later imports."""
        return f"{self.source}:{self.id}"

    def as_record(self) -> dict[str, Any]:
        """Return a shallow copy of the activity fields for reports and persistence."""
        # asdict deep-copies tzinfo, which fails for zones loaded from /etc/localtime.
        return {field.name: getattr(self, field.name) for field in fields(self)}
