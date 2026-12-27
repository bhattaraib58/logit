"""Deterministic, single-owner work items. Keep secondary keys as references."""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from logit.domain import Activity, ActivityType, WorkItem

TICKET = re.compile(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9_]*-\d+)(?![A-Za-z0-9])")
ISSUE = re.compile(r"(?<![\w/])([\w.-]+(?:/[\w.-]+)?)?#(\d+)\b")


def references(item: Activity) -> tuple[str, ...]:
    """Extract Jira keys before repository-scoped issues, ignoring meeting text."""
    if item.kind == ActivityType.MEETING:
        return ()
    keys, issues = [], []
    for text in (*item.references, item.title, item.branch):
        # Do not interpret a repository slug in an issue URL as a Jira key.
        subject = re.sub(r"https://(?:github|gitlab)\.com/[^ ]+", " ", text)
        keys.extend(key.upper() for key in TICKET.findall(subject))
        for project, number in ISSUE.findall(text):
            if project or item.project:
                issues.append(f"{project or item.project}#{number}")
        for repo, number in re.findall(r"https://(?:github|gitlab)\.com/([\w./-]+?)/(?:-/)?issues/(\d+)", text):
            issues.append(f"{repo}#{number}")
    return tuple(dict.fromkeys(keys + issues))


CODE_HOST_EVENTS = {ActivityType.PULL_REQUEST, ActivityType.CODE_REVIEW}
SHARED_BRANCHES = {"main", "master", "develop", "trunk"}
type Keys = tuple[str, ...]


def _candidates(item: Activity, manual: Mapping[str, str]) -> Keys:
    """Rank explicit links before inferred references, preserving Jira's own ticket."""
    keys = references(item)
    if item.ticket:
        keys = (item.ticket.upper(), *keys)

    explicit = manual.get(item.identity, item.association)
    if item.kind in CODE_HOST_EVENTS and item.change_id:
        # Review and merge IDs extend the opening event's identity.
        parent_id = item.id.partition("/review/")[0].removesuffix("/merged")
        explicit = explicit or manual.get(f"{item.source}:{parent_id}")
        if not keys and item.kind == ActivityType.PULL_REQUEST:
            keys = (parent_id,)

    if explicit and item.kind != ActivityType.TICKET_TRANSITION:
        primary = explicit.upper() if TICKET.fullmatch(explicit) else explicit
        keys = (primary, *keys)
    return tuple(dict.fromkeys(keys))


@dataclass
class _ChangeIndex:
    """Look up parent requests and unambiguous branch matches across the window."""

    changes: dict[tuple[str, str, str], Keys] = field(default_factory=dict)
    branches: dict[tuple[str, str], set[str]] = field(default_factory=dict)

    def remember(self, item: Activity, keys: Keys) -> None:
        """Index a change by host and project, and its branch by local repository name."""
        if item.kind == ActivityType.PULL_REQUEST and item.change_id:
            self.changes.setdefault((item.source, item.project, item.change_id), keys)
        if item.kind in CODE_HOST_EVENTS and keys and item.branch and item.branch not in SHARED_BRANCHES:
            repository = item.project.rsplit("/", 1)[-1]
            self.branches.setdefault((repository, item.branch), set()).add(keys[0])

    def resolve(self, item: Activity, keys: Keys, manual: Mapping[str, str]) -> Keys:
        """Inherit the parent of a review or fill an otherwise unlinked commit."""
        if item.kind == ActivityType.CODE_REVIEW:
            parent = self.changes.get((item.source, item.project, item.change_id))
            if parent and not (manual.get(item.identity) or item.association or item.ticket):
                return (*parent, *keys)
            return keys or (item.id.partition("/review/")[0],)
        if item.kind == ActivityType.COMMIT and not keys:
            matches = self.branches.get((item.project, item.branch), set())
            if len(matches) == 1:
                return tuple(matches)
        return keys


def correlate(activities: Iterable[Activity], associations: Mapping[str, str] | None = None) -> list[WorkItem]:
    """Assign each activity to one group and keep other ticket keys as references."""
    manual = associations or {}
    ordered = sorted(activities, key=lambda item: (item.at, item.source, item.id))
    tickets = {}
    index = _ChangeIndex()
    candidates = {}
    # A review can precede its parent's merge, so finish indexing before resolving links.
    for item in ordered:
        if item.kind == ActivityType.TICKET_TRANSITION and item.ticket:
            tickets[item.ticket.upper()] = item
        candidates[item] = _candidates(item, manual)
        index.remember(item, candidates[item])

    buckets = defaultdict(list)
    related = defaultdict(dict)
    for item in ordered:
        keys = index.resolve(item, candidates[item], manual)
        key = keys[0] if keys else ""
        fallback = item.project or item.kind.value.replace("_", " ").title()
        group = (key, "" if key else fallback)
        buckets[group].append(item)
        related[group].update(dict.fromkeys(other for other in keys[1:] if other != key))

    work = []
    for group, items in buckets.items():
        key, fallback = group
        ticket = tickets.get(key)
        title = f"{key} · {ticket.project}" if ticket else key or fallback
        link = ticket.link if ticket else next((item.link for item in items if item.link), "")
        work.append(WorkItem(key, title, tuple(items), tuple(related[group]), link))
    return work
