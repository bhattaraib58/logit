import json
from collections import defaultdict
from dataclasses import asdict
from datetime import timedelta


def build(window, results):
    days = {}
    for offset in range((window.last - window.first).days + 1):
        days[str(window.first + timedelta(days=offset))] = []
    items = [item for result in results.values() for item in result.items]
    for item in sorted(items, key=lambda x: (x.at, x.source, x.id)):
        row = asdict(item)
        row["at"] = item.at.astimezone(window.zone).isoformat()
        if item.end:
            row["end"] = item.end.astimezone(window.zone).isoformat()
        days[row["at"][:10]].append(row)
    return {"version": 1, "days": days,
            "complete": {name: not r.errors for name, r in results.items()}}


def render(report, fmt):
    if fmt == "json":
        return json.dumps(report, indent=2, ensure_ascii=False)
    lines = []
    for date, rows in report["days"].items():
        lines.append(("## " if fmt == "markdown" else "") + date)
        groups = defaultdict(list)
        for row in rows:
            groups[row["project"]].append(row)
        if not groups:
            lines.append("  No activity found" if all(report["complete"].values()) else "  Incomplete data")
        for group, entries in groups.items():
            lines.append(("### " if fmt == "markdown" else "  ") + group)
            for entry in entries:
                prefix = "- " if fmt == "markdown" else "    "
                lines.append(f"{prefix}{entry['at'][11:16]}  {entry['title']}")
    return "\n".join(lines)
