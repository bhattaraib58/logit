import os
from getpass import getpass

from .network import SourceError


def vault(action, source, value=None):
    try:
        import keyring
    except ImportError:
        raise SourceError("Use uv run --with keyring logit for saved accounts") from None
    try:
        service = "logit.standup"
        if action == "set":
            keyring.set_password(service, source, value)
        elif action == "delete":
            keyring.delete_password(service, source)
        else:
            return keyring.get_password(service, source)
    except Exception:
        raise SourceError("Cannot access the system keyring") from None


def credential(source):
    token = os.getenv(f"LOGIT_{source.upper()}_TOKEN") or vault("get", source)
    if not token:
        raise SourceError(f"Run logit auth login {source}")
    return token


def manage(action, source):
    if action == "status":
        print("Saved" if vault("get", source) else "No saved account")
    elif action == "logout":
        if vault("get", source):
            vault("delete", source)
    else:
        vault("get", source)
        if source == "jira":
            token = getpass("Jira API token: ")
        else:
            from .oauth import login
            token = login(source)
        if not token:
            raise SourceError("No token supplied")
        vault("set", source, token)
