from unittest.mock import Mock

import pytest
from rich.console import Console
from rich.text import Text

from logit.auth import oauth


@pytest.mark.parametrize(("source", "provider"), [("google", "Google Calendar"), ("outlook", "Outlook Calendar")])
@pytest.mark.parametrize("terminal", [True, False])
@pytest.mark.parametrize("result", [True, False, OSError("no browser")])
def test_browser_login_manual_fallback(source, provider, result, terminal, monkeypatch, capsys):
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setattr(oauth, "Console", lambda **kw: Console(**kw, force_terminal=terminal, width=40))
    fields = {"client_id": "example", "client_secret": "private-secret"}
    monkeypatch.setattr(oauth, "oauth_config", lambda *_: ("https://example.org/login", "token", "read", fields))
    monkeypatch.setattr(oauth, "request", Mock(return_value={"refresh_token": "saved-token"}))
    monkeypatch.setattr(oauth, "_callback", lambda state, response: response)

    class Server:
        server_port = 1234

        def __init__(self, address, response):
            self.response = response

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def handle_request(self):
            self.response["code"] = "callback-code"

    def launch(url):
        prompt = capsys.readouterr().err
        assert provider in " ".join(Text.from_ansi(prompt).plain.split()) and "\n\n" in prompt
        if terminal:
            assert "\x1b]8;" in prompt and f";{url}\x1b\\" in prompt
        assert Text.from_ansi(prompt).plain.splitlines().count(url) == 1
        assert "private-secret" not in prompt and "code_verifier=" not in prompt
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(oauth, "HTTPServer", Server)
    monkeypatch.setattr(oauth.webbrowser, "open", launch)
    assert oauth.login(source, fields) == "saved-token"
    followup = capsys.readouterr().err
    assert ("Use the link above" in followup) == (result is not True)
    assert "https://" not in followup
