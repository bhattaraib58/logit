import os
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from logit import config
from logit.cli import main


class Setup(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "config.toml"
        env = patch.dict(os.environ, {"LOGIT_CONFIG": str(self.path)})
        env.start()
        self.addCleanup(env.stop)

    def test_preserve_provider_tables(self):
        original = "# custom settings\n[google]\nhide_titles = true\n"
        self.path.write_text(original)
        settings = replace(config.load(), sources=("git",), workdays=("sun",), compact=True)
        config.save(settings)
        config.save(config.load())
        self.assertIn(original, self.path.read_text())
        self.assertEqual(self.path.read_text().count("[defaults]"), 1)
        self.assertEqual(config.load().weekdays, (6,))
        self.assertEqual(config.load().providers, {"google": {"hide_titles": True}})

    def test_wizard_preserves_explicit_sources(self):
        config.save(replace(config.load(), sources=("git",), compact=True))
        answers = [str(self.path.parent), "UTC", "mon,tue,sun"]
        with (
            patch("logit.cli.setup.Prompt.ask", side_effect=answers),
            patch("logit.cli.setup.Confirm.ask", side_effect=[False, True]),
            redirect_stdout(StringIO()),
        ):
            self.assertEqual(main(["setup"]), 0)
        self.assertEqual(config.load().sources, ("git",))
        self.assertEqual(config.load().workdays, ("mon", "tue", "sun"))
        self.assertEqual(config.load().zone, "UTC")
        self.assertTrue(config.load().compact)
        self.assertFalse(config.load().show_time)

    def test_doctor_git_only(self):
        with (
            patch("logit.providers.account.state.configured", side_effect=AssertionError),
            redirect_stdout(StringIO()) as out,
        ):
            self.assertEqual(main(["doctor", "--sources", "git", "-p", str(Path(__file__).parent.parent)]), 0)
        self.assertIn("git", out.getvalue())

    def test_doctor_offline(self):
        from logit import settings_file

        settings_file.update("google", {"refresh_token": "sensitive"})
        with (
            patch("logit.providers.account.AccountProvider.fetch", side_effect=AssertionError),
            redirect_stdout(StringIO()) as out,
        ):
            self.assertEqual(main(["doctor", "--offline", "--sources", "google"]), 0)
        self.assertIn("unverified", out.getvalue())
        self.assertNotIn("sensitive", out.getvalue())

    def test_empty_workdays_rejected(self):
        self.path.write_text("[defaults]\nworkdays=[]")
        with self.assertRaises(ValueError):
            config.load()

    def test_wizard_adds_repository_once(self):
        answers = [str(self.path.parent), "UTC", "mon,tue", "github", "org/repo, org/repo"]
        with (
            patch("logit.cli.setup.Prompt.ask", side_effect=answers),
            patch("logit.cli.setup.Confirm.ask", side_effect=[False, True, True, True]),
            patch("logit.auth.credentials.getpass", return_value="test-token"),
            patch("logit.providers.changes.request", side_effect=[{"id": 1}, [], []]) as request,
            redirect_stdout(StringIO()),
        ):
            assert main(["setup"]) == 0
        assert request.call_count == 3
        settings = config.load()
        assert settings.providers["github"]["repositories"] == ["org/repo"]
        config.save(settings)
        assert config.load() == settings


def test_profile_separation(tmp_path, capsys):
    assert main(["--profile", "personal", "auth", "status", "jira"]) == 0
    assert main(["--profile", "personal", "add", "Personal event"]) == 0
    capsys.readouterr()
    for profile in ([], ["--profile=work"], ["--profile", "personal"]):
        assert main([*profile, "--sources", "local", "--format", "text"]) == 0
        assert ("Personal event" in capsys.readouterr().out) == ("personal" in profile)
    assert config.location() == tmp_path / "config.toml"


def test_checklist_and_profile_config(monkeypatch, tmp_path):
    from logit.cli import interactive

    monkeypatch.setattr(interactive, "enabled", lambda: True)
    keys = iter(["down", " ", "\r"])
    monkeypatch.setattr(interactive, "key", lambda: next(keys))
    assert interactive.checklist("Days", {"mon": "Mon", "tue": "Tue"}, ["mon"]) == ("mon", "tue")
    with (
        patch.object(interactive, "checklist", side_effect=[("mon",)]),
        patch("logit.cli.setup.Prompt.ask", side_effect=[str(tmp_path), "UTC"]),
        patch("logit.cli.setup.Confirm.ask", side_effect=[False, True, False]),
    ):
        assert main(["--profile", "work", "config", "--edit"]) == 0
    assert (tmp_path / "profiles/work.toml").is_file()
    assert not config.location().exists()


def test_ics_login_after_setup(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("LOGIT_HOME", str(tmp_path))
    url = "https://outlook.live.com/private.ics"
    with (
        patch("logit.auth.credentials.getpass", side_effect=[url, url + "2"]),
        patch("logit.providers.outlook.ics.download", side_effect=["BEGIN:VCALENDAR\nEND:VCALENDAR", "invalid"]),
        patch("logit.auth.credentials.snapshots.clear") as clear,
    ):
        command = ["auth", "login", "outlook", "--ics"]
        assert main(command) == 0
        assert main(command) == 1
        clear.assert_called_once_with("outlook")
        assert main(["auth", "status", "outlook"]) == 0
    output = capsys.readouterr()
    assert "ICS subscription saved" in output.out
    assert url not in output.out + output.err


def test_skip_account_setup_in_terminal():
    from logit.cli.setup import _accounts

    with (
        patch("logit.cli.setup.interactive.enabled", return_value=True),
        patch("logit.cli.setup.Confirm.ask", return_value=False) as confirm,
    ):
        assert tuple(_accounts(())) == ()
        confirm.assert_called_once_with("Connect or update accounts now?", default=False)


def test_automatic_reports_only_connect_confirmed_accounts(tmp_path, capsys):
    with (
        patch("logit.cli.setup.interactive.enabled", return_value=True),
        patch("logit.cli.setup.Prompt.ask", side_effect=[str(tmp_path), "UTC"]),
        patch("logit.cli.setup.Confirm.ask", side_effect=[False, True, True, False, True, False]) as confirm,
        patch(
            "logit.cli.setup.interactive.checklist", side_effect=[("mon",), ("google", "jira", "github")]
        ) as checklist,
        patch("logit.cli.setup._connect") as connect,
    ):
        assert main(["setup"]) == 0
    assert "https://github.com/bhattaraib58/logit#connect-accounts" in capsys.readouterr().out
    prompts = confirm.call_args_list[-3:]
    assert [prompt.args[0] for prompt in prompts] == [
        "Connect or update Google Calendar now?",
        "Connect or update Jira Cloud now?",
        "Connect or update GitHub now?",
    ]
    assert all(prompt.kwargs["default"] is False for prompt in prompts)
    assert checklist.call_args.args[2] == ()
    assert checklist.call_args.kwargs["optional"]
    connect.assert_called_once()
    assert connect.call_args.args[0] == "jira"
    assert config.load().sources == ()
    assert config.load().compact is False


def test_manual_sources_filter_account_picker():
    from logit.cli.setup import _accounts

    with (
        patch("logit.cli.setup.interactive.enabled", return_value=True),
        patch("logit.cli.setup.Confirm.ask", return_value=True) as confirm,
        patch("logit.cli.setup.interactive.checklist", return_value=()) as checklist,
    ):
        assert _accounts(("git", "local")) == ()
        confirm.assert_not_called()
        assert _accounts(("git", "github", "jira")) == ()
        assert set(checklist.call_args.args[1]) == {"github", "jira"}


def test_typed_account_selection_rejects_unselected_sources():
    from logit.cli.setup import _accounts

    with (
        patch("logit.cli.setup.interactive.enabled", return_value=False),
        patch("logit.cli.setup.Confirm.ask", return_value=True),
        patch("logit.cli.setup.Prompt.ask", side_effect=["gitlab", "jira, github", ""]),
    ):
        assert _accounts(("jira", "github")) == ("jira", "github")
        assert _accounts(()) == ()
