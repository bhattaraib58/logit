import os
import keyring

from .network import SourceError


def vault(action, source, value=None):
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
            from .sources.jira import login
        else:
            from .oauth import login
        try:
            token = login() if source == "jira" else login(source)
        except EOFError:
            raise SourceError("Login requires an interactive terminal") from None
        if not token:
            raise SourceError("No token supplied")
        vault("set", source, token)
        print(f"Saved {source} login in the system keyring.")
