"""Return copyable mrkdwn. No message is sent."""

from html import escape

from logit.renderers.activity import carried, description, time_prefix


def render(report, *, show_time=True):
    """Build copyable Slack text while escaping markup in provider-supplied names."""
    lines = []
    for day, rows in report["days"].items():
        if lines:
            lines.append("")
        lines.append(f"*{day}*")
        if not rows:
            lines.append("No activity found" if all(report["complete"].values()) else "Incomplete data")
        for row in rows:
            group = escape(row["group"], quote=False)
            title = escape(description(row), quote=False)
            lines.append(f"• {time_prefix(row, show_time)}*{group}*  {title}")
    outstanding = carried(report)
    if outstanding:
        lines.append("")
        lines.append("*Still open*")
        for entry in outstanding:
            lines.append(f"• {entry['at'][:10]}  {escape(description(entry), quote=False)}")
    return "\n".join(lines)
