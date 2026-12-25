import pytest


@pytest.fixture(autouse=True)
def isolated_logit(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGIT_HOME", str(tmp_path))
    monkeypatch.delenv("LOGIT_PROFILE", raising=False)
    monkeypatch.delenv("LOGIT_AUTH_BACKEND", raising=False)
    monkeypatch.setenv("LOGIT_CONFIG", str(tmp_path / "config.toml"))
    monkeypatch.setenv("LOGIT_DATABASE", str(tmp_path / "logit.db"))
