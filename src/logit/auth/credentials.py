"""Keep account details together in the active profile's private TOML file."""

from getpass import getpass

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


def login_ics() -> None:
    """Validate a private subscription before replacing the saved Outlook login."""
    from logit.providers.outlook import ics

    url = getpass("Outlook ICS URL (hidden): ").strip()
    if not ics.download(url).strip().startswith("BEGIN:VCALENDAR"):
        raise SourceError("Expected an ICS feed")
    _save("outlook", {"ics_url": url})


def _login(source: str, options: dict) -> None:
    """Collect and verify account details before changing the saved login."""
    if source in ("github", "gitlab"):
        values = {"token": getpass(f"{source} read-only token: ").strip()}
    elif source == "jira":
        from logit.providers.jira.auth import login

        values = login()
    else:
        from logit.auth.oauth import login as authorize
        from logit.auth.registration import registration

        values = registration(source, options)
        values["refresh_token"] = authorize(source, values)
    if not (values.get("token") or values.get("refresh_token")):
        raise SourceError("No token supplied")
    _save(source, values)


def manage(action: str, source: str, options: dict) -> None:
    """Log in, report credential presence or remove the active profile's login."""
    if action == "login":
        return _login(source, options)
    if action == "logout":
        return _save(source, {})
    if source == "outlook" and options.get("ics_url"):
        print("ICS subscription saved")
    elif source == "outlook":
        print("Graph login saved" if state.token(source, options) else "No saved Graph login")
    else:
        print("Saved" if state.token(source, options) else "No saved account")
