import os
import tomllib
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from logit import paths
from logit.auth import credentials, file_store, oauth
from logit.cli import main
from logit.network import SourceError
from logit.providers.outlook import ics


def test_file_roundtrip_and_profile_isolation(capsys, monkeypatch):
    monkeypatch.delenv("LOGIT_GITHUB_TOKEN", raising=False)
    with patch.object(credentials, "native", side_effect=AssertionError):
        for profile in ([], ["--profile", "work"]):
            assert main([*profile, "config", "--auth-backend", "file"]) == 0
            assert main([*profile, "auth", "status", "github"]) == 0
            assert "No saved account" in capsys.readouterr().out
            with patch.object(credentials, "getpass", return_value='test"secret'):
                assert main([*profile, "auth", "login", "github"]) == 0
            assert main([*profile, "auth", "status", "github"]) == 0
            text = capsys.readouterr().out
            assert "Saved" in text and "test" + '"secret' not in text
        assert file_store.access("get", "github") == 'test"secret'
        assert main(["auth", "logout", "github"]) == 0
        assert file_store.access("get", "github") is None
        assert main(["--profile", "work", "auth", "status", "github"]) == 0
        assert "Saved" in capsys.readouterr().out
    if os.name != "nt":
        assert paths.secrets().stat().st_mode & 0o777 == 0o600


def test_env_only_never_uses_stores_or_dotenv(monkeypatch, capsys):
    monkeypatch.delenv("OUTLOOK_ICS_URL", raising=False)
    monkeypatch.setenv("LOGIT_AUTH_BACKEND", "env")
    monkeypatch.setenv("LOGIT_GOOGLE_TOKEN", "private-example")
    with (
        patch.object(credentials, "native", side_effect=AssertionError),
        patch.object(file_store, "access", side_effect=AssertionError),
        patch("logit.auth.registration.project_root", side_effect=AssertionError),
    ):
        assert ics.subscription() == ""
        assert oauth.access("google") == "private-example"
        assert main(["doctor", "--offline", "--sources", "google"]) == 0
        assert main(["auth", "status", "google"]) == 0
        assert main(["auth", "login", "google"]) == 1
        out = capsys.readouterr()
        assert "private-example" not in out.out + out.err
        assert "Environment variables only" in out.out


def test_fails_closed(monkeypatch, capsys):
    monkeypatch.setenv("LOGIT_AUTH_BACKEND", "auto")
    with patch.object(credentials.keyring, "get_keyring", side_effect=RuntimeError("private-example")):
        assert main(["auth", "login", "jira"]) == 1
        error = capsys.readouterr().err
        assert "LOGIT_AUTH_BACKEND=env" in error and "private-example" not in error
        assert not paths.secrets().exists()


def test_concurrent_refresh_and_bad_file(monkeypatch):
    monkeypatch.setenv("LOGIT_AUTH_BACKEND", "file")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda source: credentials.vault("set", source, "previous"), ["google", "outlook"]))
    monkeypatch.delenv("LOGIT_GOOGLE_TOKEN", raising=False)
    with (
        patch("logit.auth.registration.client", return_value={}),
        patch.object(oauth, "request", return_value={"access_token": "access", "refresh_token": "new"}),
    ):
        assert oauth.access("google") == "access"
    assert tomllib.loads(paths.secrets().read_text()) == {"google": "new", "outlook": "previous"}
    if os.name != "nt":
        paths.secrets().chmod(0o644)
        with pytest.raises(SourceError, match="0600"):
            credentials.vault("get", "google")
        paths.secrets().chmod(0o600)
    paths.secrets().write_text("private-example")
    with pytest.raises(SourceError, match="TOML syntax"):
        credentials.vault("set", "google", "ignored")
    assert paths.secrets().read_text() == "private-example"


def test_change_backend_preserves_settings():
    original = '[defaults]\ncompact = true\n[auth]\nbackend="keyring"\n[google]\nhide_titles=true\n'
    paths.config().write_text(original)
    assert main(["config", "--auth-backend", "env"]) == 0
    data = tomllib.loads(paths.config().read_text())
    assert data["auth"]["backend"] == "env" and data["google"]["hide_titles"] and data["defaults"]["compact"]


def test_setup_requires_plaintext_confirmation(tmp_path, monkeypatch):
    from logit.cli import interactive

    monkeypatch.setattr(interactive, "enabled", lambda: True)
    for confirmed in (False, True):
        with (
            patch.object(interactive, "checklist", side_effect=[("mon",), ("file",), ()]),
            patch("logit.cli.setup.Prompt.ask", side_effect=[str(tmp_path), "UTC"]),
            patch("logit.cli.setup.Confirm.ask", side_effect=[True, False, confirmed, True]),
        ):
            assert main(["setup"]) == 0
        assert paths.config().exists() == confirmed
    assert tomllib.loads(paths.config().read_text())["auth"]["backend"] == "file"
    assert not paths.secrets().exists()


def test_non_native_keyring_is_rejected(monkeypatch):
    monkeypatch.setenv("LOGIT_AUTH_BACKEND", "keyring")
    with patch.object(credentials.keyring, "get_keyring") as driver:
        with pytest.raises(SourceError, match="keyring"):
            credentials.vault("set", "jira", "token")
        driver.return_value.set_password.assert_not_called()
