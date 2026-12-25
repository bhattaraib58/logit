from contextvars import ContextVar

import httpx
import pytest

from logit import network


def test_private_redirect(monkeypatch):
    requests = []

    def redirect(request):
        requests.append(request)
        return httpx.Response(302, headers={"location": "https://other.invalid"})

    with httpx.Client(transport=httpx.MockTransport(redirect)) as client:
        monkeypatch.setattr(network, "_current", ContextVar("test", default=client))
        with pytest.raises(network.SourceError, match="HTTP 302") as error:
            network.request("https://site.invalid/private", auth="secret")
        assert len(requests) == 1
        assert "secret" not in str(error.value) and "private" not in str(error.value)
