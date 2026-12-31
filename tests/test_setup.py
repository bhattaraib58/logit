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

    def test_wizard(self):
        answers = [str(self.path.parent), "UTC", "mon,tue,sun", "git"]
        with (
            patch("logit.cli.setup.Prompt.ask", side_effect=answers),
            patch("logit.cli.setup.Confirm.ask", side_effect=[False, True, True, False]),
            redirect_stdout(StringIO()),
        ):
            self.assertEqual(main(["setup"]), 0)
        self.assertEqual(config.load().sources, ("git",))
        self.assertEqual(config.load().workdays, ("mon", "tue", "sun"))
        self.assertEqual(config.load().zone, "UTC")
        self.assertTrue(config.load().compact)

    def test_doctor_git_only(self):
        with patch("logit.providers.account.vault", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["doctor", "--sources", "git", "-p", str(Path(__file__).parent.parent)]), 0)
        self.assertIn("git", out.getvalue())

    def test_doctor_offline(self):
        with (
            patch("logit.providers.account.vault", return_value="sensitive"),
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
            patch("logit.cli.setup.Confirm.ask", side_effect=[False, False, True, True, True]),
            patch("logit.cli.setup.manage") as auth,
            redirect_stdout(StringIO()),
        ):
            assert main(["setup"]) == 0
        auth.assert_called_once_with("login", "github")
        settings = config.load()
        assert settings.providers["github"]["repositories"] == ["org/repo"]
        config.save(settings)
        assert config.load() == settings


def test_profile_separation(tmp_path, capsys):
    with patch("logit.auth.credentials.native") as native:
        read = native.return_value.get_password
        read.return_value = None
        assert main(["--profile", "personal", "auth", "status", "jira"]) == 0
        read.assert_called_once_with("logit.standup.personal", "jira")
    assert main(["--profile", "personal", "add", "Personal event"]) == 0
    capsys.readouterr()
    for profile in ([], ["--profile=work"], ["--profile", "personal"]):
        assert main([*profile, "--sources", "local", "--format", "text"]) == 0
        assert ("Personal event" in capsys.readouterr().out) == ("personal" in profile)
    assert config.location() == tmp_path / "config.toml"


def test_checklist_and_profile_config(monkeypatch, tmp_path):
    from logit.cli import interactive

    monkeypatch.setattr(interactive, "enabled", lambda: True)
    keys = iter(["down", " ", "\r", "down", "\r"])
    monkeypatch.setattr(interactive, "key", lambda: next(keys))
    assert interactive.checklist("Days", {"mon": "Mon", "tue": "Tue"}, ["mon"]) == ("mon", "tue")
    assert interactive.checklist("Method", {"ics": "Feed", "graph": "OAuth"}, ["ics"], single=True) == ("graph",)
    with (
        patch.object(interactive, "checklist", side_effect=[("mon",), ("git",), ("auto",)]),
        patch("logit.cli.setup.Prompt.ask", side_effect=[str(tmp_path), "UTC"]),
        patch("logit.cli.setup.Confirm.ask", side_effect=[False, False, True]),
    ):
        assert main(["--profile", "work", "config", "--edit"]) == 0
    assert (tmp_path / "profiles/work.toml").is_file()
    assert not config.location().exists()


def test_ics_login_after_setup(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("LOGIT_HOME", str(tmp_path))
    monkeypatch.setenv("LOGIT_AUTH_BACKEND", "file")
    monkeypatch.delenv("LOGIT_OUTLOOK_TOKEN", raising=False)
    url = "https://outlook.live.com/private.ics"
    with (
        patch("logit.providers.outlook.ics.outlook_setting", return_value=None),
        patch("logit.auth.credentials.getpass", side_effect=[url, url + "2"]),
        patch("logit.providers.outlook.ics.download", side_effect=["BEGIN:VCALENDAR", "invalid"]),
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
