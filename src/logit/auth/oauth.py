import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

from logit import paths, profiles
from logit.auth.credentials import backend, vault
from logit.network import SourceError, request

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
        raise SourceError("Set LOGIT_OUTLOOK_CLIENT_ID in .env or the environment for Microsoft Graph")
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


def _callback(state: str, response: dict[str, str]):
    """Bind the callback to a single login attempt and its random state value."""

    class Callback(BaseHTTPRequestHandler):
        """Receive the browser redirect for the current login attempt."""

        timeout = 5

        def log_message(self, *args):
            """Suppress HTTP request logs because the URL contains the authorization code."""
            pass

        def do_GET(self):
            """Accept only the expected callback path and matching state, then release the browser."""
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            if parsed.path != "/" or not hmac.compare_digest(query.get("state", [""])[0].encode(), state.encode()):
                self.send_error(400)
                return
            response["code"] = query.get("code", [""])[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Return to Logit. You can close this tab.")

    return Callback


def login(source):
    """Authorize in a browser via a loopback callback and return the refresh token."""
    authorize, endpoint, scope, fields = oauth_config(source)
    state = secrets.token_urlsafe(32)
    # Send the challenge in the browser and keep the verifier for token exchange.
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    response: dict[str, str] = {}

    with HTTPServer(("127.0.0.1", 0), _callback(state, response)) as server:
        redirect = f"http://{'localhost' if source == 'outlook' else '127.0.0.1'}:{server.server_port}/"
        params = dict(
            client_id=fields["client_id"],
            redirect_uri=redirect,
            scope=scope,
            response_type="code",
            state=state,
            code_challenge=challenge,
            code_challenge_method="S256",
        )
        if source == "google":
            params.update(access_type="offline", prompt="select_account consent")
        else:
            params["prompt"] = "select_account"
        if not webbrowser.open(authorize + "?" + urlencode(params)):
            raise SourceError("Cannot open a browser for sign-in")
        server.timeout = 1
        deadline = time.monotonic() + 180
        while not response and time.monotonic() < deadline:
            server.handle_request()
    if not response.get("code"):
        raise SourceError("Sign-in declined or timed out")
    fields.update(code=response["code"], grant_type="authorization_code", redirect_uri=redirect, code_verifier=verifier)
    return request(endpoint, form=fields).get("refresh_token")


def access(source):
    """Use a supplied access token or exchange and rotate a saved refresh token."""
    token = os.getenv(f"LOGIT_{source.upper()}_TOKEN")
    if token:
        return token
    if backend() == "env":
        raise SourceError(f"Set LOGIT_{source.upper()}_TOKEN in your environment")
    _, endpoint, _, fields = oauth_config(source)
    refresh = vault("get", source)
    if not refresh:
        raise SourceError(f"Run logit auth login {source}")
    fields.update(grant_type="refresh_token", refresh_token=refresh)
    response = request(endpoint, form=fields)
    if response.get("refresh_token"):
        vault("set", source, response["refresh_token"])
    return response["access_token"]
