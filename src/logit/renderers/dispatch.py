from logit.renderers import brief, json, markdown, slack


def render(report, fmt):
    """Route export formats while retaining both daily rows and summaries in JSON."""
    if "standup" in report and fmt != "json":
        return brief.render(report, fmt)
    if fmt == "slack":
        return slack.render(report)
    return json.render(report) if fmt == "json" else markdown.render(report, fmt)
