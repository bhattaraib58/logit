"""One HTTP connection pool per provider run. Never expose URLs in errors."""

import time
from contextlib import contextmanager
from contextvars import ContextVar

import httpx


class SourceError(Exception):
    """Safe to display. Do not include request data or response bodies."""


_current: ContextVar[httpx.Client | None] = ContextVar("http_client", default=None)


@contextmanager
def session():
    """Reuse an HTTP client within one provider task and close it at the outer boundary."""
    active = _current.get()
    if active is not None:
        yield active
        return
    with httpx.Client(timeout=15, follow_redirects=False) as client:
        token = _current.set(client)
        try:
            yield client
        finally:
            _current.reset(token)


def request(url, *, auth=None, params=None, form=None):
    """Fetch JSON with bounded retries for transient reads and sanitized failure messages."""
    headers = {"Accept": "application/json"}
    if auth:
        headers["Authorization"] = auth
    with session() as client:
        attempt = 0
        while True:
            try:
                response = client.request("POST" if form else "GET", url, params=params, data=form, headers=headers)
                if response.is_success:
                    return response.json()
                code = response.status_code
                delay = response.headers.get("Retry-After", str(2**attempt))
                if code == 401:
                    raise SourceError("HTTP 401. Authentication expired or invalid. Renew your login.")
                if form or attempt == 2 or code not in (429, 502, 503, 504) or not delay.isdigit() or int(delay) > 10:
                    raise SourceError(f"HTTP {code}. Check permissions and account settings.")
                time.sleep(int(delay))
                attempt += 1
            except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError):
                raise SourceError("Network error or invalid response") from None
