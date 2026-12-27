"""Return copyable mrkdwn. No message is sent."""

from html import escape

from logit.renderers.activity import carried, description


def render(report):
    """Build copyable Slack text while escaping markup in provider-supplied names."""
    lines = []
    for day, rows in report["days"].items():
        lines.append(f"*{day}*")
        if not rows:
            lines.append("No activity found" if all(report["complete"].values()) else "Incomplete data")
        for row in rows:
            group = escape(row["group"], quote=False)
            title = escape(description(row), quote=False)
            stamp = row["at"][11:16]
            if row["end"]:
                stamp += "–" + row["end"][11:16]
            lines.append(f"• {stamp}  *{group}*  {title}")
    outstanding = carried(report)
    if outstanding:
        lines.append("*Still open*")
        for entry in outstanding:
            lines.append(f"• {entry['at'][:10]}  {escape(description(entry), quote=False)}")
    return "\n".join(lines)
