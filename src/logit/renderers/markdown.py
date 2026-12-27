import re
from collections import defaultdict

from logit.renderers.activity import carried, description


def render(report, fmt):
    """Group daily rows for Markdown or plain text, stripping terminal control characters."""
    lines = []
    for date, rows in report["days"].items():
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
            lines.append(("### " if fmt == "markdown" else "  ") + group)
            for entry in entries:
                prefix = "- " if fmt == "markdown" else "    "
                if entry["source"] == "git" and entry["related"]:
                    prefix += entry["project"] + " · "
                stamp = entry["at"][11:16]
                if entry["end"]:
                    stamp += "–" + entry["end"][11:16]
                lines.append(f"{prefix}{stamp}  {description(entry)}")
    outstanding = carried(report)
    if outstanding:
        lines.append("## Still open" if fmt == "markdown" else "Still open")
        for entry in outstanding:
            lines.append(f"- {entry['at'][:10]}  {description(entry)}")
    return "\n".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", line) for line in lines)
