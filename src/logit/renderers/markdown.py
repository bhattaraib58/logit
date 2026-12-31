import re
from collections import defaultdict

from logit.renderers.activity import carried, description, time_prefix


def render(report, fmt, *, show_time=True):
    """Group daily rows for Markdown or plain text, stripping terminal control characters."""
    lines = []
    for date, rows in report["days"].items():
        if lines:
            lines.append("")
        lines.append(("## " if fmt == "markdown" else "") + date)
        groups = defaultdict(list)
        for row in rows:
            groups[row["group"]].append(row)
        if not groups:
            lines.append("  No activity found" if all(report["complete"].values()) else "  Incomplete data")
        for group, entries in groups.items():
            link = entries[0]["work_link"]
            if fmt == "markdown" and link:
                group = f"[{group}]({link})"
            lines.append("")
            lines.append(("### " if fmt == "markdown" else "  ") + group)
            for entry in entries:
                prefix = "- " if fmt == "markdown" else "    - "
                if entry["source"] == "git" and entry["related"]:
                    prefix += entry["project"] + " · "
                lines.append(f"{prefix}{time_prefix(entry, show_time)}{description(entry)}")
    outstanding = carried(report)
    if outstanding:
        lines.append("")
        lines.append("## Still open" if fmt == "markdown" else "Still open")
        for entry in outstanding:
            lines.append(f"- {entry['at'][:10]}  {description(entry)}")
    return "\n".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", line) for line in lines)
