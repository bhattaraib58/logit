from collections import Counter
from datetime import datetime

from logit.domain import ActivityType

LABELS = {
    ActivityType.COMMIT: "Commit",
    ActivityType.TICKET_TRANSITION: "Transition",
    ActivityType.MEETING: "Meeting",
    ActivityType.PULL_REQUEST: "Pull request",
    ActivityType.CODE_REVIEW: "Review",
    ActivityType.PLAN: "Plan",
    ActivityType.NOTE: "Note",
    ActivityType.BLOCKER: "Blocker",
}


def statistics(rows):
    counts = Counter(row["kind"] for row in rows)
    result = []
    for kind, label in LABELS.items():
        number = counts[kind]
        if number:
            result.append(f"{number} {label.lower()}{'s' if number != 1 else ''}")
    minutes = sum((datetime.fromisoformat(row["end"]) - datetime.fromisoformat(row["at"])).total_seconds()
                  for row in rows if row["kind"] == ActivityType.MEETING) // 60
    if minutes:
        result.append(f"{int(minutes)} min scheduled")
    return result


def description(row):
    kind = row["kind"]
    if kind in (ActivityType.MEETING, ActivityType.COMMIT, ActivityType.TICKET_TRANSITION):
        return row["title"]
    return f"{LABELS[kind]} · {row['title']}"
