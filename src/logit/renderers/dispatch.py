from logit.renderers import json, markdown, slack


def render(report, fmt):
    if fmt == "slack":
        return slack.render(report)
    return json.render(report) if fmt == "json" else markdown.render(report, fmt)
