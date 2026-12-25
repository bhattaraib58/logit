from dataclasses import dataclass

from logit.domain.activity import Activity


@dataclass(frozen=True, slots=True)
class WorkItem:
    key: str
    title: str
    activities: tuple[Activity, ...]
    related: tuple[str, ...] = ()
    link: str = ""
