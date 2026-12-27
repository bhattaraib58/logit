from urllib.parse import quote

from logit.auth.credentials import credential
from logit.network import request
from logit.providers.account import AccountProvider
from logit.providers.changes import activity, issues, pages, repositories


class GitLabProvider(AccountProvider):
    """Collect personal merge requests, reviews and issue events from GitLab."""

    name = "gitlab"

    def configured(self):
        """Require both selected projects and a usable local credential."""
        return bool(self.query.settings.get(self.name)) and super().configured()

    def activities(self, window, options):
        """Read GitLab activity using the configured projects."""
        return collect(window, options)


def collect(window, config):
    """Attribute merge events and review notes to the authenticated GitLab user."""
    projects = repositories(config)
    auth = "Bearer " + credential("gitlab")

    def get(path, **params):
        """Send an authenticated request relative to the GitLab API root."""
        return request("https://gitlab.com/api/v4/" + path, auth=auth, params=params)

    me = get("user")["id"]
    for project in projects:
        path = f"projects/{quote(project, safe='')}/merge_requests"
        for mr in pages(
            get,
            path,
            scope="all",
            state="all",
            updated_after=window.start.isoformat(),
            created_before=window.end.isoformat(),
        ):
            number = mr["iid"]
            args = (window, "gitlab", project, mr, number, mr["source_branch"], mr["web_url"])
            authored = mr["author"]["id"] == me
            if authored or (mr.get("merge_user") or mr.get("merged_by") or {}).get("id") == me:
                yield from activity(*args, authored=authored)
            for note in pages(get, f"{path}/{number}/notes"):
                if (note.get("author") or {}).get("id") != me:
                    continue
                if note["system"]:
                    # Only recognize explicit system actions, never classify user prose.
                    label = SYSTEM_ACTIONS.get(note.get("body", "").strip().casefold())
                    if not label:
                        continue
                else:
                    label = (
                        "Diff comment" if note.get("type") == "DiffNote" or note.get("position") else "Review comment"
                    )
                yield from activity(*args, review=note, label=label)
        if config.get("issues", True):
            yield from issues(window, "gitlab", project, path.rsplit("/", 1)[0], get, me)


SYSTEM_ACTIONS = {
    "approved this merge request": "Approved",
    "requested changes": "Changes requested",
    "requested changes on this merge request": "Changes requested",
    "unapproved this merge request": "Approval withdrawn",
}
