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
