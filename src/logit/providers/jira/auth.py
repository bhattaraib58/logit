import json
import re
from getpass import getpass

from logit.network import SourceError
from logit.providers.jira.client import connect, project_filter, validate


def login():
    """Validate the selected projects and token before serializing the account for storage."""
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
