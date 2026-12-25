import os
from contextvars import ContextVar
from getpass import getpass

import keyring

from logit import profiles
from logit.auth import file_store
from logit.network import SourceError
from logit.storage import snapshots


BACKENDS = ("auto", "keyring", "file", "env")
selected = ContextVar("credential_backend", default="auto")
HELP = "Cannot access the system keyring. Set LOGIT_AUTH_BACKEND=env or choose storage in logit setup."


def backend():
    return os.getenv("LOGIT_AUTH_BACKEND") or selected.get()


def configure(options):
    if not isinstance(options, dict) or options.get("backend", "auto") not in BACKENDS:
        raise ValueError("Choose auto, keyring, file or env for auth.backend")
    selected.set(options.get("backend", "auto"))
    if backend() not in BACKENDS:
        raise ValueError("Invalid LOGIT_AUTH_BACKEND. Choose auto, keyring, file or env")


def storage_label():
    return {"file": "plaintext secrets.toml", "env": "environment variables"}.get(backend(), "system keyring")


def native():
    # A third-party keyring plugin can use plaintext. Only use native stores.
    driver = keyring.get_keyring()
    choices = driver.backends if type(driver).__module__ == "keyring.backends.chainer" else [driver]
    modules = {f"keyring.backends.{name}" for name in ("macOS", "Windows", "SecretService", "kwallet", "libsecret")}
    for candidate in choices:
        if ".".join(type(candidate).__module__.split(".")[:3]) in modules:
            return candidate
    raise SourceError(HELP)


def diagnose():
    if backend() == "env":
        return "Environment variables only"
    if backend() == "file":
        file_store.access("get", "diagnostic")
        return "Plaintext file (secrets.toml)"
    try:
        driver = native()
        return "System keyring (" + type(driver).__module__.split(".")[-1] + ")"
    except Exception:
        raise SourceError(HELP) from None


def vault(action, source, value=None):
    if backend() == "env":
        if action != "get":
            raise SourceError("Environment mode cannot save credentials. Set tokens in the environment.")
        return None
    if backend() == "file":
        return file_store.access(action, source, value)
    try:
        driver = native()
        service = "logit.standup" + ("." + profiles.name() if profiles.name() else "")
        if action == "set":
            driver.set_password(service, source, value)
        elif action == "delete":
            driver.delete_password(service, source)
        else:
            return driver.get_password(service, source)
    except Exception:
        raise SourceError(HELP) from None


def credential(source):
    token = os.getenv(f"LOGIT_{source.upper()}_TOKEN") or vault("get", source)
    if not token:
        if backend() == "env":
            raise SourceError(f"Set LOGIT_{source.upper()}_TOKEN in your environment")
        raise SourceError(f"Run logit auth login {source}")
    return token


def manage(action, source):
    variable = f"LOGIT_{source.upper()}_TOKEN"
    if backend() == "env":
        if action == "status":
            present = os.getenv(variable) or (source == "outlook" and os.getenv("OUTLOOK_ICS_URL"))
            print("Configured in environment" if present else "No environment credential")
            return
        hint = variable + (" or OUTLOOK_ICS_URL" if source == "outlook" else "")
        if action == "logout":
            snapshots.clear(source)
            raise SourceError(f"Unset {hint} in your shell to log out.")
        raise SourceError(f"Set {hint} in your shell. Environment mode does not save logins.")
    if os.getenv(variable):
        print(f"{variable} overrides saved credentials.")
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
        print(f"Saved {source} login in {storage_label()}.")
