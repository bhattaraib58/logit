import json

import pytest

from logit.cli import main
from logit.storage import database


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGIT_DATABASE", str(tmp_path / "logit.db"))
    monkeypatch.setenv("LOGIT_CONFIG", str(tmp_path / "config.toml"))


def test_stored_activity_and_explicit_links(capsys):
    def rows():
        assert main(["2026-12-20", "--sources", "local", "--format", "json"]) == 0
        return json.loads(capsys.readouterr().out)["days"]["2026-12-20"]

    assert not rows()
    assert not database.location().exists()
    for command in ("add", "block"):
        assert main([command, "Investigate", "--ticket", "PAY-142", "--date", "2026-12-20"]) == 0
    capsys.readouterr()
    records = rows()
    assert {r["kind"] for r in records} == {"blocker", "note"}
    assert {r["work_item"] for r in records} == {"PAY-142"}
    assert database.location().stat().st_mode & 0o077 == 0
    key = records[0]["identity"]
    assert main(["link", key, "API-5"]) == 0
    assert rows()[0]["work_item"] == "API-5"
    assert main(["unlink", key]) == 0
    assert rows()[0]["work_item"] == ""


def test_local_markdown(capsys):
    assert main(["block", "Waiting on support"]) == 0
    assert main(["--sources", "local", "--format", "markdown"]) == 0
    assert "Blocker · Waiting on support" in capsys.readouterr().out


def test_work_item_timeline(capsys):
    assert main(["add", "Ask <@someone>", "--ticket", "PAY-142"]) == 0
    assert main(["block", "Other", "--ticket", "APP-9"]) == 0
    capsys.readouterr()
    assert main(["work", "pay-142", "--format", "slack", "--sources", "local"]) == 0
    text = capsys.readouterr().out
    assert "Ask &lt;@someone&gt;" in text
    assert "Other" not in text


def test_plan_edit_and_remove(capsys):
    assert main(["plan", "Try patch", "--ticket", "PAY-5"]) == 0
    identity = capsys.readouterr().out.strip().split()[-1]
    assert main(["edit", identity, "Ship patch"]) == 0
    assert main(["--sources", "local", "--format", "text"]) == 0
    assert "Plan · Ship patch" in capsys.readouterr().out
    assert main(["remove", identity]) == 0
    assert main(["--sources", "local", "--format", "json"]) == 0
    assert not any(json.loads(capsys.readouterr().out)["days"].values())
    assert main(["remove", "git:abc"]) == 1


def test_short_id_ticket_links(capsys):
    from logit.storage import repositories

    assert main(["add", "Example"]) == 0
    identity = capsys.readouterr().out.split()[-1]
    assert main(["notes"]) == 0
    short = capsys.readouterr().out.split()[0]
    assert main(["link", "local:" + short, "PAY-10"]) == 0
    assert repositories.links() == {identity: "PAY-10"}
    assert main(["unlink", short]) == 0
    assert main(["link", "deadbeefdeadbeefdeadbeefdeadbeef", "PAY-10"]) == 1
    assert repositories.links() == {}
