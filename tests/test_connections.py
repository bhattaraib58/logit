from unittest.mock import patch

import pytest

from logit import settings_file
from logit.cli import main
from logit.network import SourceError


@pytest.mark.parametrize("source", ["github", "gitlab"])
@pytest.mark.parametrize("wizard", [False, True])
def test_repository_login_checks_access_before_saving(source, wizard, tmp_path):
    project = "org/repo" if source == "github" else "org/subgroup/repo"
    answers = [str(tmp_path), "UTC", "mon,tue", source] if wizard else []
    answers.append(f"{project}, {project}")
    with (
        patch("logit.cli.setup.interactive.enabled", return_value=False),
        patch("rich.prompt.Prompt.ask", side_effect=answers),
        patch("rich.prompt.Confirm.ask", side_effect=[False, True, True, True]),
        patch("logit.auth.credentials.getpass", return_value="test-token"),
        patch("logit.providers.changes.request", side_effect=[{"id": 1}, [], []]) as request,
    ):
        assert main(["setup"] if wizard else ["auth", "login", source]) == 0
    calls = request.call_args_list
    prefix = "repos/org/repo/pulls" if source == "github" else "projects/org%2Fsubgroup%2Frepo/merge_requests"
    assert calls[0].args[0].endswith("/user")
    assert calls[1].args[0].endswith(prefix)
    assert calls[2].args[0].endswith("/issues")
    assert all(call.kwargs["auth"] == "Bearer test-token" for call in calls)
    assert settings_file.read()[source] == {"repositories": [project], "token": "test-token"}


def test_failed_repository_login_preserves_old_settings_and_cache(capsys):
    original = {"repositories": ["org/prior"], "token": "old"}
    settings_file.update("github", original)
    with (
        patch("rich.prompt.Prompt.ask", return_value="org/first,org/denied"),
        patch("logit.auth.credentials.getpass", return_value="private-token"),
        patch("logit.providers.changes.request", side_effect=[{"id": 1}, [], [], SourceError("HTTP 403")]),
        patch("logit.auth.credentials.snapshots.clear") as clear,
    ):
        assert main(["auth", "login", "github"]) == 1
        clear.assert_not_called()
    assert settings_file.read()["github"] == original
    output = capsys.readouterr()
    assert "org/denied" in output.err and "private-token" not in output.err + output.out


@pytest.mark.parametrize(
    "feed",
    [
        "BEGIN:VCALENDAR",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nEND:VCALENDAR",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20261201T090000Z\nEND:VEVENT\nEND:VCALENDAR",
    ],
)
def test_invalid_ics_keeps_graph_account(feed):
    original = {"client_id": "app", "refresh_token": "prior"}
    settings_file.update("outlook", original)
    with (
        patch("logit.auth.credentials.getpass", return_value="private-link"),
        patch("logit.providers.outlook.ics.download", return_value=feed),
        patch("logit.auth.credentials.snapshots.clear") as clear,
    ):
        assert main(["auth", "login", "outlook", "--ics"]) == 1
        clear.assert_not_called()
    assert settings_file.read()["outlook"] == original


def test_setup_skips_failed_outlook_and_continues_to_jira(tmp_path, capsys):
    answers = [str(tmp_path), "UTC", "mon", "outlook,jira", "ics"]
    with (
        patch("logit.cli.setup.interactive.enabled", return_value=False),
        patch("rich.prompt.Prompt.ask", side_effect=answers),
        patch("rich.prompt.Confirm.ask", side_effect=[False, True, True, True, False, True]),
        patch("logit.auth.credentials.getpass", return_value="invalid"),
        patch("logit.providers.jira.auth.login", return_value={"token": "test-token"}),
    ):
        assert main(["setup"]) == 1
    assert settings_file.read()["jira"]["token"] == "test-token"
    assert "Could not connect: Outlook Calendar" in capsys.readouterr().out


def test_retry_ics_saves_only_the_valid_feed(tmp_path):
    with (
        patch("logit.cli.setup.interactive.enabled", return_value=False),
        patch("rich.prompt.Prompt.ask", side_effect=[str(tmp_path), "UTC", "mon", "outlook", "ics", "ics"]),
        patch("rich.prompt.Confirm.ask", side_effect=[False, True, True, True, True]),
        patch("logit.auth.credentials.getpass", side_effect=["broken", "working"]),
        patch(
            "logit.providers.outlook.ics.download", side_effect=["BEGIN:VCALENDAR", "BEGIN:VCALENDAR\nEND:VCALENDAR"]
        ),
        patch("logit.auth.credentials.snapshots.clear") as clear,
    ):
        assert main(["setup"]) == 0
    clear.assert_called_once_with("outlook")
    assert settings_file.read()["outlook"] == {"ics_url": "working"}
