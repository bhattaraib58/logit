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
    if kind in (ActivityType.MEETING, ActivityType.COMMIT, ActivityType.TICKET_TRANSITION):
        return row["title"]
    return f"{LABELS[kind]} · {row['title']}"


def transitions(rows):
    """Join adjacent Jira transitions only when the next source status matches."""
    chains = []
    for row in rows:
        if row["kind"] != ActivityType.TICKET_TRANSITION:
            continue
        title = row["title"]
        before, separator, after = title.partition(" → ")
        if separator and chains and chains[-1].rsplit(separator, 1)[-1] == before:
            chains[-1] += separator + after
        else:
            chains.append(title)
    return " · ".join(chains)


def state(rows):
    """Classify the last observed status for display and follow-up suggestions."""
    latest = transitions(rows).rsplit(" → ", 1)[-1].strip().casefold()
    if latest in {"done", "closed", "resolved", "completed", "released"}:
        return "done"
    if latest in {"blocked", "on hold", "impeded"}:
        return "blocked"
    if latest in {"in progress", "in development", "reopened", "review", "in review", "code review"}:
        return "active"
    return "unknown"
