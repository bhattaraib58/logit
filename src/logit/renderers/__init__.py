from . import json, markdown


def render(report, fmt):
    return json.render(report) if fmt == "json" else markdown.render(report, fmt)
