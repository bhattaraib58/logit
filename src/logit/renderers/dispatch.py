from logit.renderers import json, markdown, slack


def render(report, fmt, *, show_time=True):
    """Render daily activity and flag any incomplete sources."""
    if fmt == "json":
        return json.render(report)
    body = (
        slack.render(report, show_time=show_time)
        if fmt == "slack"
        else markdown.render(report, fmt, show_time=show_time)
    )
    missing = [name for name, ok in report["complete"].items() if not ok]
    warning = "Incomplete data for " + ", ".join(missing) if missing else ""
    return f"{warning}\n\n{body}" if warning else body
