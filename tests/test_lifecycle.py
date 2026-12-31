import json

import pytest

from logit.cli import main


@pytest.mark.parametrize("command,action,label", [("plan", "done", "Completed"), ("block", "unblock", "Unblocked")])
@pytest.mark.parametrize("period", [[], ["-d", "10"]])
def test_carry_forward_and_completion(command, action, label, period, capsys):
    assert main([command, "Older work", "--ticket", "ABC-5", "--date", "2020-01-02"]) == 0
    identity = capsys.readouterr().out.split()[-1]
    args = ["standup", *period, "-s", "local", "-f", "json"]
    assert main(args) == 0
    before = json.loads(capsys.readouterr().out)
    assert before["open"][0]["work_item"] == "ABC-5"
    for fmt in ("text", "markdown", "slack", "rich"):
        assert main(["standup", *period, "-s", "local", "-f", fmt]) == 0
        output = capsys.readouterr().out
        assert output.count("Older work") == 1
        assert "2020-01-02" in output and "ABC-5" in output
    assert "Older work" not in str(before["days"])
    assert main([action, identity[6:12]]) == 0
    assert main([action, identity]) == 1
    capsys.readouterr()
    assert main(args) == 0
    after = json.loads(capsys.readouterr().out)
    assert not after["open"]
    assert label in str(after["days"])
    assert main(["2020-01-02", "-s", "local", "-f", "text"]) == 0
    original = capsys.readouterr().out
    assert "Older work" in original and label not in original


def test_interactive_edit_cancel_and_remove(capsys, monkeypatch):
    from logit.cli import interactive

    assert main(["add", "First", "--date", "2021-02-02"]) == 0
    assert main(["add", "Second"]) == 0
    capsys.readouterr()
    assert main(["notes"]) == 0
    listing = capsys.readouterr().out
    short = listing.split()[0]
    assert "First" in listing and "Second" in listing
    assert main(["edit", short, "Revised"]) == 0
    monkeypatch.setattr(interactive, "enabled", lambda: True)
    keys = iter(["down", "enter", "q", "enter", "enter"])
    monkeypatch.setattr(interactive, "key", lambda: next(keys))
    monkeypatch.setattr("click.prompt", lambda *_: "Updated")
    assert main(["edit"]) == 0
    assert main(["remove"]) == 0
    monkeypatch.setattr("click.confirm", lambda *_: False)
    assert main(["remove"]) == 0
    capsys.readouterr()
    assert main(["notes"]) == 0
    result = capsys.readouterr().out
    assert "Revised" in result and "Updated" in result
    monkeypatch.setattr("click.confirm", lambda *_: True)
    assert main(["remove"]) == 0
    capsys.readouterr()
    assert main(["notes"]) == 0
    assert "Revised" not in capsys.readouterr().out
