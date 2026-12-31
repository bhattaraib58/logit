import json

import pytest

from logit import paths
from logit.cli import main
from logit.cli.app import make_parser
from logit.cli.help import GROUPS


def help_text(capsys, *args):
    with pytest.raises(SystemExit) as exit_info:
        main(list(args))
    assert exit_info.value.code == 0
    return capsys.readouterr().out


@pytest.mark.parametrize("width", [38, 80, 120])
def test_help_fits_terminal_without_loading_configuration(width, monkeypatch, capsys):
    monkeypatch.setenv("COLUMNS", str(width))
    paths.config().write_text("broken = [")
    text = help_text(capsys, "--help")
    assert "Everyday" in text and "Explore" in text and "logit help all" in text
    assert "logit auth login jira" in text and "Outlook ICS" in text
    assert "logit remove" not in text and "{add," not in text
    assert max(map(len, text.splitlines())) <= width
    if width >= 80:
        assert len(text.splitlines()) <= 24
    assert help_text(capsys, "help") == text


def test_complete_index_and_command_help(capsys):
    index = help_text(capsys, "help", "all")
    for name in make_parser().commands:
        assert "logit " + name in index
        assert help_text(capsys, "help", name) == help_text(capsys, name, "-h")
    for name in GROUPS:
        assert help_text(capsys, "help", name) == help_text(capsys, name, "--help")
    details = help_text(capsys, "help", "standup")
    assert "usage: logit standup [options]" in details
    assert "Sources" in details and "logit standup --copy" in details


def test_group_routes_and_legacy_aliases(capsys):
    for command in ("add", "plan", "block"):
        assert main(["notes", command, "Test message", "--profile", "work", "--ticket", "PAY-1"]) == 0
    capsys.readouterr()
    for args in (
        ["today"],
        ["work", "PAY-1"],
        ["last", "10"],
        ["last friday"],
        ["2025-02-01"],
        ["week"],
        ["month"],
        ["standup", "-d", "10"],
        ["report", "--from", "2025-01-01", "--to", "2025-01-03"],
    ):
        grouped = ["range", *args[1:]] if args[0] == "report" else args
        assert main(["--profile", "work", "report", *grouped, "-s", "local", "-f", "json"]) == 0
        result = json.loads(capsys.readouterr().out)
        assert main([*args, "--profile=work", "--sources", "local", "--format", "json"]) == 0
        assert result == json.loads(capsys.readouterr().out)
        if args == ["today"]:
            assert len(next(iter(result["days"].values()))) == 3


@pytest.mark.parametrize("args, correction", [(["stnadup"], "logit standup"), (["notes", "ad"], "logit notes add")])
def test_suggest_without_running(args, correction, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(args)
    assert exit_info.value.code == 2
    message = capsys.readouterr().err
    assert correction in message and "{add," not in message


@pytest.mark.parametrize(
    "args",
    [
        ["standup", "--date", "2026-12-01", "-d", "2"],
        ["sync", "-d", "3", "--date", "2026-12-01"],
        ["today", "--offline", "--refresh"],
        ["auth", "unknown", "jira"],
        ["auth", "status", "unknown"],
        ["cache", "clear", "--source", "local"],
        ["today", "--format", "invalid"],
        ["today", "--profile", "../work"],
        ["week", "--summary"],
    ],
)
def test_invalid_options_fail_before_loading_settings(args):
    paths.config().write_text("broken = [")
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2


def test_literal_help_is_saved_as_note_text(capsys):
    assert main(["add", "--", "--help"]) == 0
    capsys.readouterr()
    assert main(["-s", "local", "-f", "json", "--no-compact"]) == 0
    assert "--help" in capsys.readouterr().out


def test_version(capsys):
    from importlib.metadata import version

    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "logit " + version("logit")


def test_auth_help_lists_actions_and_providers(capsys):
    output = help_text(capsys, "auth", "--help")
    for option in ("login", "logout", "status", "google", "outlook", "jira", "github", "gitlab"):
        assert option in output
