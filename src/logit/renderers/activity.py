from collections import Counter
from datetime import datetime

from logit.domain import ActivityType

LABELS = {
    ActivityType.COMMIT: "Commit",
    ActivityType.TICKET_TRANSITION: "Transition",
    ActivityType.MEETING: "Meeting",
    ActivityType.PULL_REQUEST: "Pull request",
    ActivityType.ISSUE: "Issue event",
    ActivityType.CODE_REVIEW: "Review",
    ActivityType.PLAN: "Plan",
    ActivityType.NOTE: "Note",
    ActivityType.BLOCKER: "Blocker",
}


def time_prefix(row, show_time: bool) -> str:
    """Format an optional local clock time or meeting range."""
    if not show_time:
        return ""
    stamp = row["at"][11:16]
    if row["end"]:
        stamp += "–" + row["end"][11:16]
    return stamp + "  "


def statistics(rows):
    """Count activity by kind and sum scheduled time, including overlapping meetings."""
    counts = Counter(row["kind"] for row in rows)
    result = []
    tickets = len({r["work_item"] for r in rows if r["work_item"]})
    for kind, label in LABELS.items():
        if kind == ActivityType.TICKET_TRANSITION:
            if tickets:
                result.append(f"{tickets} ticket{'s' if tickets != 1 else ''}")
            continue
        number = counts[kind]
        if number:
            result.append(f"{number} {label.lower()}{'s' if number != 1 else ''}")
    minutes = (
        sum(
            (datetime.fromisoformat(row["end"]) - datetime.fromisoformat(row["at"])).total_seconds()
            for row in rows
            if row["kind"] == ActivityType.MEETING
        )
        // 60
    )
    if minutes:
        hours, rest = divmod(int(minutes), 60)
        duration = " ".join(filter(None, [f"{hours}h" if hours else "", f"{rest}m" if rest else ""]))
        result.append(f"{duration} scheduled")
    return result


def description(row):
    """Label entries whose raw titles do not identify the type of activity."""
    kind = row["kind"]
    if kind == ActivityType.MEETING:
        return row["title"].removesuffix(" (tentative)")
    if kind in (ActivityType.COMMIT, ActivityType.TICKET_TRANSITION):
        return row["title"]
    return f"{LABELS[kind]} · {row['title']}"


def state(rows):
    """Choose a ticket icon from the latest observed Jira transition."""
    title = next((row["title"] for row in reversed(rows) if row["kind"] == ActivityType.TICKET_TRANSITION), "")
    latest = title.rsplit(" → ", 1)[-1].strip().casefold()
    if latest in {"done", "closed", "resolved", "completed", "released"}:
        return "done"
    if latest in {"blocked", "on hold", "impeded"}:
        return "blocked"
    if latest in {"in progress", "in development", "reopened", "review", "in review", "code review"}:
        return "active"
    return "unknown"


def carried(report):
    """Include older open items without repeating plans or blockers already shown by date."""
    entries = []
    for row in report.get("open", []):
        if row["at"][:10] in report["days"]:
            continue
        prefix = f"{row['work_item']} · " if row["work_item"] else ""
        entries.append({**row, "title": prefix + row["title"]})
    return entries
