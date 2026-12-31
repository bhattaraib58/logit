"""Keep account details together in the active profile's private TOML file."""

from getpass import getpass

from logit import paths, settings_file
from logit.network import SourceError
from logit.storage import snapshots


def vault(action, source, value=None):
    """Read or update a single credential, including rotated OAuth tokens."""
    field = {"google": "refresh_token", "outlook": "refresh_token", "outlook_ics": "ics_url"}.get(source, "token")
    name = "outlook" if source == "outlook_ics" else source
    if action == "get":
        token = settings_file.section(name).get(field)
        if token is not None and not isinstance(token, str):
            raise SourceError(f"Expected a string for {name}.{field}")
        return token
    if action != "set":
        raise ValueError("Expected get or set")
    settings_file.update(name, {field: value})


def credential(source):
    """Require a saved credential for the selected account."""
    token = vault("get", source)
    if not token:
        raise SourceError(f"Run logit auth login {source}")
    return token


def _save(source, values):
    """Invalidate the previous account's history only after successful validation."""
    snapshots.clear(source)
    settings_file.update(source, values)
    print(f"Saved {source} login in {paths.config()}.")


def login_ics() -> None:
    """Validate a private subscription before replacing the saved Outlook login."""
    from logit.providers.outlook import ics

    url = getpass("Outlook ICS URL (hidden): ").strip()
    if not ics.download(url).strip().startswith("BEGIN:VCALENDAR"):
        raise SourceError("Expected an ICS feed")
    _save("outlook", {"ics_url": url, "refresh_token": None})


def _login(source: str) -> None:
    """Collect and verify account details before changing the saved login."""
    if source in ("github", "gitlab"):
        values = {"token": getpass(f"{source} read-only token: ").strip()}
    elif source == "jira":
        from logit.providers.jira.auth import login

        values = login()
    else:
        from logit.auth.oauth import login as authorize
        from logit.auth.registration import registration

        values = registration(source)
        values["refresh_token"] = authorize(source, values)
        if source == "outlook":
            values["ics_url"] = None
    if not (values.get("token") or values.get("refresh_token")):
        raise SourceError("No token supplied")
    _save(source, values)


def manage(action: str, source: str) -> None:
    """Log in, report credential presence or remove the active profile's login."""
    if action == "login":
        return _login(source)
    if action == "logout":
        snapshots.clear(source)
        fields = {"google": ["refresh_token"], "outlook": ["refresh_token", "ics_url"]}.get(source, ["token"])
        settings_file.update(source, dict.fromkeys(fields))
        print(f"Removed {source} login from {paths.config()}.")
    elif source == "outlook" and vault("get", "outlook_ics"):
        print("ICS subscription saved")
    elif source == "outlook":
        print("Graph login saved" if vault("get", source) else "No saved Graph login")
    else:
        print("Saved" if vault("get", source) else "No saved account")
