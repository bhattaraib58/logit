import asyncio
import json
from datetime import UTC, datetime, timedelta

from logit.auth.credentials import credential
from logit.domain import Activity, ActivityType, HealthStatus
from logit.network import SourceError
from logit.providers.account import AccountProvider
from logit.providers.jira.client import connect, project_filter


class JiraProvider(AccountProvider):
    """Report transitions made by the configured Jira Cloud user."""

    name = "jira"

    def activities(self, window, options):
        """Read the account's status transitions for this window."""
        return collect(window, options)

    async def health_check(self):
        """Verify issue access and count configured projects without printing their names."""
        status = await super().health_check()
        if not status.ok:
            return status
        config, _ = await asyncio.to_thread(account, self.query.settings.get("jira", {}))
        count = len(config["projects"])
        return HealthStatus(True, f"Connected · {count} configured project{'s' if count != 1 else ''}")


def account(config):
    """Accept both saved account bundles and legacy token-only credentials."""
    token = credential("jira")
    # Older logins stored just the token and used the TOML profile.
    if token.startswith("{"):
        saved = json.loads(token)
        config, token = saved["config"], saved["token"]
    return config, token


def _issues(get, window, projects, account_id):
    """Find candidate issues using Jira's cursor-based search pagination."""
    # Jira interprets JQL in the account zone. Widen the search, then filter exact instants.
    since = window.start.date() - timedelta(days=1)
    until = window.end.date() + timedelta(days=2)
    query = f"{project_filter(projects)} AND status CHANGED BY {json.dumps(account_id)} DURING ('{since}', '{until}')"
    params = {"jql": query, "fields": "summary", "maxResults": 100}
    while True:
        page = get("search/jql", **params)
        yield from page["issues"]
        token = page.get("nextPageToken")
        if not token:
            return
        if token == params.get("nextPageToken"):
            raise SourceError("Repeated Jira page")
        params["nextPageToken"] = token


def _changes(get, key: str):
    """Read an issue's complete changelog, which uses offsets rather than search tokens."""
    offset = 0
    while True:
        history = get(f"issue/{key}/changelog", startAt=offset, maxResults=100)
        yield from history["values"]
        offset += len(history["values"])
        if history.get("isLast") or offset >= history["total"]:
            return
        if not history["values"]:
            raise SourceError("Incomplete Jira history")


def collect(window, config):
    """Emit only status changes made by the authenticated account within the window."""
    config, token = account(config)
    get, me = connect(config, token)
    for issue in _issues(get, window, config["projects"], me):
        key = issue["key"]
        for change in _changes(get, key):
            at = datetime.fromisoformat(change["created"]).astimezone(UTC)
            author = (change.get("author") or {}).get("accountId")
            if not window.start <= at < window.end or author != me:
                continue
            for item in change["items"]:
                if (item.get("fieldId") or item.get("field")) != "status":
                    continue
                yield Activity(
                    "jira",
                    f"{key}/{change['id']}",
                    at,
                    f"{item['fromString']} → {item['toString']}",
                    issue["fields"]["summary"],
                    key,
                    link=f"https://{config['site']}/browse/{key}",
                    kind=ActivityType.TICKET_TRANSITION,
                )
