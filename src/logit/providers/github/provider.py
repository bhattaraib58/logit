from logit.auth.credentials import credential
from logit.network import request
from logit.providers.account import AccountProvider
from logit.providers.changes import activity, pages, repositories, timestamp


class GitHubProvider(AccountProvider):
    name = "github"

    def configured(self):
        return bool(self.query.settings.get(self.name)) and super().configured()

    def activities(self, window, options):
        return collect(window, options)


def collect(window, config):
    projects = repositories(config)
    auth = "Bearer " + credential("github")

    def get(path, **params):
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
            if (pr.get("user") or {}).get("id") == me:
                yield from activity(*args)
            for review in pages(get, f"{path}/{number}/reviews"):
                if (review.get("user") or {}).get("id") == me and review.get("submitted_at"):
                    label = review["state"].replace("_", " ").capitalize()
                    yield from activity(*args, review=review, label=label)
