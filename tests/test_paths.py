from pathlib import Path

from logit import paths
from logit.cli import main


def test_default_paths_ignore_local_share(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for name in ("LOGIT_HOME", "LOGIT_CONFIG", "LOGIT_DATABASE"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / ".config/logit"
    assert paths.config() == root / "config.toml"
    assert paths.database() == root / "data/logit.db"
    for profile in ("", "work"):
        args = ["--profile", profile] if profile else []
        old = tmp_path / ".local/share/logit" / ("profiles/work" if profile else "") / "logit.db"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"unrelated data")
        assert main([*args, "config"]) == 0
        database = root / ("data/profiles/work.db" if profile else "data/logit.db")
        assert not database.exists()
        assert main([*args, "add", "Example entry"]) == 0
        assert database.is_file()
        assert old.read_bytes() == b"unrelated data"


def test_config_actions_repair_and_reset(monkeypatch, capsys):
    from unittest.mock import patch

    path = paths.config()
    path.write_text("broken = [")
    assert main(["config", "path"]) == 0
    assert capsys.readouterr().out.strip() == str(path)
    monkeypatch.setenv("VISUAL", "editor -w")
    with patch("logit.cli.preferences.subprocess.run") as editor:
        editor.return_value.returncode = 0
        assert main(["config", "open"]) == 0
        editor.assert_called_once_with(["editor", "-w", str(path)])
    with patch("logit.cli.preferences.Confirm.ask", side_effect=[False, True]):
        assert main(["config", "reset"]) == 0
        assert path.exists()
        assert main(["config", "reset"]) == 0
    assert not path.exists()
    assert next(path.parent.glob("config.toml.*.bak")).read_text() == "broken = ["
    assert main(["config", "list"]) == 0
