"""Build a deterministic standup from the same rows as the detailed timeline."""
from collections import defaultdict

from logit.domain import ActivityType as Kind


def unique(values):
    return list(dict.fromkeys(values))


def work_line(group, rows):
    commits = [r for r in rows if r["kind"] == Kind.COMMIT]
    transitions = [r["title"] for r in rows if r["kind"] == Kind.TICKET_TRANSITION]
    parts = []
    if transitions:
        chains = []
        for transition in transitions:
            before, separator, after = transition.partition(" → ")
            if separator and chains and chains[-1].rsplit(separator, 1)[-1] == before:
                chains[-1] += separator + after
            else:
                chains.append(transition)
        parts.append(" · ".join(chains))
    if commits:
        count = len(commits)
        subjects = unique(r["title"] for r in commits)
        excerpt = " · ".join(subjects[-2:])
        if len(subjects) > 2:
            excerpt += f" (+{len(subjects) - 2} more)"
        parts.append(f"{count} commit{'s' if count != 1 else ''} — {excerpt}")
    for row in rows:
        if row["kind"] in (Kind.CODE_REVIEW, Kind.PULL_REQUEST):
            label = "Review" if row["kind"] == Kind.CODE_REVIEW else "PR"
            parts.append(f"{label} {row['project']} {row['change_id']} · {row['title']}")
        elif row["kind"] == Kind.NOTE:
            parts.append(row["title"])
    text = " · ".join(unique(parts))
    return f"{group} — {text}" if group else text


def generate(report, today, previous_pair=False):
    """Keep explicit intent, actual activity and bookings in separate sections."""
    sections = []
    meetings, plans, blockers = [], [], []
    for day, rows in report["days"].items():
        groups = defaultdict(list)
        for row in rows:
            kind = row["kind"]
            prefix = f"{row['work_item']} · " if row["work_item"] else ""
            if kind == Kind.MEETING:
                meetings.append(f"{day}  {row['at'][11:16]}–{row['end'][11:16]}  {prefix}{row['title']}")
            elif kind == Kind.BLOCKER:
                blockers.append(f"{day}  {prefix}{row['title']}")
            elif kind == Kind.PLAN:
                plans.append(f"{day}  {prefix}{row['title']}")
            else:
                group = row["group"] if row["work_item"] or row["project"] else ""
                groups[group].append(row)
        label = "Today" if day == today else "Previous workday" if previous_pair else "Activity"
        if groups or previous_pair:
            sections.append({"heading": f"{label} · {day}",
                             "lines": [work_line(group, items) for group, items in groups.items()]})
    for heading, lines in [("Plans", plans), ("Blockers reported", blockers), ("Scheduled meetings", meetings)]:
        if lines:
            sections.append({"heading": heading, "lines": unique(lines)})
    if not sections:
        dates = list(report["days"])
        sections.append({"heading": "Activity · " + " – ".join(unique([dates[0], dates[-1]])), "lines": []})
    return sections
