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


def _followups(tickets, planned: set[str]) -> tuple[list[str], list[str]]:
    """Suggest work from the latest known status without overriding explicit plans."""
    suggestions, blocked = [], []
    for ticket, rows in tickets.items():
        latest = rows[-1]
        status = state(rows)
        if status == "blocked":
            blocked.append(f"{latest['at'][:10]}  {latest['group']} · Last observed status: {latest['title']}")
        elif status == "active" and ticket not in planned:
            target = latest["title"].rsplit(" → ", 1)[-1].casefold()
            action = "Continue work on " if target in ("in progress", "in development") else "Follow up on "
            suggestions.append(action + latest["group"])
    return suggestions, blocked


def _work_sections(days, today, previous_pair, period):
    """Group work by ticket within each day or across a requested reporting period."""
    sections = []
    groups = defaultdict(list)
    for day, rows in days.items():
        for row in rows:
            if row["kind"] in (Kind.MEETING, Kind.BLOCKER, Kind.PLAN):
                continue
            group = row["group"] if row["work_item"] or row["project"] else ""
            groups[group].append(row)
        if period:
            continue
        if groups or previous_pair:
            label = "Today" if day == today else "Previous workday" if previous_pair else "Activity"
            sections.append(
                {
                    "heading": f"{label} · {day}",
                    "lines": [work_line(group, items) for group, items in groups.items()],
                }
            )
        groups.clear()
    if period:
        sections.append(
            {
                "heading": f"{period} · {next(iter(days))} – {next(reversed(days))}",
                "lines": [work_line(group, items) for group, items in groups.items()],
            }
        )
    return sections


def generate(report, today, previous_pair=False, period=None):
    """Keep explicit intent, actual activity and bookings in separate sections."""
    days = report["days"]
    sections = _work_sections(days, today, previous_pair, period)
    meetings, plans, blockers, suggestions = [], [], [], []
    tickets = defaultdict(list)
    planned = set()
    # Open items keep their original dates and are never copied into today's timeline.
    for entry in report.get("open", []):
        key = entry["work_item"]
        planned.add(key)
        prefix = f"{key} · " if key else ""
        target = plans if entry["kind"] == Kind.PLAN else blockers
        target.append(f"{entry['at'][:10]}  {prefix}{entry['title']}")
    for day, rows in days.items():
        for row in rows:
            kind = row["kind"]
            if "open" in report and kind in (Kind.PLAN, Kind.BLOCKER):
                continue
            prefix = f"{row['work_item']} · " if row["work_item"] else ""
            if day == today and kind in (Kind.PLAN, Kind.BLOCKER):
                planned.add(row["work_item"])
            if kind == Kind.TICKET_TRANSITION:
                tickets[row["work_item"]].append(row)
            elif kind == Kind.MEETING:
                meetings.append(f"{day}  {row['at'][11:16]}–{row['end'][11:16]}  {prefix}{row['title']}")
            elif kind == Kind.BLOCKER:
                blockers.append(f"{day}  {prefix}{row['title']}")
            elif kind == Kind.PLAN:
                plans.append(f"{day}  {prefix}{row['title']}")

    # Incomplete transition history could make a finished ticket look active.
    if previous_pair and report["complete"].get("jira", True):
        suggestions, blocked = _followups(tickets, planned)
        blockers.extend(blocked)
    extras = {
        "Plans": plans,
        "Suggested next steps": suggestions,
        "Blockers reported": blockers,
        "Scheduled meetings": meetings,
    }
    for heading, lines in extras.items():
        if lines:
            sections.append({"heading": heading, "lines": unique(lines)})
    if not sections:
        bounds = [next(iter(days)), next(reversed(days))]
        sections.append({"heading": "Activity · " + " – ".join(unique(bounds)), "lines": []})
    return sections
