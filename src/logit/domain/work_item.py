from collections.abc import Mapping
from dataclasses import dataclass

from logit.domain.activity import Activity


@dataclass(frozen=True, slots=True)
class WorkItem:
    """One group with the ordered report references belonging to each activity."""

    key: str
    title: str
    references: Mapping[Activity, tuple[str, ...]]
    link: str = ""
