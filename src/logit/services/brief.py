"""Build a deterministic standup from the same rows as the detailed timeline."""
from collections import defaultdict

from logit.domain import ActivityType as Kind
from logit.services.summary import state, transitions


def unique(values):
    """Remove duplicates while preserving the order in which evidence appeared."""
    return list(dict.fromkeys(values))


def work_line(group, rows):
    """Summarize one work item with its status chain and two latest distinct commit subjects."""
    commits = [r for r in rows if r["kind"] == Kind.COMMIT]
    chain = transitions(rows)
    parts = [chain] if chain else []
    if chain:
        latest = next(r for r in reversed(rows) if r["kind"] == Kind.TICKET_TRANSITION)
        subject = f"{latest['project']} ({latest['ticket']})" if latest["project"] else group
        target = chain.rsplit(" → ", 1)[-1]
        if target.casefold() in ("completed", "done"):
            group = "Completed " + subject
        elif target.casefold() == "reopened":
            group = "Reopened " + subject
        else:
            group = f"Moved {subject} to {target}"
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
        elif row["kind"] == Kind.ISSUE:
            parts.append(f"Issue {row['project']}#{row['change_id']} · {row['title']}")
        elif row["kind"] == Kind.NOTE:
            parts.append(row["title"])
    text = " · ".join(unique(parts))
    return f"{group} — {text}" if group else text


def generate(report, today, previous_pair=False, period=None):
    """Keep explicit intent, actual activity and bookings in separate sections."""
    sections = []
    meetings, plans, blockers = [], [], []
    tickets = defaultdict(list)
    planned = set()
    period_groups = defaultdict(list)
    for day, rows in report["days"].items():
        groups = defaultdict(list)
        for row in rows:
            kind = row["kind"]
            prefix = f"{row['work_item']} · " if row["work_item"] else ""
            if kind == Kind.TICKET_TRANSITION:
                tickets[row["work_item"]].append(row)
            if day == today and kind in (Kind.PLAN, Kind.BLOCKER):
                planned.add(row["work_item"])
            if kind == Kind.MEETING:
                meetings.append(f"{day}  {row['at'][11:16]}–{row['end'][11:16]}  {prefix}{row['title']}")
            elif kind == Kind.BLOCKER:
                blockers.append(f"{day}  {prefix}{row['title']}")
            elif kind == Kind.PLAN:
                plans.append(f"{day}  {prefix}{row['title']}")
            else:
                group = row["group"] if row["work_item"] or row["project"] else ""
                groups[group].append(row)
                if period:
                    period_groups[group].append(row)
        label = "Today" if day == today else "Previous workday" if previous_pair else "Activity"
        if not period and (groups or previous_pair):
            sections.append({"heading": f"{label} · {day}",
                             "lines": [work_line(group, items) for group, items in groups.items()]})
    if period:
        days = list(report["days"])
        sections.append({"heading": f"{period} · {days[0]} – {days[-1]}",
                         "lines": [work_line(group, rows) for group, rows in period_groups.items()]})
    suggestions = []
    if previous_pair and report["complete"].get("jira", True):
        for ticket, rows in tickets.items():
            latest = rows[-1]
            if state(rows) == "blocked":
                blockers.append(f"{latest['at'][:10]}  {latest['group']} · Last observed status: {latest['title']}")
            elif state(rows) == "active" and ticket not in planned:
                target = latest["title"].rsplit(" → ", 1)[-1].casefold()
                action = "Continue work on " if target in ("in progress", "in development") else "Follow up on "
                suggestions.append(action + latest["group"])
    for heading, lines in [("Plans", plans), ("Suggested next steps", suggestions), ("Blockers reported", blockers), ("Scheduled meetings", meetings)]:
        if lines:
            sections.append({"heading": heading, "lines": unique(lines)})
    if not sections:
        dates = list(report["days"])
        sections.append({"heading": "Activity · " + " – ".join(unique([dates[0], dates[-1]])), "lines": []})
    return sections
