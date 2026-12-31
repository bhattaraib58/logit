# Logit

Build a standup from Git commits, ticket changes, code reviews, meetings and notes. Logit runs locally and never sends your report.

```text
$ logit standup --format text
2026-12-24
  PAY-142
    15:20  Note · Fixed duplicate refunds
2026-12-25
  PAY-142
    09:15  Note · Reviewed the deployment plan
    10:30  Plan · Verify retries in staging
```

## Install

**From GitHub** with [uv](https://docs.astral.sh/uv/) and Git 2.37 or newer

```sh
uv tool install git+https://github.com/bhattaraib58/logit.git
```

**From Homebrew** using the stable release

```sh
brew tap bhattaraib58/logit https://github.com/bhattaraib58/logit.git
brew trust bhattaraib58/logit
brew install logit
```

### First run

1. Run `logit setup` to choose your projects folder, time zone, working days and whether reports show activity times. Reports automatically include Git and connected accounts. Logit saves preferences and credentials in `~/.config/logit/config.toml`.
2. Save your preferences. Choose **Connect or update accounts now?** to open the account picker. Use Space to select accounts and Enter to confirm. Press Enter with nothing selected to skip. Logit asks **yes or no** before each selected account. Press Enter to skip it and keep its existing settings. See the [account setup guide](#connect-accounts) for prerequisites. For **Outlook Calendar**, press Enter to choose `ics`, then paste your private link at the hidden prompt. This works from any directory without a `.env` file.
3. If a connection fails, retry it or press Enter to continue with the remaining accounts. Run `logit doctor` to check connections, then `logit` to see today's activity.

To try Git alone, run `logit --sources git` inside a repository.

### Manage accounts after setup

Use `logit auth` for one account at a time. For example, with Jira you can run

```sh
logit auth login jira
logit auth status jira
logit auth logout jira
```

Replace `jira` with `github`, `gitlab`, `google` or `outlook`. For Outlook, `login` starts Microsoft Graph sign-in. To add or replace an ICS link after setup, run

```sh
logit auth login outlook --ics
logit auth status outlook
```

Paste the published ICS URL at the hidden prompt. Logit downloads and parses the feed before replacing your saved link. On Homebrew versions without `--ics`, rerun `logit setup` and select Outlook Calendar.

### Edit configuration

Run `logit config path` to see the active file or `logit config open` to edit it. Each provider has a commented section. For example, you can change project keys or replace a subscription by editing the corresponding fields in place.

```toml
[jira]
site = "team.atlassian.net"
email = "you@example.com"
projects = ["PAY", "OPS"]
scoped = true
token = "your-private-token"

[outlook]
ics_url = "https://outlook.office.com/your-private-calendar.ics"
```

Google and Outlook may rotate their refresh tokens during sync. Logit manages `history_id` and `refresh_digest` in those sections to keep offline history available across rotations. Leave those fields unchanged when editing preferences.

## Daily commands

| Command                                          | Result                                               |
| ------------------------------------------------ | ---------------------------------------------------- |
| `logit setup`                                    | Configure projects, workdays and accounts            |
| `logit` / `logit yesterday`                      | Today's or yesterday's activity                      |
| `logit standup`                                  | Previous working day, today, open plans and blockers |
| `logit standup --edit --copy`                    | Edit a Markdown draft and copy it                    |
| `logit last 10` / `logit "last friday"`          | Ten days including today, or a specific day          |
| `logit week` / `logit month`                     | Daily activity this week or month                    |
| `logit report --from 2026-12-01 --to 2026-12-15` | Daily activity including both dates                  |
| `logit work PAY-142`                             | Activity linked to a ticket                          |
| `logit week --format markdown > weekly.md`       | Save a weekly report as Markdown                     |
| `logit last 10 --format json > activity.json`    | Export ten days of activity as JSON                  |
| `logit standup --format slack --copy`            | Copy a Slack-formatted standup                       |
| `logit today --format text > today.txt`          | Save today’s activity as plain text                  |
| `logit doctor`                                   | Check repositories, accounts and storage             |
| `logit --help`                                   | Show common commands                                 |
| `logit help all`                                 | List every command                                   |
| `logit help standup`                             | Show standup options and examples                    |

On Monday, the default standup covers Friday and Monday. Use `logit standup -d 10` for ten calendar days. Terminal reports show individual activities grouped by date with full spacing and counts by default.

Reports show activity times and meeting ranges by default. To hide them, answer **No** during `logit setup` or set `show_time = false` under `[defaults]` in `~/.config/logit/config.toml`. Override this for one report with `logit standup --time` or `logit standup --no-time`. Date headings, chronological order and JSON timestamps stay unchanged. Use `--compact` for one report or set `compact = true` under `[defaults]` in `config.toml` to reduce spacing and hide counts.

## Track work outside Git

```sh
logit add "Reviewed the deployment plan"
logit plan "Verify retries in staging" --ticket PAY-142
logit block "Waiting for staging credentials"
logit notes
```

Plans and blockers carry forward in both default and ranged standups (`logit standup -d 10`) until you run `logit done` or `logit unblock`. Run `logit edit` or `logit remove` to pick an entry, or pass a short ID from `logit notes`. Removing by ID skips confirmation. You can also use a short ID to assign or clear a ticket with `logit link ab12cd34 PAY-142` or `logit unlink ab12cd34`.

## Connect accounts

The default `sources = []` under `[defaults]` enables automatic discovery. To limit every report, set `sources = ["git", "jira"]` in `config.toml`. Use `logit yesterday --sources git,jira` to limit a report. Expand a service below for setup.

<details>
<summary>Jira Cloud</summary>

1. Open [Atlassian API tokens](https://id.atlassian.com/manage-profile/security/api-tokens). Choose **Create API token with scopes**, select Jira and grant `read:jira-user` and `read:jira-work` where available.
2. Run `logit auth login jira`. Enter your site, account email and project keys such as `PAY,OPS`. Confirm the token type and paste the token at the hidden prompt.
3. Run `logit last 10 --sources jira` to see status changes you made. Mention ticket keys in commits to group related work.

</details>

<details>
<summary>Google Calendar</summary>

1. [Enable the Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com) in your Google Cloud project. Configure Google Auth Platform branding and audience. If the app is in testing, add the calendar owner as a test user.
2. Create a [Desktop app OAuth client](https://console.cloud.google.com/auth/clients). Copy the client ID and secret from the downloaded desktop app JSON.
3. Run `logit auth login google`. Enter those two values once. Finish sign-in in the browser and return to Logit. If no tab opens, use the terminal link on the same computer.

</details>

<details>
<summary>Outlook Calendar</summary>

**ICS subscription** works without an Azure app. In [Outlook Calendar](https://outlook.live.com/calendar/), open **Settings → Calendar → Shared calendars → Publish a calendar**. Choose the detail level, publish and copy the **ICS** link. Run `logit setup`, select Outlook Calendar, choose the published ICS feed and paste the link. Anyone with the link can read the published details. Select **Unpublish** in Outlook to revoke it.

**Microsoft Graph** supports multiple calendars. In [Microsoft Entra](https://entra.microsoft.com/), register a desktop app with the redirect URI `http://localhost` and delegated `Calendars.ReadBasic` permission. Run `logit auth login outlook`, enter the application ID and press Enter for the default tenant (`common`), or enter your tenant ID. Complete sign-in in your browser.

A successful ICS login replaces the saved Graph refresh token. A successful Graph login replaces the ICS link.

</details>

<details>
<summary>GitHub and GitLab</summary>

Run `logit auth login github`, `logit auth login gitlab` or select the provider in `logit setup`. Enter comma-separated repositories such as `owner/repo`. Press Enter to keep an existing list. Logit checks the account and repository access before saving the token and repositories together. Use a read-only token with access to pull requests and issues on GitHub.com or `read_api` access on GitLab.com. Logit collects pull or merge requests, reviews, comments and issue activity. Edit repository lists with `logit config open`.

</details>

## Profiles, storage and privacy

- **Profiles** — Run `logit --profile work setup`, then `logit --profile work standup`. Each profile has separate settings, saved logins and history.
- **Offline history** — Run `logit sync -d 10` before `logit last 10 --offline`. Use `logit cache status` to inspect saved history. `logit cache clear` removes synced activity and keeps manual entries and links.
- **Storage** — Settings and plaintext SQLite history live under `~/.config/logit/` by default. `logit config --no-persistence` stops new syncs. Running `logit config --retention-days 30` immediately deletes older synced dates.
- **Credentials** — Run `logit config open` to edit the current profile. The file contains plaintext secrets. Keep it private and out of version control. On macOS and Linux, use `chmod 600 ~/.config/logit/config.toml` if an editor changes its permissions.

## Troubleshooting

Run `logit doctor` to check connections or `logit doctor --offline` for local checks. If commits are missing, try `logit --email you@example.com`. For missing meetings, try `logit yesterday --sources outlook --refresh` or substitute `google`. Add `--verbose` for timing and cache details.

[Contributing](CONTRIBUTING.md) · [GPL-3.0 license](LICENSE)
