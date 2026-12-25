import json
from datetime import UTC, datetime, timedelta

from logit.auth.credentials import credential
from logit.domain import Activity, ActivityType, HealthStatus
from logit.network import SourceError
from logit.providers.account import AccountProvider
from logit.providers.jira.client import connect, project_filter


class JiraProvider(AccountProvider):
    name = "jira"

    def activities(self, window, options):
        return collect(window, options)


    async def health_check(self):
        import asyncio
        status = await super().health_check()
        if not status.ok:
            return status
        config, _ = await asyncio.to_thread(account, self.query.settings.get("jira", {}))
        count = len(config["projects"])
        return HealthStatus(True, f"Connected · {count} configured project{'s' if count != 1 else ''}")


def account(config):
    token = credential("jira")
    # Older logins stored just the token and used the TOML profile.
    if token.startswith("{"):
        saved = json.loads(token)
        config, token = saved["config"], saved["token"]
    return config, token


def collect(window, config):
    config, token = account(config)
    get, me = connect(config, token)
    site = config["site"]
    # Jira interprets JQL dates in the account zone. Apply exact UTC bounds below.
    since = window.start.date() - timedelta(days=1)
    until = window.end.date() + timedelta(days=2)
    query = (f"{project_filter(config['projects'])} AND status CHANGED "
             f"BY {json.dumps(me)} DURING ('{since}', '{until}')")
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
                    if not window.start <= at < window.end or (change.get("author") or {}).get("accountId") != me:
                        continue
                    for item in change["items"]:
                        if (item.get("fieldId") or item.get("field")) == "status":
                            title = f"{item['fromString']} → {item['toString']}"
                            yield Activity("jira", f"{key}/{change['id']}", at, title,
                                           issue["fields"]["summary"], key, link=f"https://{site}/browse/{key}",
                                           kind=ActivityType.TICKET_TRANSITION)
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
