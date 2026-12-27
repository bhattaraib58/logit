import json

import pytest

from logit.cli import main


@pytest.mark.parametrize("command,action,label", [("plan", "done", "Completed"), ("block", "unblock", "Unblocked")])
def test_carry_forward_and_completion(command, action, label, capsys):
    assert main([command, "Older work", "--ticket", "ABC-5", "--date", "2020-01-02"]) == 0
    identity = capsys.readouterr().out.split()[-1]
    args = ["standup", "-s", "local", "-f", "json"]
    assert main(args) == 0
    before = json.loads(capsys.readouterr().out)
    assert before["open"][0]["work_item"] == "ABC-5"
    assert "Older work" in str(before["standup"])
    assert "Older work" not in str(before["days"])
    assert main([action, identity[6:12]]) == 0
    assert main([action, identity]) == 1
    capsys.readouterr()
    assert main(args) == 0
    after = json.loads(capsys.readouterr().out)
    assert not after["open"]
    assert label in str(after["standup"])
    assert main(["2020-01-02", "-s", "local", "-f", "text"]) == 0
    original = capsys.readouterr().out
    assert "Older work" in original and label not in original
