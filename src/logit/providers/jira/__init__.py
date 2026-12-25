import json
import re
from base64 import b64encode
from datetime import UTC, datetime, timedelta
from getpass import getpass
from uuid import UUID

from logit.auth.credentials import credential
from logit.domain import Activity, ActivityType
from logit.network import SourceError, request


def validate(site, projects):
    if not re.fullmatch(r"[a-zA-Z0-9-]+\.atlassian\.net", site):
        raise SourceError("Enter a Jira Cloud site such as team.atlassian.net")
    if not isinstance(projects, list) or not projects or not all(
        re.fullmatch("[A-Z][A-Z0-9_]*", key) for key in projects
    ):
        raise SourceError("Enter Jira project keys separated by commas, e.g. PAY,OPS")


def connect(config, token):
    site = config.get("site", "")
    validate(site, config.get("projects"))
    email = config.get("email")
    if not email or not token:
        raise SourceError("Jira email and API token are required")
    base = f"https://{site}"
    if config.get("scoped"):
        info = request(f"{base}/_edge/tenant_info")
        try:
            cloud_id = UUID(info["cloudId"])
        except (ValueError, KeyError, TypeError, AttributeError):
            raise SourceError("Could not identify this Jira Cloud site") from None
        base = f"https://api.atlassian.com/ex/jira/{cloud_id}"
    auth = b64encode(f"{email}:{token}".encode()).decode()

    def get(path, **params):
        return request(f"{base}/rest/api/3/{path}", auth="Basic " + auth, params=params)

    account = get("myself")
    if not isinstance(account, dict) or not account.get("accountId"):
        raise SourceError("Jira could not verify this account")
    return get, account["accountId"]


def project_filter(projects):
    return "project in (" + ", ".join(f'"{key}"' for key in projects) + ")"


def login():
    site = input("Jira Cloud site (team.atlassian.net): ").strip().lower().removeprefix("https://").rstrip("/")
    email = input("Atlassian account email: ").strip()
    keys = input("Project keys (e.g. PAY,OPS): ").upper()
    projects = list(dict.fromkeys(re.split(r"[,\s]+", keys.strip())))
    validate(site, projects)
    scoped = input("API token with scopes? [Y/n] ").strip().lower()
    if scoped not in ("", "yes", "y", "no", "n"):
        raise SourceError("Expected yes or no")
    config = dict(site=site, email=email, projects=projects, scoped=scoped not in ("no", "n"))
    token = getpass("Jira API token: ").strip()
    get, _ = connect(config, token)
    page = get("search/jql", jql=project_filter(projects), fields="summary", maxResults=1)
    if not isinstance(page, dict) or "issues" not in page:
        raise SourceError("Jira issue search could not be verified")
    if not page["issues"]:
        print("Jira returned no visible issues. Check your project keys and Browse Projects access.")
    return json.dumps({"config": config, "token": token})


def collect(window, config):
    token = credential("jira")
    # Older logins stored just the token and used the TOML profile.
    if token.startswith("{"):
        saved = json.loads(token)
        config, token = saved["config"], saved["token"]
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
