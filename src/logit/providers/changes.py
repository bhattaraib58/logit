"""Shared pagination and authorship rules for code-host activity."""
import re
from datetime import UTC, datetime

from logit.domain import Activity, ActivityType
from logit.network import SourceError


def repositories(config):
    projects = config.get("repositories", [])
    if not isinstance(projects, list) or not projects:
        raise SourceError("Configure repositories in the provider's TOML section")
    for project in projects:
        if not isinstance(project, str) or not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)+", project):
            raise SourceError("Use repository names such as owner/project")
        if any(part in (".", "..") for part in project.split("/")):
            raise SourceError("Invalid repository name")
    return dict.fromkeys(projects)


def pages(get, path, **params):
    page = 1
    while True:
        rows = get(path, page=page, per_page=100, **params)
        if not isinstance(rows, list):
            raise SourceError("Unexpected repository response")
        yield from rows
        if len(rows) < 100:
            return
        page += 1


def timestamp(raw):
    return datetime.fromisoformat(raw).astimezone(UTC)


def activity(window, source, project, change, number, branch, link, *, review=None, label=""):
    """Reviews carry parent context even when the PR predates the selected range."""
    row = review or change
    time = row.get("submitted_at") or row["created_at"]
    at = timestamp(time)
    if not window.start <= at < window.end:
        return
    marker = "#" if source == "github" else "!"
    reference = f"{project}{marker}{number}"
    title = change["title"]
    native = reference
    kind = ActivityType.PULL_REQUEST
    if review:
        native += f"/review/{review['id']}"
        title = f"{label} · {title}"
        kind = ActivityType.CODE_REVIEW
    yield Activity(source, native, at, title, project, kind=kind, change_id=str(number),
                   branch=branch or "", link=link, references=(change["title"],))
