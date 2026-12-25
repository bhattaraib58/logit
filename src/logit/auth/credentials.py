import os
from getpass import getpass

import keyring

from logit import profiles
from logit.network import SourceError
from logit.storage import snapshots


def vault(action, source, value=None):
    try:
        service = "logit.standup" + ("." + profiles.name() if profiles.name() else "")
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
    if action == "logout":
        snapshots.clear(source)
    if source == "outlook" and action in ("status", "logout"):
        from logit.providers.outlook.ics import subscription
        if subscription(include_saved=False):
            print("Outlook feed configured externally. Remove OUTLOOK_ICS_URL to disable it.")
        if vault("get", "outlook_ics"):
            if action == "logout":
                vault("delete", "outlook_ics")
            else:
                print("ICS subscription saved")
        if action == "status":
            print("Graph login saved" if vault("get", source) else "No saved Graph login")
            return
    if action == "status":
        print("Saved" if vault("get", source) else "No saved account")
    elif action == "logout":
        if vault("get", source):
            vault("delete", source)
    else:
        vault("get", source)
        try:
            if source in ("github", "gitlab"):
                token = getpass(f"{source} read-only token: ").strip()
            elif source == "jira":
                from logit.providers.jira.auth import login
                token = login()
            else:
                from logit.auth.oauth import login
                token = login(source)
        except EOFError:
            raise SourceError("Login requires an interactive terminal") from None
        if not token:
            raise SourceError("No token supplied")
        snapshots.clear(source)
        vault("set", source, token)
        print(f"Saved {source} login in the system keyring.")
