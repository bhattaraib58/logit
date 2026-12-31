"""Shared pagination and authorship rules for code-host activity."""

import re
from datetime import UTC, datetime
from urllib.parse import quote

from logit.domain import Activity, ActivityType
from logit.network import SourceError, request, session


def repositories(config):
    """Validate and deduplicate repository paths before using them in API URLs."""
    projects = config.get("repositories", [])
    if not isinstance(projects, list) or not projects:
        raise SourceError("Configure repositories in the provider's TOML section")
    for project in projects:
        if not isinstance(project, str) or not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)+", project):
            raise SourceError("Use repository names such as owner/project")
        if any(part in (".", "..") for part in project.split("/")):
            raise SourceError("Invalid repository name")
    return dict.fromkeys(projects)


def verify_access(source, projects, token, *, issues):
    """Check identity and read access to each configured activity endpoint."""
    github = source == "github"
    api = "https://api.github.com" if github else "https://gitlab.com/api/v4"
    auth = "Bearer " + token
    with session():
        user = request(f"{api}/user", auth=auth)
        if not isinstance(user, dict) or not user.get("id"):
            raise SourceError(f"Could not verify the {source} account")
        for project in projects:
            path = f"repos/{project}" if github else f"projects/{quote(project, safe='')}"
            resources = ["pulls" if github else "merge_requests"]
            if issues:
                resources.append("issues")
            for resource in resources:
                try:
                    page = request(f"{api}/{path}/{resource}", auth=auth, params={"per_page": 1})
                except SourceError as exc:
                    raise SourceError(f"Cannot read {project} {resource}: {exc}") from None
                if not isinstance(page, list):
                    raise SourceError(f"Unexpected response for {project} {resource}")


def pages(get, path, **params):
    """Yield each page of a code-host list endpoint until the last partial page."""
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
    """Convert an API timestamp to an aware UTC instant."""
    return datetime.fromisoformat(raw).astimezone(UTC)


def activity(window, source, project, change, number, branch, link, *, review=None, label="", authored=True):
    """Reviews carry parent context even when the PR predates the selected range."""
    row = review or change
    time = row.get("submitted_at") or row["created_at"]
    at = timestamp(time)
    marker = "#" if source == "github" else "!"
    native = f"{project}{marker}{number}"
    title = change["title"]
    kind = ActivityType.PULL_REQUEST
    if review:
        native += f"/review/{review['id']}"
        title = f"{label} · {title}"
        kind = ActivityType.CODE_REVIEW

    def event(identity, when, subject):
        """Build a review, opening or merge with the parent change's branch and title."""
        return Activity(
            source,
            identity,
            when,
            subject,
            project,
            kind=kind,
            change_id=str(number),
            branch=branch or "",
            link=link,
            references=(change["title"],),
        )

    if (review or authored) and window.start <= at < window.end:
        yield event(native, at, title if review else f"Opened · {title}")
    if not review and change.get("merged_at"):
        merged = timestamp(change["merged_at"])
        if window.start <= merged < window.end:
            verb = "Merged" if authored else "Merged another author’s change"
            yield event(native + "/merged", merged, f"{verb} · {title}")


def issues(window, source, project, base, get, me):
    """Opening belongs to the author. Closing belongs to the actor, even after a reopen."""
    github = source == "github"
    path = base + "/issues"
    since = window.start.isoformat()
    params = (
        {"since": since}
        if github
        else {"scope": "all", "updated_after": since, "created_before": window.end.isoformat()}
    )
    for issue in pages(get, path, state="all", **params):
        if "pull_request" in issue:
            continue
        opened = timestamp(issue["created_at"])
        if opened >= window.end:
            continue
        number = issue["number" if github else "iid"]
        key = f"{project}#{number}"
        link = issue["html_url" if github else "web_url"]
        author = (issue.get("user" if github else "author") or {}).get("id")

        def issue_event(suffix, at, action):
            """Keep issue identifiers and references consistent across opening and closing events."""
            return Activity(
                source,
                f"{key}/{suffix}",
                at,
                f"{action} · {issue['title']}",
                project,
                kind=ActivityType.ISSUE,
                link=link,
                change_id=str(number),
                references=(key,),
            )

        if author == me and opened >= window.start:
            yield issue_event("opened", opened, "Opened")
        suffix = "events" if github else "resource_state_events"
        for event in pages(get, f"{path}/{number}/{suffix}"):
            actor = (event.get("actor" if github else "user") or {}).get("id")
            if actor != me or event.get("event" if github else "state") != "closed":
                continue
            closed = timestamp(event["created_at"])
            if window.start <= closed < window.end:
                yield issue_event(f"closed/{event['id']}", closed, "Closed")
