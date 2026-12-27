import json
from unittest.mock import AsyncMock

import pytest

from logit.cli import main
from logit.network import SourceError
from logit.providers import registry


def test_missing_git_directory_keeps_local_rows(tmp_path, capsys):
    assert main(["add", "Kept note"]) == 0
    capsys.readouterr()
    args = ["today", "-p", str(tmp_path / "gone"), "-f", "json"]
    assert main([*args, "-s", "git,local"]) == 3
    captured = capsys.readouterr()
    assert "Not a directory" in captured.err
    assert "Kept note" in captured.out
    assert json.loads(captured.out)["complete"] == {"git": False, "local": True}
    assert main([*args, "-s", "git"]) == 1


@pytest.mark.parametrize("failure", [SourceError("Unavailable"), RuntimeError("sensitive")])
def test_discovery_failure_is_incomplete(monkeypatch, capsys, failure):
    for name in registry.REGISTRY:
        check = AsyncMock(side_effect=failure) if name == "jira" else AsyncMock(return_value=name == "local")
        monkeypatch.setattr(registry.REGISTRY[name], "is_configured", check)
    assert main(["add", "Test activity"]) == 0
    capsys.readouterr()
    assert main(["standup", "-f", "json"]) == 3
    output = capsys.readouterr()
    assert "sensitive" not in output.err
    assert json.loads(output.out)["complete"] == {"local": True, "jira": False}
    for fmt in ("text", "markdown", "slack"):
        assert main(["-f", fmt]) == 3
        assert "Incomplete data for jira" in capsys.readouterr().out
    assert main(["sync"]) == 3
    assert "jira · incomplete" in capsys.readouterr().out
