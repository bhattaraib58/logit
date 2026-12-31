"""Keep account details together in the active profile's private TOML file."""

from getpass import getpass

from rich.prompt import Prompt

from logit import paths
from logit.auth import state
from logit.network import SourceError
from logit.storage import snapshots


def _save(source, values):
    """Invalidate the previous account's history only after successful validation."""
    state.replace_login(source, values)
    snapshots.clear(source)
    action = "Saved" if values else "Removed"
    print(f"{action} {source} login {'in' if values else 'from'} {paths.config()}.")


def _code_host(source: str, options: dict) -> dict:
    """Collect the token and project selection together before committing either."""
    from logit.providers.changes import repositories, verify_access

    current = options.get("repositories", [])
    default = ", ".join(current) if isinstance(current, list) and all(isinstance(v, str) for v in current) else ""
    raw = Prompt.ask("Repositories (owner/project, comma-separated)", default=default)
    projects = list(repositories({"repositories": [value.strip() for value in raw.split(",")]}))
    token = getpass(f"{source} read-only token: ").strip()
    if not token:
        raise SourceError("No token supplied")
    verify_access(source, projects, token, issues=options.get("issues", True))
    return {"token": token, "repositories": projects}


def login(source: str, options: dict, *, use_ics: bool = False) -> None:
    """Connect a provider from setup or auth, saving only a verified login."""
    if use_ics:
        if source != "outlook":
            raise SourceError("ICS subscriptions are available only for Outlook")
        from logit.providers.outlook import ics

        print("Paste your published calendar link at the next prompt. Your input will be hidden.")
        url = getpass("Outlook ICS URL (hidden): ").strip()
        ics.validate(url)
        values = {"ics_url": url}
    elif source in ("github", "gitlab"):
        values = _code_host(source, options)
    elif source == "jira":
        from logit.providers.jira.auth import login as jira_login

        values = jira_login()
    else:
        from logit.auth.oauth import login as authorize
        from logit.auth.registration import registration

        values = registration(source, options)
        values["refresh_token"] = authorize(source, values)
        if not values["refresh_token"]:
            raise SourceError("No refresh token supplied")
    _save(source, values)


def manage(action: str, source: str, options: dict, *, use_ics: bool = False) -> None:
    """Log in, report credential presence or remove the active profile's login."""
    if action == "login":
        return login(source, options, use_ics=use_ics)
    if action == "logout":
        return _save(source, {})
    if source == "outlook" and options.get("ics_url"):
        print("ICS subscription saved")
    elif source == "outlook":
        print("Graph login saved" if state.token(source, options) else "No saved Graph login")
    else:
        print("Saved" if state.token(source, options) else "No saved account")
