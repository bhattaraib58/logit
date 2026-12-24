import json
import re
from collections import defaultdict
from dataclasses import asdict
from datetime import UTC, datetime, time, timedelta


def build(window, results):
    days = {}
    for offset in range((window.last - window.first).days + 1):
        days[str(window.first + timedelta(days=offset))] = []
    items = [item for result in results.values() for item in result.items]
    meetings = {}
    for item in items:
        if item.end:
            identity = (item.uid, item.at) if item.uid else (item.source, item.id)
            if identity not in meetings or item.private:
                meetings[identity] = item
    items = [item for item in items if not item.end] + list(meetings.values())
    tickets = {item.ticket: item.project for item in items if item.ticket}
    for item in sorted(items, key=lambda x: (x.at, x.source, x.id)):
        row = asdict(item)
        keys = re.findall(r"\b[A-Z][A-Z0-9_]*-\d+\b", item.title) if item.source == "git" else []
        row["related"] = list(dict.fromkeys(k for k in keys if k in tickets))
        key = item.ticket or next(iter(row["related"]), "")
        row["group"] = f"{key} · {tickets[key]}" if key else item.project
        row["at"] = item.at.astimezone(window.zone).isoformat()
        if item.end:
            cursor = max(window.start, item.at)
            while cursor < min(window.end, item.end):
                local = cursor.astimezone(window.zone)
                tomorrow = datetime.combine(local.date() + timedelta(days=1), time.min, window.zone)
                stop = min(tomorrow.astimezone(UTC), item.end)
                days[str(local.date())].append(dict(row, at=local.isoformat(),
                                                  end=stop.astimezone(window.zone).isoformat()))
                cursor = stop
        else:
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
            groups[row["group"]].append(row)
        if not groups:
            lines.append("  No activity found" if all(report["complete"].values()) else "  Incomplete data")
        for group, entries in groups.items():
            link = next((e["link"] for e in entries if e["link"]), "")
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
                lines.append(f"{prefix}{stamp}  {entry['title']}")
    return "\n".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", line) for line in lines)
