import re
from base64 import b64encode
from uuid import UUID

from logit.network import SourceError, request


def validate_site(site):
    """Check the Jira Cloud hostname before requesting credentials."""
    if not re.fullmatch(r"[a-zA-Z0-9-]+\.atlassian\.net", site):
        raise SourceError("Enter a Jira Cloud site such as team.atlassian.net")


def validate(site, projects):
    """Validate the site and project keys before building requests."""
    validate_site(site)
    if (
        not isinstance(projects, list)
        or not projects
        or not all(re.fullmatch("[A-Z][A-Z0-9_]*", key) for key in projects)
    ):
        raise SourceError("Enter Jira project keys separated by commas, e.g. PAY,OPS")


def connect(config, token):
    """Verify the account and return an authenticated API reader and user ID."""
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
        """Send a read-only request to the selected Jira site's REST API."""
        return request(f"{base}/rest/api/3/{path}", auth="Basic " + auth, params=params)

    account = get("myself")
    if not isinstance(account, dict) or not account.get("accountId"):
        raise SourceError("Jira could not verify this account")
    return get, account["accountId"]


def project_filter(projects):
    """Build the JQL project clause from validated project keys."""
    return "project in (" + ", ".join(f'"{key}"' for key in projects) + ")"
