"""Deterministic, single-owner work items. Keep secondary keys as references."""
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping

from logit.domain import Activity, ActivityType, WorkItem

TICKET = re.compile(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9_]*-\d+)(?![A-Za-z0-9])")
ISSUE = re.compile(r"(?<![\w/])([\w.-]+(?:/[\w.-]+)?)?#(\d+)\b")


def references(item: Activity) -> tuple[str, ...]:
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


def correlate(activities: Iterable[Activity], associations: Mapping[str, str] | None = None) -> list[WorkItem]:
    ordered = sorted(activities, key=lambda a: (a.at, a.source, a.id))
    manual = associations or {}
    titles = {a.ticket.upper(): a for a in ordered if a.kind == ActivityType.TICKET_TRANSITION and a.ticket}
    changes = {}
    branches = defaultdict(set)
    candidates = {}
    hosts = {ActivityType.PULL_REQUEST, ActivityType.CODE_REVIEW}
    for a in ordered:
        explicit = manual.get(a.identity, a.association)
        keys = references(a)
        if a.ticket:
            keys = (a.ticket.upper(), *keys)
        if a.kind in hosts and a.change_id:
            parent_id = a.id.split("/review/")[0].removesuffix("/merged")
            parent_link = manual.get(f"{a.source}:{parent_id}")
            if parent_link and not explicit:
                explicit = parent_link
            if not keys and a.kind == ActivityType.PULL_REQUEST:
                keys = (parent_id,)
        if explicit and a.kind != ActivityType.TICKET_TRANSITION:
            keys = (explicit.upper() if TICKET.fullmatch(explicit) else explicit, *keys)
        candidates[a] = tuple(dict.fromkeys(keys))
        if a.kind == ActivityType.PULL_REQUEST and a.change_id:
            changes.setdefault((a.source, a.project, a.change_id), keys)
        if a.kind in hosts and keys and a.branch and a.branch not in ("main", "master", "develop", "trunk"):
            branches[(a.project.split("/")[-1], a.branch)].add(keys[0])

    buckets = defaultdict(list)
    related = defaultdict(dict)
    for a in ordered:
        keys = candidates[a]
        parent = changes.get((a.source, a.project, a.change_id))
        if a.kind == ActivityType.CODE_REVIEW and parent and not (manual.get(a.identity) or a.association or a.ticket):
            keys = (*parent, *keys)
        if a.kind == ActivityType.CODE_REVIEW and not keys:
            keys = (a.id.split("/review/")[0],)
        if a.kind == ActivityType.COMMIT and not keys:
            matches = branches.get((a.project, a.branch), set())
            if len(matches) == 1:
                keys = tuple(matches)
        key = keys[0] if keys else ""
        # Unrelated activity stays in its original project or category.
        group = (key, "" if key else a.project or a.kind.value.replace("_", " ").title())
        buckets[group].append(a)
        for other in keys[1:]:
            if other != key:
                related[group][other] = None

    work = []
    for group, items in buckets.items():
        key, fallback = group
        ticket = titles.get(key)
        title = f"{key} · {ticket.project}" if ticket else key or fallback
        link = ticket.link if ticket else next((a.link for a in items if a.link), "")
        work.append(WorkItem(key, title, tuple(items), tuple(related[group]), link))
    return work
