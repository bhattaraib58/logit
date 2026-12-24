import re
from base64 import b64encode
from datetime import UTC, datetime, timedelta

from ..credentials import credential
from ..domain import Activity
from ..network import SourceError, request


def collect(window, config):
    site = config.get("site", "")
    projects = config.get("projects", [])
    email = config.get("email")
    if not (re.fullmatch(r"[a-zA-Z0-9-]+\.atlassian\.net", site) and email
            and isinstance(projects, list) and projects
            and all(re.fullmatch("[A-Z][A-Z0-9_]*", p) for p in projects)):
        raise SourceError("Configure Jira site, email and project keys")
    auth = b64encode(f"{email}:{credential('jira')}".encode()).decode()

    def get(path, **params):
        return request(f"https://{site}/rest/api/3/{path}", auth="Basic " + auth, params=params)

    me = get("myself")["accountId"]
    since = window.start.date() - timedelta(days=1)
    query = f"project in ({','.join(projects)}) AND status CHANGED AFTER '{since}'"
    params = {"jql": query, "fields": "summary", "maxResults": 100}
    while True:
        page = get("search/jql", **params)
        for issue in page["issues"]:
            key = issue["key"]
            offset = 0
            while True:
                history = get(f"issue/{key}/changelog", startAt=offset, maxResults=100)
                for change in history["values"]:
                    at = datetime.fromisoformat(change["created"]).astimezone(UTC)
                    if not window.start <= at < window.end or change.get("author", {}).get("accountId") != me:
                        continue
                    for item in change["items"]:
                        if (item.get("fieldId") or item.get("field")) == "status":
                            title = f"{item['fromString']} → {item['toString']}"
                            yield Activity("jira", f"{key}/{change['id']}", at, title,
                                           issue["fields"]["summary"], key, link=f"https://{site}/browse/{key}")
                offset += len(history["values"])
                if history.get("isLast") or offset >= history["total"]:
                    break
                if not history["values"]:
                    raise SourceError("Incomplete Jira history")
        token = page.get("nextPageToken")
        if not token:
            break
        if token == params.get("nextPageToken"):
            raise SourceError("Repeated Jira page")
        params["nextPageToken"] = token
