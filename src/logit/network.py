import json
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class SourceError(Exception):
    """Safe to display. Do not include request data or response bodies."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, *, auth=None, params=None, form=None):
    if params:
        url += "?" + urlencode(params)
    data = urlencode(form).encode() if form else None
    headers = {"Accept": "application/json"}
    if auth:
        headers["Authorization"] = auth
    req = Request(url, data=data, headers=headers)
    for attempt in range(3):
        try:
            with build_opener(NoRedirect).open(req, timeout=15) as response:
                return json.load(response)
        except HTTPError as exc:
            delay = exc.headers.get("Retry-After", str(2 ** attempt))
            if (form or attempt == 2 or exc.code not in (429, 502, 503, 504)
                    or not delay.isdigit() or int(delay) > 10):
                raise SourceError(f"HTTP {exc.code}. Check permissions and account settings.") from None
            time.sleep(int(delay))
        except (OSError, ValueError):
            raise SourceError("Network error or invalid response") from None
