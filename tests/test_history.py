import json
import os
import subprocess
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from logit.domain import Window


class History(unittest.TestCase):
    def test_dates(self):
        zone = ZoneInfo("America/Los_Angeles")
        for day, hours in [(date(2025, 3, 9), 23), (date(2025, 11, 2), 25)]:
            window = Window.ending(day, 0, zone)
            self.assertEqual(window.end - window.start, timedelta(hours=hours))

    def test_git(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)

            def git(*args, **env):
                subprocess.run(["git", "-C", folder, *args], check=True, env={**os.environ, **env}, capture_output=True)

            def report(*args):
                return json.loads(
                    subprocess.check_output(
                        ["logit", "standup", "--sources", "git", "-p", folder, "--tz", "UTC", "--format", "json", *args]
                    )
                )["days"]

            git("init")
            git("config", "user.name", "Test User")
            git("config", "user.email", "test@example.org")
            for timestamp in ["2020-01-01T00:00:00Z", "2020-01-01T23:59:59Z", "2020-01-02T00:00:00Z"]:
                git(
                    "commit",
                    "--allow-empty",
                    "-m",
                    "same subject",
                    GIT_AUTHOR_DATE=timestamp,
                    GIT_COMMITTER_DATE=timestamp,
                )
            day = "2020-01-01"
            rows = report("--date", day)[day]
            self.assertEqual(len(rows), 2)
            self.assertNotEqual(rows[0]["id"], rows[1]["id"])
            self.assertEqual(rows[0]["project"], repo.name)
            self.assertFalse(report("--date", day, "--email", "other@example.org")[day])
            for n in [0, 1, 10]:
                self.assertEqual(len(report("-d", str(n))), max(n, 1))

    def test_partial_report_and_invalid_range(self):
        with tempfile.TemporaryDirectory() as folder:
            command = ["logit", "standup", "-p", folder, "--format", "json"]
            partial = subprocess.run(
                command + ["--sources", "git,jira"],
                capture_output=True,
                env={**os.environ, "HOME": folder, "LOGIT_JIRA_TOKEN": "test"},
            )
            self.assertEqual(partial.returncode, 3)
            self.assertEqual(json.loads(partial.stdout)["complete"], {"git": True, "jira": False})
            for options in [["-d", "-1"], ["--date", "2025-10-10", "-d", "1"]]:
                self.assertEqual(subprocess.run(command + options, capture_output=True).returncode, 2)
