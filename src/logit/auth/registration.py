"""Read calendar application registrations from the active profile."""

from getpass import getpass
from uuid import UUID

from logit import settings_file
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


def registration(source):
    """Prompt only for missing app details during interactive login."""
    saved = settings_file.section(source)
    if source == "google":
        print("Use the client details from your Google Desktop app.")
        return {
            "client_id": saved.get("client_id") or input("Google client ID: ").strip(),
            "client_secret": saved.get("client_secret") or getpass("Google client secret (hidden): ").strip(),
        }
    return {
        "client_id": saved.get("client_id") or input("Microsoft Graph client ID: ").strip(),
        "tenant_id": saved.get("tenant_id") or input("Tenant ID [common]: ").strip() or "common",
    }


def oauth_config(source, registration=None):
    """Prepare a request using only the fields intended for the OAuth provider."""
    authorize, endpoint, scope = PROVIDERS[source]
    config = registration if registration is not None else settings_file.section(source)
    keys = ("client_id", "client_secret") if source == "google" else ("client_id",)
    fields = {}
    for key in keys:
        value = config.get(key)
        if not isinstance(value, str) or not value.strip():
            raise SourceError(f"Set {source}.{key} in config.toml or run logit auth login {source}")
        fields[key] = value.strip()
    if source == "google":
        return authorize, endpoint, scope, fields

    tenant = config.get("tenant_id") or "common"
    if tenant not in ("common", "organizations", "consumers"):
        try:
            tenant = str(UUID(str(tenant)))
        except ValueError:
            raise SourceError("Use common, organizations, consumers or a tenant UUID for outlook.tenant_id") from None
    base = MICROSOFT.replace("/common/", f"/{tenant}/")
    return base + "authorize", base + "token", scope, fields
