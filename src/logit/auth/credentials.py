import os
from contextvars import ContextVar
from getpass import getpass

import keyring
from keyring.backends.chainer import ChainerBackend

from logit import profiles
from logit.auth import file_store
from logit.network import SourceError
from logit.storage import snapshots

BACKENDS = ("auto", "keyring", "file", "env")
selected = ContextVar("credential_backend", default="auto")
HELP = "Cannot access the system keyring. Set LOGIT_AUTH_BACKEND=env or choose storage in logit setup."


def backend():
    """Resolve the process override before the profile's saved backend."""
    return os.getenv("LOGIT_AUTH_BACKEND") or selected.get()


def configure(options):
    """Validate both selections and bind the profile choice to this invocation."""
    if not isinstance(options, dict) or options.get("backend", "auto") not in BACKENDS:
        raise ValueError("Choose auto, keyring, file or env for auth.backend")
    selected.set(options.get("backend", "auto"))
    if backend() not in BACKENDS:
        raise ValueError("Invalid LOGIT_AUTH_BACKEND. Choose auto, keyring, file or env")


def storage_label():
    """Describe the active credential store without revealing its contents."""
    return {"file": "plaintext secrets.toml", "env": "environment variables"}.get(backend(), "system keyring")


def native():
    # A third-party keyring plugin can use plaintext. Only use native stores.
    """Choose a supported OS keyring, refusing unknown or plaintext plugins."""
    driver = keyring.get_keyring()
    choices = driver.backends if isinstance(driver, ChainerBackend) else [driver]
    modules = {f"keyring.backends.{name}" for name in ("macOS", "Windows", "SecretService", "kwallet", "libsecret")}
    for candidate in choices:
        if ".".join(type(candidate).__module__.split(".")[:3]) in modules:
            return candidate
    raise SourceError(HELP)


def diagnose():
    """Check the selected store without printing or changing account credentials."""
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
    """Read, save or delete one profile-scoped secret in the selected store."""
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
    """Prefer a token supplied for this process over an existing saved login."""
    token = os.getenv(f"LOGIT_{source.upper()}_TOKEN") or vault("get", source)
    if not token:
        if backend() == "env":
            raise SourceError(f"Set LOGIT_{source.upper()}_TOKEN in your environment")
        raise SourceError(f"Run logit auth login {source}")
    return token


def _environment(action: str, source: str, variable: str) -> None:
    """Explain shell-managed credentials without attempting to modify the parent process."""
    if action == "status":
        present = os.getenv(variable) or (source == "outlook" and os.getenv("OUTLOOK_ICS_URL"))
        print("Configured in environment" if present else "No environment credential")
        return
    hint = variable + (" or OUTLOOK_ICS_URL" if source == "outlook" else "")
    if action == "logout":
        snapshots.clear(source)
        raise SourceError(f"Unset {hint} in your shell to log out.")
    raise SourceError(f"Set {hint} in your shell. Environment mode does not save logins.")


def _outlook_feed(action: str) -> None:
    """Check or remove the saved subscription independently of the Graph account."""
    from logit.providers.outlook.ics import subscription

    if subscription(include_saved=False):
        print("Outlook feed configured externally. Remove OUTLOOK_ICS_URL to disable it.")
    if vault("get", "outlook_ics"):
        if action == "logout":
            vault("delete", "outlook_ics")
        else:
            print("ICS subscription saved")


def login_ics() -> None:
    """Validate a private subscription before replacing the saved URL."""
    from logit.providers.outlook import ics

    if backend() == "env":
        raise SourceError("Set OUTLOOK_ICS_URL in your shell. Environment mode does not save subscriptions.")
    if ics.outlook_setting("OUTLOOK_ICS_URL") is not None:
        raise SourceError("Remove OUTLOOK_ICS_URL from your shell or .env before saving a subscription.")
    if os.getenv("LOGIT_OUTLOOK_TOKEN"):
        raise SourceError("Unset LOGIT_OUTLOOK_TOKEN before saving a subscription.")
    url = getpass("Outlook ICS URL (hidden): ").strip()
    if not ics.download(url).strip().startswith("BEGIN:VCALENDAR"):
        raise SourceError("Expected an ICS feed")
    snapshots.clear("outlook")
    vault("set", "outlook_ics", url)
    print(f"Saved Outlook subscription in {storage_label()}.")


def _login(source: str) -> None:
    """Check the store before prompting and keep the previous login if authorization fails."""
    vault("get", source)
    try:
        if source in ("github", "gitlab"):
            token = getpass(f"{source} read-only token: ").strip()
        elif source == "jira":
            from logit.providers.jira.auth import login as jira_login

            token = jira_login()
        else:
            from logit.auth.oauth import login as oauth_login

            token = oauth_login(source)
    except EOFError:
        raise SourceError("Login requires an interactive terminal") from None
    if not token:
        raise SourceError("No token supplied")
    # Keyring credentials are excluded from scope hashes. Clear the old account's
    # snapshots before the new account can read them under the same scope.
    snapshots.clear(source)
    vault("set", source, token)
    print(f"Saved {source} login in {storage_label()}.")


def manage(action: str, source: str) -> None:
    """Log in, report credential presence or remove the selected profile's login."""
    variable = f"LOGIT_{source.upper()}_TOKEN"
    if backend() == "env":
        return _environment(action, source, variable)
    if os.getenv(variable):
        print(f"{variable} overrides saved credentials.")
    if action == "login":
        return _login(source)
    if action == "logout":
        snapshots.clear(source)
    if source == "outlook":
        _outlook_feed(action)
    saved = vault("get", source)
    if action == "logout":
        if saved:
            vault("delete", source)
    elif source == "outlook":
        print("Graph login saved" if saved else "No saved Graph login")
    else:
        print("Saved" if saved else "No saved account")
