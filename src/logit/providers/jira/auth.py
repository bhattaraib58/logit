import re
from getpass import getpass

from logit.network import SourceError
from logit.providers.jira.client import connect, project_filter, validate, validate_site


def _required(prompt):
    """Ignore extra blank lines from clipboard pastes."""
    while not (value := input(prompt).strip()):
        print("This field is required. Please try again.")
    return value


def login():
    """Validate the account and return editable Jira settings."""
    while True:
        site = _required("Jira Cloud site (team.atlassian.net): ").lower().removeprefix("https://").rstrip("/")
        try:
            validate_site(site)
            break
        except SourceError as exc:
            print(exc)
    email = _required("Atlassian account email: ")
    while True:
        keys = _required("Project keys (e.g. PAY,OPS): ").upper()
        projects = list(dict.fromkeys(re.split(r"[,\s]+", keys)))
        try:
            validate(site, projects)
            break
        except SourceError as exc:
            print(exc)
    while (scoped := input("API token with scopes? [Y/n] ").strip().lower()) not in ("", "yes", "y", "no", "n"):
        print("Enter yes or no.")
    config = dict(site=site, email=email, projects=projects, scoped=scoped not in ("no", "n"))
    token = getpass("Jira API token: ").strip()
    get, _ = connect(config, token)
    page = get("search/jql", jql=project_filter(projects), fields="summary", maxResults=1)
    if not isinstance(page, dict) or "issues" not in page:
        raise SourceError("Jira issue search could not be verified")
    if not page["issues"]:
        print("Jira returned no visible issues. Check your project keys and Browse Projects access.")
    return {**config, "token": token}
