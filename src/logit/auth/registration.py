"""Resolve calendar registrations and local overrides without starting an OAuth flow."""

import json
import os
from pathlib import Path
from uuid import UUID

from logit import paths, profiles
from logit.auth.credentials import backend
from logit.network import SourceError

MICROSOFT = "https://login.microsoftonline.com/common/oauth2/v2.0/"
PROVIDERS = {
    "google": (
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://www.googleapis.com/auth/calendar.events.readonly",
    ),
    "outlook": (
        MICROSOFT + "authorize",
        MICROSOFT + "token",
        "offline_access https://graph.microsoft.com/Calendars.ReadBasic",
    ),
}


def project_root():
    """Locate the editable checkout or use the current directory for standalone installs."""
    package = Path(__file__).resolve().parents[1]
    # Anchor editable installs to Logit, independent of the Git scan path.
    return package.parent.parent if package.parent.name == "src" else Path.cwd()


def google_credentials_path():
    """Prefer project OAuth credentials, then centralized and legacy user files."""
    local = project_root() / "google-credentials.json"
    if not local.exists() and paths.client("google").is_file():
        return paths.client("google")
    legacy = paths.home() / "google-credentials.json"
    return legacy if not local.exists() and legacy.is_file() else local


def client(source):
    """Load Desktop client fields from the environment or a Google download."""
    name = f"LOGIT_{source.upper()}_CLIENT_ID"
    if source == "google" and not os.getenv(name):
        path = google_credentials_path()
        try:
            config = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(config, dict) and "web" in config:
                raise SourceError("Google Web client detected. Download Desktop app credentials instead.")
            installed = config["installed"]
            fields = {key: installed[key] for key in ("client_id", "client_secret")}
            if not all(isinstance(value, str) and value.strip() for value in fields.values()):
                raise ValueError
            return fields
        except (OSError, ValueError, KeyError, TypeError):
            raise SourceError(f"Provide valid Google Desktop app credentials at {path}") from None
    if not os.getenv(name):
        raise SourceError(f"Set {name} for {source} sign-in")
    fields = {"client_id": os.environ[name]}
    if source == "google":
        if not os.getenv("LOGIT_GOOGLE_CLIENT_SECRET"):
            raise SourceError("Set LOGIT_GOOGLE_CLIENT_SECRET from your desktop app configuration")
        fields["client_secret"] = os.environ["LOGIT_GOOGLE_CLIENT_SECRET"]
    return fields


def outlook_setting(key: str) -> str | None:
    """Read one Outlook setting without exporting local values to other processes."""
    if key in os.environ:
        return os.environ[key].strip()
    if backend() == "env" or profiles.name():
        return None
    path = project_root() / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, separator, value = line.partition("=")
            if separator and name.strip() == key:
                # An explicitly empty ICS URL disables any saved subscription.
                return value.strip().strip("\"'")
    return None


def oauth_config(source):
    """Resolve provider endpoints, tenant and scopes for an OAuth flow."""
    authorize, endpoint, scope = PROVIDERS[source]
    if source != "outlook":
        return authorize, endpoint, scope, client(source)

    client_id = outlook_setting("LOGIT_OUTLOOK_CLIENT_ID")
    if not client_id:
        raise SourceError(
            "Set LOGIT_OUTLOOK_CLIENT_ID in .env or the environment for Microsoft Graph. "
            "For a published ICS link, run logit auth login outlook --ics"
        )
    tenant = outlook_setting("LOGIT_OUTLOOK_TENANT_ID") or "common"
    if tenant not in ("common", "organizations", "consumers"):
        try:
            tenant = str(UUID(tenant))
        except ValueError:
            raise SourceError(
                "Use common, organizations, consumers or a tenant UUID for LOGIT_OUTLOOK_TENANT_ID"
            ) from None
    base = MICROSOFT.replace("/common/", f"/{tenant}/")
    return base + "authorize", base + "token", scope, {"client_id": client_id}
