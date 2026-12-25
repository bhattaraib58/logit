from urllib.parse import quote

from logit.auth.credentials import credential
from logit.network import request
from logit.providers.account import AccountProvider
from logit.providers.changes import activity, pages, repositories


class GitLabProvider(AccountProvider):
    name = "gitlab"

    def configured(self):
        return bool(self.query.settings.get(self.name)) and super().configured()

    def activities(self, window, options):
        return collect(window, options)


def collect(window, config):
    projects = repositories(config)
    auth = "Bearer " + credential("gitlab")

    def get(path, **params):
        return request("https://gitlab.com/api/v4/" + path, auth=auth, params=params)

    me = get("user")["id"]
    for project in projects:
        path = f"projects/{quote(project, safe='')}/merge_requests"
        for mr in pages(get, path, scope="all", state="all", updated_after=window.start.isoformat(),
                        created_before=window.end.isoformat()):
            number = mr["iid"]
            args = (window, "gitlab", project, mr, number, mr["source_branch"], mr["web_url"])
            if mr["author"]["id"] == me:
                yield from activity(*args)
            for note in pages(get, f"{path}/{number}/notes"):
                if (not note["system"] and note["author"]["id"] == me
                        and (note.get("type") == "DiffNote" or note.get("position"))):
                    yield from activity(*args, review=note, label="Diff comment")
