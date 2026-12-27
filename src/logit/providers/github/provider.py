from logit.auth.credentials import credential
from logit.network import request
from logit.providers.account import AccountProvider
from logit.providers.changes import activity, issues, pages, repositories, timestamp


class GitHubProvider(AccountProvider):
    """Collect personal pull requests, reviews and issue events from GitHub."""

    name = "github"

    def configured(self):
        """Require both selected repositories and a usable local credential."""
        return bool(self.query.settings.get(self.name)) and super().configured()

    def activities(self, window, options):
        """Read GitHub activity using the configured repositories."""
        return collect(window, options)


def collect(window, config):
    """Match authored changes, merges and reviews to the authenticated GitHub user."""
    projects = repositories(config)
    auth = "Bearer " + credential("github")

    def get(path, **params):
        """Send an authenticated request relative to the GitHub API root."""
        return request("https://api.github.com/" + path, auth=auth, params=params)

    me = get("user")["id"]
    for project in projects:
        path = f"repos/{project}/pulls"
        for pr in pages(get, path, state="all", sort="updated", direction="desc"):
            if timestamp(pr["updated_at"]) < window.start:
                break
            if timestamp(pr["created_at"]) >= window.end:
                continue
            number = pr["number"]
            args = (window, "github", project, pr, number, pr["head"]["ref"], pr["html_url"])
            authored = (pr.get("user") or {}).get("id") == me
            if authored:
                yield from activity(*args)
            elif pr.get("merged_at") and window.start <= timestamp(pr["merged_at"]) < window.end:
                detail = get(f"{path}/{number}")
                if (detail.get("merged_by") or {}).get("id") == me:
                    yield from activity(*args, authored=False)
            for review in pages(get, f"{path}/{number}/reviews"):
                if (review.get("user") or {}).get("id") == me and review.get("submitted_at"):
                    label = review["state"].replace("_", " ").capitalize()
                    yield from activity(*args, review=review, label=label)
            for comment in pages(get, f"{path}/{number}/comments"):
                if (comment.get("user") or {}).get("id") == me:
                    # Inline comments and review submissions have different ID spaces.
                    item = dict(comment, id=f"comment/{comment['id']}")
                    yield from activity(*args, review=item, label="Review comment")
        if config.get("issues", True):
            yield from issues(window, "github", project, f"repos/{project}", get, me)
