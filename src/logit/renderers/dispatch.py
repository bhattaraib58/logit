from logit.renderers import brief, json, markdown, slack


def render(report, fmt):
    """Route export formats while retaining both daily rows and summaries in JSON."""
    if "standup" in report and fmt != "json":
        return brief.render(report, fmt)
    if fmt == "json":
        return json.render(report)
    body = slack.render(report) if fmt == "slack" else markdown.render(report, fmt)
    warning = brief.warning(report)
    return f"{warning}\n\n{body}" if warning else body
