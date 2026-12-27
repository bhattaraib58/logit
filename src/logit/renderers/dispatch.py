from logit.renderers import json, markdown, slack


def render(report, fmt):
    """Render daily activity and flag any incomplete sources."""
    if fmt == "json":
        return json.render(report)
    body = slack.render(report) if fmt == "slack" else markdown.render(report, fmt)
    missing = [name for name, ok in report["complete"].items() if not ok]
    warning = "Incomplete data for " + ", ".join(missing) if missing else ""
    return f"{warning}\n\n{body}" if warning else body
