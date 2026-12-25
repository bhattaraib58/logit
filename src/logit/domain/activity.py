from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class ActivityType(StrEnum):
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

    def __post_init__(self):
        if not isinstance(self.kind, ActivityType):
            raise TypeError("Expected ActivityType")
        if self.at.utcoffset() is None or (self.end and self.end.utcoffset() is None):
            raise ValueError("Activities require timezone-aware timestamps")
        if self.kind == ActivityType.MEETING and (not self.end or self.end <= self.at):
            raise ValueError("Meeting must end after its start")

    @property
    def identity(self) -> str:
        return f"{self.source}:{self.id}"
