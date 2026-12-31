import os
import tomllib
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from logit import paths, settings_file
from logit.auth import credentials, oauth
from logit.cli import main
from logit.network import SourceError
from logit.providers.outlook import ics


def test_config_roundtrip_and_profile_isolation(capsys):
    for profile in ([], ["--profile", "work"]):
        assert main([*profile, "auth", "status", "github"]) == 0
        assert "No saved account" in capsys.readouterr().out
        with (
            patch.object(credentials, "getpass", return_value='test"secret'),
            patch("logit.auth.credentials.Prompt.ask", return_value="team/project"),
            patch("logit.providers.changes.request", side_effect=[{"id": 1}, [], []]),
        ):
            assert main([*profile, "auth", "login", "github"]) == 0
        assert main([*profile, "config"]) == 0
        assert main([*profile, "auth", "status", "github"]) == 0
        text = capsys.readouterr().out
        assert "Saved" in text and 'test"secret' not in text
    assert settings_file.read()["github"]["token"] == 'test"secret'
    assert main(["auth", "logout", "github"]) == 0
    assert "token" not in settings_file.read()["github"]
    assert main(["--profile", "work", "auth", "status", "github"]) == 0
    assert "Saved" in capsys.readouterr().out
    if os.name != "nt":
        assert paths.config().stat().st_mode & 0o777 == 0o600


def test_ignores_external_credentials(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text('OUTLOOK_ICS_URL="external"')
    monkeypatch.setenv("OUTLOOK_ICS_URL", "external")
    monkeypatch.setenv("LOGIT_AUTH_BACKEND", "env")
    monkeypatch.setenv("LOGIT_GOOGLE_TOKEN", "external")
    assert not settings_file.read().get("outlook")
    with pytest.raises(SourceError):
        oauth.access("google", settings_file.read().get("google", {}))
    with (
        patch.object(credentials, "getpass", return_value="private-link") as prompt,
        patch.object(ics, "download", return_value="BEGIN:VCALENDAR\nEND:VCALENDAR"),
    ):
        credentials.login("outlook", {}, use_ics=True)
        prompt.assert_called_once()
    assert settings_file.read()["outlook"]["ics_url"] == "private-link"


def test_concurrent_refresh_and_bad_file():
    with ThreadPoolExecutor() as pool:
        list(
            pool.map(lambda source: settings_file.update(source, {"refresh_token": "previous"}), ["google", "outlook"])
        )
    settings_file.update("google", {"client_id": "example", "client_secret": "private"})
    with patch.object(oauth, "request", return_value={"access_token": "access", "refresh_token": "new"}):
        assert oauth.access("google", settings_file.read().get("google", {})) == "access"
    assert settings_file.read()["google"]["refresh_token"] == "new"
    assert settings_file.read()["outlook"]["refresh_token"] == "previous"
    if os.name != "nt":
        paths.config().chmod(0o644)
        with pytest.raises(SourceError):
            settings_file.read()["google"]["refresh_token"]
        paths.config().chmod(0o600)
    paths.config().write_text("private-example")
    with pytest.raises(SourceError, match="config.toml"):
        settings_file.update("google", {"refresh_token": "ignored"})
    assert paths.config().read_text() == "private-example"


def test_preserve_manual_settings_and_comments():
    paths.config().write_text("[defaults]\ncompact = true\n[google]\nhide_titles=true # custom\n")
    assert main(["config", "--retention-days", "30"]) == 0
    content = paths.config().read_text()
    data = tomllib.loads(content)
    assert data["google"]["hide_titles"] and data["defaults"]["compact"]
    assert "# custom" in content and "# Jira Cloud" in content
    assert set(settings_file.SECTIONS) <= data.keys()


def test_outlook_switch_and_logout():
    settings_file.update("outlook", {"ics_url": "first"})
    with (
        patch("builtins.input", side_effect=["app", ""]),
        patch("logit.auth.oauth.login", return_value="refresh"),
    ):
        assert main(["auth", "login", "outlook"]) == 0
    assert settings_file.read()["outlook"] == {"client_id": "app", "tenant_id": "common", "refresh_token": "refresh"}
    with (
        patch.object(credentials, "getpass", return_value="second"),
        patch.object(ics, "download", return_value="BEGIN:VCALENDAR\nEND:VCALENDAR"),
    ):
        assert main(["auth", "login", "outlook", "--ics"]) == 0
    assert (
        settings_file.read()["outlook"]["ics_url"] == "second"
        and "refresh_token" not in settings_file.read()["outlook"]
    )
    assert main(["auth", "logout", "outlook"]) == 0
    assert settings_file.read()["outlook"] == {"client_id": "app", "tenant_id": "common"}


def test_google_registration_saved_after_login(capsys):
    with (
        patch("builtins.input", return_value="desktop-id"),
        patch("logit.auth.registration.getpass", return_value="private-secret"),
        patch.object(oauth, "login", return_value="private-refresh"),
    ):
        assert main(["auth", "login", "google"]) == 0
    assert settings_file.read()["google"] == {
        "client_id": "desktop-id",
        "client_secret": "private-secret",
        "refresh_token": "private-refresh",
    }
    assert main(["config", "--retention-days", "5"]) == 0
    assert settings_file.read()["google"]["refresh_token"] == "private-refresh"
    output = capsys.readouterr()
    assert "private-" not in output.out + output.err
