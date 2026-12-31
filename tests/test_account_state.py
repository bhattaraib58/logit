from datetime import UTC, date
from unittest.mock import patch

import pytest

from logit import config, settings_file
from logit.auth import oauth
from logit.cli import main
from logit.domain import DateRange
from logit.network import SourceError
from logit.providers.base import Query
from logit.storage import snapshots

DAY = "2026-12-01"
APP = {"client_id": "test-client", "client_secret": "test-secret", "refresh_token": "first"}


@pytest.mark.parametrize("source", ["google", "outlook"])
def test_rotation_preserves_offline_calendar_but_manual_account_change_does_not(source, capsys):
    settings_file.update(source, APP)
    start, end = DAY + "T10:00:00Z", DAY + "T11:00:00Z"
    if source == "google":
        page = {
            "items": [
                dict(id="one", status="confirmed", summary="Review", start={"dateTime": start}, end={"dateTime": end})
            ]
        }
    else:
        page = {
            "value": [
                dict(
                    id="one",
                    subject="Review",
                    isCancelled=False,
                    isAllDay=False,
                    sensitivity="normal",
                    start={"dateTime": start},
                    end={"dateTime": end},
                )
            ]
        }
    args = ["--sources", source, "--tz", "UTC", "--date", DAY]
    with (
        patch("logit.auth.oauth.request", return_value={"access_token": "access", "refresh_token": "second"}),
        patch("logit.providers.calendars.request", return_value=page),
    ):
        assert main(["sync", *args]) == 0
    capsys.readouterr()
    assert settings_file.read()[source]["refresh_token"] == "second"
    with patch("logit.auth.oauth.request", side_effect=AssertionError):
        assert main(["today", "--offline", *args]) == 0
        assert "Review" in capsys.readouterr().out
        settings_file.update(source, {"refresh_token": "different-account"})
        assert main(["today", "--offline", *args]) == 1
        assert "Review" not in capsys.readouterr().out


@pytest.mark.parametrize("change", ["logout", "switch", "other refresh"])
def test_stale_refresh_cannot_restore_or_replace_login(change):
    settings_file.update("google", APP)
    options = config.load().providers["google"]

    def delayed_response(*args, **kwargs):
        if change == "logout":
            assert main(["auth", "logout", "google"]) == 0
        elif change == "switch":
            settings_file.update("google", {"client_id": "different-app", "refresh_token": "new-login"})
        else:
            settings_file.update("google", {"refresh_token": "winning-refresh"})
        return {"access_token": "stale-access", "refresh_token": "stale-refresh"}

    with (
        patch.object(oauth, "request", side_effect=delayed_response),
        pytest.raises(SourceError, match="login changed"),
    ):
        oauth.access("google", options)
    expected = {"logout": None, "switch": "new-login", "other refresh": "winning-refresh"}
    assert settings_file.read()["google"].get("refresh_token") == expected[change]
    assert options == APP


def test_multiple_refreshes_share_one_login_and_preserve_other_edits(tmp_path):
    settings_file.update("google", APP)
    settings = config.load()
    window = DateRange.ending(date.fromisoformat(DAY), 1, UTC)
    query = Query(window, tmp_path, frozenset(), settings.providers)
    key = snapshots.scope("google", query)
    settings_file.update("google", {"hide_titles": True})
    for before, after in (("first", "second"), ("second", "third")):
        with patch.object(oauth, "request", return_value={"access_token": "access", "refresh_token": after}) as request:
            oauth.access("google", settings.providers["google"])
        assert request.call_args.kwargs["form"]["refresh_token"] == before
        assert snapshots.scope("google", query) == key
    current = config.load()
    assert current.providers["google"]["hide_titles"]
    assert snapshots.scope("google", Query(window, tmp_path, frozenset(), current.providers)) != key


def test_automatic_discovery_and_collection_use_one_profile_read(capsys):
    settings_file.update("outlook", {"ics_url": "fixture"})
    with (
        patch.object(settings_file, "read", wraps=settings_file.read) as read,
        patch("logit.providers.outlook.ics.download", return_value="BEGIN:VCALENDAR\nEND:VCALENDAR") as download,
    ):
        assert main(["today", "--email", "bhattaraib58@gmail.com", "--format", "json"]) == 0
        read.assert_called_once_with()
        download.assert_called_once_with("fixture")
    assert "fixture" not in capsys.readouterr().out


@pytest.mark.parametrize("action", ["login", "logout"])
def test_failed_account_write_preserves_history(action):
    settings_file.update("google", APP)
    window = DateRange.ending(date.fromisoformat(DAY), 1, UTC)
    snapshots.store("google", "existing", window, [], 1)
    before = snapshots.inventory()
    with (
        patch("logit.auth.oauth.login", return_value="replacement"),
        patch.object(settings_file, "update", side_effect=OSError("disk full")),
    ):
        assert main(["auth", action, "google"]) == 1
    assert settings_file.read()["google"] == APP
    assert snapshots.inventory() == before and before


@pytest.mark.parametrize("source", ["github", "gitlab"])
def test_code_host_discovery_requires_token_and_repositories(source):
    from logit.auth.state import configured

    assert not configured(source, {"token": "example"})
    assert not configured(source, {"repositories": ["team/project"]})
    assert configured(source, {"token": "example", "repositories": ["team/project"]})


@pytest.mark.parametrize("invalid", ['github = "org/project"', "[outlook]\nics_url = 123"])
def test_bad_account_state_rejected_before_setup(invalid, capsys):
    from logit import paths

    paths.config().touch(mode=0o600)
    paths.config().write_text(invalid)
    with patch("logit.cli.setup.wizard", side_effect=AssertionError):
        assert main(["setup"]) == 1
    assert "Expected" in capsys.readouterr().err


def test_profile_rotation_only_updates_selected_profile(capsys):
    from logit import paths

    settings_file.update("google", APP)
    profile = paths.config().parent / "profiles" / "work.toml"
    profile.parent.mkdir()
    profile.touch(mode=0o600)
    profile.write_text('[google]\nclient_id="work-id"\nclient_secret="work-secret"\nrefresh_token="work-token"\n')
    with (
        patch(
            "logit.auth.oauth.request", return_value={"access_token": "access", "refresh_token": "rotated"}
        ) as request,
        patch("logit.providers.calendars.request", return_value={"items": []}),
    ):
        assert main(["--profile", "work", "sync", "--sources", "google", "--date", DAY]) == 0
    assert request.call_args.kwargs["form"]["refresh_token"] == "work-token"
    assert "rotated" in profile.read_text()
    assert settings_file.read()["google"] == APP
    output = capsys.readouterr()
    for secret in ("work-token", "work-secret", "rotated"):
        assert secret not in output.out + output.err
