"""Browser authorization and refresh-token exchange for calendar providers."""

import base64
import hashlib
import hmac
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from rich.console import Console
from rich.text import Text

from logit.auth.credentials import vault
from logit.auth.registration import oauth_config
from logit.network import SourceError, request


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


def login(source, registration=None):
    """Authorize in a browser via a loopback callback and return the refresh token."""
    authorize, endpoint, scope, fields = oauth_config(source, registration)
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
        provider = "Google Calendar" if source == "google" else "Outlook Calendar"
        url = authorize + "?" + urlencode(params)
        console = Console(stderr=True, highlight=False)
        console.print()
        console.print(f"Opening your browser for {provider} sign-in.", style="bold cyan")
        console.print("Finish signing in, then return to Logit.")
        console.print()
        console.print("If no tab opens, use this link on this computer:")
        if console.is_terminal and not console.is_dumb_terminal:
            console.print(Text(f"Open {provider} sign-in", style=f"bold underline blue link {url}"))
        else:
            console.print(Text(url), soft_wrap=True)
        console.print()
        console.print("Waiting up to 3 minutes. Press Ctrl+C to cancel.", style="dim")
        console.print()
        try:
            opened = webbrowser.open(url)
        except (webbrowser.Error, OSError):
            opened = False
        if not opened:
            console.print("Could not open the browser automatically. Use the link above.", style="yellow")
            if console.is_terminal and not console.is_dumb_terminal:
                console.print(Text(url), soft_wrap=True)
        server.timeout = 1
        deadline = time.monotonic() + 180
        while not response and time.monotonic() < deadline:
            server.handle_request()
    if not response.get("code"):
        raise SourceError("Sign-in declined or timed out")
    fields.update(code=response["code"], grant_type="authorization_code", redirect_uri=redirect, code_verifier=verifier)
    return request(endpoint, form=fields).get("refresh_token")


def access(source):
    """Exchange the stored refresh token and save rotations in the same profile."""
    _, endpoint, _, fields = oauth_config(source)
    refresh = vault("get", source)
    if not refresh:
        raise SourceError(f"Run logit auth login {source}")
    fields.update(grant_type="refresh_token", refresh_token=refresh)
    response = request(endpoint, form=fields)
    if response.get("refresh_token"):
        vault("set", source, response["refresh_token"])
    return response["access_token"]
