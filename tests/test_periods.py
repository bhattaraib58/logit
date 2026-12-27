import json
from datetime import UTC, date
from unittest.mock import patch

import pytest

from logit import paths
from logit.cli import main
from logit.domain import SyncResult
from logit.domain.dates import select


def test_period_reports(capsys):
    window, _ = select("month", date(2024, 2, 29), UTC)
    assert window.first == date(2024, 2, 1) and window.last.day == 29
    for day in ("2024-02-28", "2024-02-29", "2024-03-01"):
        assert main(["add", day, "--date", day, "--tz", "UTC"]) == 0
    capsys.readouterr()
    assert (
        main(
            [
                "report",
                "--from",
                "2024-02-28",
                "--to",
                "2024-02-29",
                "--tz",
                "UTC",
                "--sources",
                "local",
                "--format",
                "json",
            ]
        )
        == 0
    )
    data = json.loads(capsys.readouterr().out)
    assert list(data["days"]) == ["2024-02-28", "2024-02-29"]
    assert data["days"]["2024-02-29"][0]["title"] == "2024-02-29"
    assert "standup" not in data
    assert main(["month", "--sources", "local", "--format", "text"]) == 0
    assert capsys.readouterr().out.strip()
    with pytest.raises(SystemExit):
        main(["report", "--from", "2024-03-01", "--to", "2024-02-28"])


def test_profile_email_scope_and_doctor(capsys):
    work = ["--profile", "work"]
    assert main([*work, "config", "--email", "Me@company.test"]) == 0
    with patch("logit.providers.git.repository.collect", return_value=SyncResult()) as collect:
        assert main([*work, "sync", "--source", "git"]) == 0
        assert collect.call_args.args[-1] == {"me@company.test"}
        assert main(["--sources", "git"]) == 0
        assert not collect.call_args.args[-1]
        assert main([*work, "--sources", "git", "--email", "override@test"]) == 0
        assert collect.call_args.args[-1] == {"override@test"}
    assert main([*work, "doctor", "--offline", "--sources", "git"]) == 0
    text = capsys.readouterr().out
    assert "Healthy" in text and "Last sync" in text and "just now" in text
    paths.database().write_bytes(b"corrupted" * 20)
    assert main(["doctor", "--offline", "--sources", "git"]) == 1
    assert "! Database" in capsys.readouterr().out


def test_doctor_connected_counts_and_failed_auth(monkeypatch, capsys):
    from logit.network import SourceError

    monkeypatch.setenv("LOGIT_AUTH_BACKEND", "env")
    monkeypatch.setenv("LOGIT_JIRA_TOKEN", "example")
    monkeypatch.setenv("LOGIT_GITHUB_TOKEN", "example")
    monkeypatch.setenv("OUTLOOK_ICS_URL", "https://outlook.live.com/hidden")
    paths.config().write_text('[jira]\nprojects = ["A","B","C"]\n[github]\nrepositories=["team/repo"]')
    with (
        patch("logit.providers.jira.provider.collect", return_value=[]),
        patch("logit.providers.outlook.provider.ics.download", return_value="BEGIN:VCALENDAR\nEND:VCALENDAR"),
        patch("logit.providers.github.provider.collect", side_effect=SourceError("HTTP 401. Authentication expired")),
    ):
        assert main(["doctor", "--sources", "jira,github,outlook"]) == 1
    text = capsys.readouterr().out
    assert "3 configured projects" in text and "ICS subscription active" in text
    assert "Authentication expired" in text and "hidden" not in text
