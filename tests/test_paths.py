import sqlite3
from contextlib import closing
from pathlib import Path

from logit import paths
from logit.cli import main


def test_migrate_once(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for name in ("LOGIT_HOME", "LOGIT_CONFIG", "LOGIT_DATABASE"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / ".config/logit"
    root.mkdir(parents=True)
    (root / "google-credentials.json").write_text("legacy")
    for profile in ("", "work"):
        old = tmp_path / ".local/share/logit"
        if profile:
            old = old / "profiles/work"
        old.mkdir(parents=True)
        with closing(sqlite3.connect(old / "logit.db")) as db:
            db.execute("CREATE TABLE sample(id INTEGER)")
        assert main([*(["--profile", profile] if profile else []), "config"]) == 0
        new = root / ("data/profiles/work.db" if profile else "data/logit.db")
        assert new.is_file()
        with closing(sqlite3.connect(new)) as db:
            assert db.execute("SELECT count(*) FROM sample").fetchone() == (0,)
    assert paths.client("google").read_text() == "legacy"
    paths.client("google").write_text("updated")
    paths.migrate()
    assert paths.client("google").read_text() == "updated"
    monkeypatch.setenv("LOGIT_HOME", str(tmp_path / "custom"))
    paths.migrate()
    assert not paths.database().exists()
    assert paths.config() == tmp_path / "custom/config.toml"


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
