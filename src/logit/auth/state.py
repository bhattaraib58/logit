"""Account rules over the provider tables loaded once for the current command."""

from hashlib import sha256

from logit import settings_file
from logit.network import SourceError

CALENDARS = ("google", "outlook")
OAUTH_FIELDS = ("refresh_token", "client_id", "client_secret", "tenant_id", "ics_url")
HISTORY_FIELDS = ("history_id", "refresh_digest")


def validate(source: str, options: dict) -> None:
    """Reject malformed account tables before discovery, reporting or setup."""
    if not isinstance(options, dict):
        raise ValueError(f"Expected a [{source}] table in config.toml")
    for key in ("token", *OAUTH_FIELDS, *HISTORY_FIELDS):
        if key in options and not isinstance(options[key], str):
            raise ValueError(f"Expected a string for {source}.{key}")


def replace_login(source: str, values: dict) -> None:
    """Replace a login or clear it with an empty mapping, retaining user preferences."""
    fields = ["refresh_token", *HISTORY_FIELDS] if source in CALENDARS else ["token"]
    if source == "outlook":
        fields.append("ics_url")
    settings_file.update(source, {**dict.fromkeys(fields), **values})


def token(source: str, options: dict) -> str:
    """Read the current profile's token without reloading its settings."""
    key = "refresh_token" if source in CALENDARS else "token"
    return options.get(key, "")


def credential(source: str, options: dict) -> str:
    """Require a credential for an explicitly requested provider."""
    value = token(source, options)
    if not value:
        raise SourceError(f"Run logit auth login {source}")
    return value


def configured(source: str, options: dict) -> bool:
    """Decide which connected accounts to include during automatic discovery."""
    if source == "outlook" and options.get("ics_url"):
        return True
    if source in ("github", "gitlab") and not options.get("repositories"):
        return False
    return bool(token(source, options))


def _history_id(options: dict) -> str:
    """Carry history across refreshes, but isolate a manually replaced token."""
    digest = sha256(options["refresh_token"].encode()).hexdigest()
    if options.get("refresh_digest") == digest and options.get("history_id"):
        return options["history_id"]
    return digest


def cache_options(source: str, options: dict) -> dict:
    """Keep the account and report filters stable across provider-issued rotations."""
    if source not in CALENDARS or not options.get("refresh_token"):
        return options
    scope = options.copy()
    scope["history_id"] = _history_id(options)
    del scope["refresh_token"]
    scope.pop("refresh_digest", None)
    return scope


def rotate(source: str, options: dict, replacement: str) -> None:
    """Commit a rotation only if its original sign-in is still active."""
    if not isinstance(replacement, str) or not replacement.strip():
        raise SourceError("Invalid refresh token returned by provider")
    expected = {key: options.get(key) for key in OAUTH_FIELDS}
    changes = {
        "history_id": _history_id(options),
        "refresh_digest": sha256(replacement.encode()).hexdigest(),
        "refresh_token": replacement,
    }
    settings_file.update(source, changes, expected=expected)
    # A sync may fetch several disjoint date ranges in the same worker.
    options.update(changes)
