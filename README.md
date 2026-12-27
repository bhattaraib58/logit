# Logit

Group Git commits, Jira transitions, pull requests, reviews, meetings and local notes into daily work items. Logit runs as a single CLI with no server or AI service.

## Setup

Choose one installation method.

### Install from GitHub with uv

Install Git (2.37 or newer) and [uv](https://docs.astral.sh/uv/). This installs the default branch.

```sh
uv tool install git+https://github.com/bhattaraib58/logit.git
logit setup
logit
```

### Install a stable release with Homebrew

```sh
brew tap bhattaraib58/logit https://github.com/bhattaraib58/logit.git
brew install logit
logit setup
logit
```

This repository doubles as the Homebrew tap. Run `brew tap` once with the full URL. The [formula](Formula/logit.rb) tracks stable GitHub releases. If another tap also supplies Logit, use `brew install bhattaraib58/logit/logit`.

```sh
brew update
brew upgrade bhattaraib58/logit/logit
```

### Releasing a version

Run `uv version X.Y.Z` on your feature branch and commit `pyproject.toml`, `uv.lock` and the updated changelog. When you merge into `main`, a version increase automatically triggers a tag and GitHub release after CI passes. The workflow updates the Homebrew formula after testing it on macOS and Linux. Ordinary merges run CI only.

See [release instructions](CONTRIBUTING.md#github-and-homebrew-releases) for permissions and retries.

### Develop locally

Run these commands from the repository root.

```sh
uv tool install --editable .
logit setup
logit doctor
logit
```

The editable install follows changes in this checkout. Keep the checkout in place. For a standalone copy, use `uv tool install .`. If the shell cannot find `logit`, run `uv tool update-shell` and reopen your terminal. Setup is optional. Try `logit --sources git` inside a repository to get started without accounts.

For development, `uv sync --locked` installs the project environment. All commands also work through `uv run logit` or `uv run python -m logit` in the checkout.

## Everyday commands

Run `logit` for today. Use `logit --help` for a short guide or `logit help all` for the complete index. Help works before setup.

| To explore | Run |
| --- | --- |
| Reports, dates and tickets | `logit report` |
| Notes, plans, blockers and links | `logit notes` |
| Account actions | `logit auth` |
| Saved history | `logit cache` |
| Examples and options for a command | `logit help standup` or `logit standup --help` |

You can use either the group or the direct command. For example, `logit notes plan "Test refunds"` and `logit plan "Test refunds"` save the same kind of entry. Likewise, `logit report week` and `logit week` produce the same report.

Use `-s` for sources and `-f` for report format. Both `--source` and `--sources` work wherever a source filter is available. Cache commands accept one source at a time.

```sh
logit yesterday -s git,jira
logit standup -f markdown
logit notes add "Checked refunds" --ticket PAY-42
logit report month --profile work
```

### Daily shortcuts

| Command | Result |
| --- | --- |
| `logit` | Today's activity |
| `logit yesterday` | Previous calendar day |
| `logit standup` | Previous working day and today, skipping intervening days |
| `logit week` | Work grouped across Monday through today |
| `logit month` | Work grouped from the first of this month through today |
| `logit report --from 2026-12-01 --to 2026-12-25` | Summary including both endpoints in the report time zone |
| `logit ui` | Browse the last ten days interactively |
| `logit week --details` | Daily timeline for this week |
| `logit last 10` | Ten calendar days including today |
| `logit "last friday"` | Most recent Friday strictly before today. Quotes are optional. |
| `logit 2026-12-23` | One historical date |
| `logit add "Reviewed deployment plan"` | Save a note |
| `logit standup --edit --copy` | Edit Markdown locally and copy it |
| `logit config --edit` | Change preferences interactively |

On Monday, `standup` shows Friday and Monday with the default workweek. Use `logit` or `logit standup -d 1` for today alone. Explicit `-d N` and `--date YYYY-MM-DD` still override the workday selection. Both 0 and 1 mean today.

Rich terminal reports group work by ticket and show separate sections for other development, notes and meetings. Open linked tickets in terminals that support hyperlinks. Symbols reflect the last observed transition for each date. ✓ indicates completion, ◐ active work, ○ a blocker and · an unclassified state. Use `--details` to inspect individual commits and timestamps. Scheduled minutes sum event durations, including overlaps. They do not measure attendance. Use `--compact` to hide counts, `--no-compact` to override a saved preference and `--show-empty` to keep inactive dates in a range. JSON always retains the requested dates.

```sh
uv run logit last 10 -p ~/projects --compact
uv run logit standup --edit --copy
uv run logit week --format markdown > weekly.md
uv run logit standup --date 2026-12-23 --tz America/Los_Angeles --format json
```

`--edit` opens a temporary report in VISUAL, EDITOR or vi. Save and close the editor to print the result. `--copy` copies Markdown by default, or plain text with `--format text`. It uses pbcopy, wl-copy, xclip or clip.exe. Review the report before sharing. Editing does not change source data.

## Reports and interactive timeline

Week, month and custom reports group work across the period. Use `--details` to review individual dates and times, `--show-empty` to include gaps and `--format json` for the full daily data. For example, `logit report --from 2026-12-01 --to 2026-12-25 --format markdown > december.md` writes a retrospective. Scheduled meeting duration is not a measure of hours worked.

`logit ui -d 30` loads thirty dates once. Use left/right to change dates, up/down to move, Enter to expand or collapse a group, **s** to cycle through sources, and **q** to quit. Use `--offline` with synced data or `--sources git,jira` to restrict collection. A terminal is required.

Press **/** to search the loaded dates by title, project, source or ticket. Enter jumps to the latest match. Use **p/n** to jump between previous and next nonempty dates under the current filters, **g/t** for the first and latest dates, **a** to expand or collapse all groups and **?** for help. Escape cancels a search or clears the active filter. Navigation never fetches more data.

Rich is built in. If Textual is installed alongside Logit the viewer uses it automatically. Use `logit ui --rich` to force Rich. To try Textual in a checkout without changing the project dependencies, run `uv run --with "textual>=1" logit ui`. For a tool install, include `--with "textual>=1"` in the uv installation command.

## Standup summaries

In an interactive terminal press **c** to copy Markdown, **e** to edit the draft, **d** for details or **q** to exit. Copy uses your most recent edit. Nothing is sent. Use `logit standup --no-input` to print and exit. Piped output and explicit formats also skip the controls.

The default brief uses your last recorded Jira transitions to suggest follow-ups for active work. A plan or blocker you record today for the same ticket suppresses the suggestion. Suggestions are labeled separately. A blocked transition shows the last observed status. Another teammate may have changed it since.

`uv run logit standup` groups work by ticket and separates plans, reported blockers and scheduled meetings. It uses recorded activity only. Add a plan explicitly with `logit plan`. Use `standup --details` for the full timeline. Explicit date ranges keep the timeline by default. Try `uv run logit standup -d 10 --summary` for a brief covering ten dates. JSON retains daily activity alongside the generated standup.

## Work items and manual links

Inspect one ticket over the past ten dates or set a longer window. Keys can come from local activity even if Jira is disconnected.

```sh
uv run logit add "Investigated refund retries" --ticket PAY-142
uv run logit plan "Test the retry limit" --ticket PAY-142
uv run logit block "Waiting for staging credentials" --ticket PAY-142
uv run logit work PAY-142 -d 14
uv run logit work PAY-142 --sources local --format slack
```

Use `--date YYYY-MM-DD` on `add`, `plan` or `block` to backdate an entry. Plans and blockers (including existing ones) stay open until you run `logit done ID` or `logit unblock ID`. The default standup carries them forward with their original dates when `local` is included. Its JSON includes an `open` list. Completion adds a dated outcome, preserving the original timeline. Explicit date reports only show events in the selected range. Use a full local ID or a unique prefix of at least four hexadecimal characters. Slack output is copyable text and sends nothing.

Run `logit notes` to list entries and short IDs, or `logit notes --help` to see all actions. In a terminal, run `logit edit`, `logit remove`, `logit done` or `logit unblock` without an ID to pick an entry with the arrow keys. Press Enter to select or q to cancel. Interactive removal asks for confirmation. Supplying an explicit ID removes the entry immediately.

Use the ID printed when saving an entry to update it with `uv run logit edit local:ID "Revised text"` or delete it with `uv run logit remove local:ID`. These commands affect only local entries.

Logit groups each activity once. Jira status changes stay on their original ticket. For other entries, a manual link wins over inferred references. Matching looks for ticket keys in subjects, pull request titles and branch names, then repository-scoped issue references such as `team/project#42` and GitHub or GitLab issue URLs. Reviews follow the parent change when available. Git uses currently visible branch tips and avoids assigning ambiguous shared ancestry. An unambiguous match between a Git branch and a pull or merge request in a matching repository can associate commits with the ticket in its title. Deleted branch names cannot always be recovered. Meeting titles never trigger automatic links.

To override a match, find the row's `identity` in JSON. Replace the example identity below with the complete value, including the source prefix. Unlinking restores automatic matching.

```sh
uv run logit last 10 --format json
uv run logit link git:FULL_COMMIT_SHA PAY-142
uv run logit unlink git:FULL_COMMIT_SHA
```

JSON rows include `kind`, `identity`, `work_item`, `related` and `branch`. A work query filters by the primary work item. Explicit links also work through an optional `[associations]` table in your settings with entries such as `"git:FULL_COMMIT_SHA" = "PAY-142"`. SQLite links take precedence.

Automatic discovery includes `local` once you save an entry. If you selected fixed sources, include `local` to see manual entries.

## Configuration and storage

Logit creates files as needed under `~/.config/logit/`. Set `LOGIT_HOME` to choose a different root.

```text
~/.config/logit/
├── config.toml
├── profiles/
│   ├── work.toml
│   └── personal.toml
├── credentials/
│   ├── google.json
│   ├── secrets.toml                 # Only with the file backend
│   └── profiles/work/secrets.toml
└── data/
    ├── logit.db
    └── profiles/work.db
```

SQLite holds the activity cache. There is no separate cache directory. Keep this tree private and out of source control and shared backups.

```sh
logit config path     # Print the active TOML path
logit config list     # Show preferences and storage locations
logit config open     # Open the TOML file in VISUAL or EDITOR
logit config reset    # Confirm, then move settings to a backup beside the file
```

Reset keeps credentials, local entries and cached activity. It restores the default credential selection. To remove saved credentials, log out while their backend is selected.

**Upgrading** — On first use of each profile in the default home, Logit copies its previous database from `~/.local/share/logit/` using SQLite backup. It also copies legacy `~/.config/logit/google-credentials.json` into `credentials/`. Existing destinations are preserved. Project files remain in place. The old copies remain on disk outside retention and cache clearing. After verifying your history and logins, you can remove the old copies. Leaving originals in place allows them to be imported again if you delete a destination. A custom `LOGIT_HOME` skips legacy imports. Explicit `LOGIT_CONFIG` and `LOGIT_DATABASE` paths take precedence for those files. Keyring entries follow the profile name regardless of home.

### Credential storage

Select a backend during interactive setup or run `logit config --auth-backend env`. The equivalent TOML is

```toml
[auth]
backend = "env"
```

| Backend | Behavior |
| --- | --- |
| `auto` (default) | Use environment overrides when present and the native keyring for saved logins. A missing keyring never enables file storage. |
| `keyring` | Explicitly select the native system store for saved credentials. Environment overrides still apply. |
| `file` | Explicitly opt into **unencrypted** credentials in the profile's secrets.toml. Environment overrides still apply. |
| `env` | Read tokens and ICS URLs only from the environment. Skip the keyring, secrets.toml and Outlook .env. Interactive login and refresh token storage are disabled. |

Use `LOGIT_AUTH_BACKEND` to override the saved selection for a process. Supply `LOGIT_JIRA_TOKEN`, `LOGIT_GITHUB_TOKEN`, `LOGIT_GITLAB_TOKEN`, `LOGIT_GOOGLE_TOKEN`, `LOGIT_OUTLOOK_TOKEN` or `OUTLOOK_ICS_URL` as needed. Calendar token variables take access tokens that you renew externally. Jira also needs its site and account settings below.

Switching backends leaves existing credentials in their previous store. Sign in again to populate the new store. Run `logit doctor --offline` to check local configuration. If your desktop keyring is unavailable, select `env` for headless use or explicitly choose `file`. File storage creates private directories and uses atomic updates. On Unix it rejects secrets files accessible to other users. On Windows keep the directory in a private user location and check inherited permissions, especially for existing directories.

## Profiles and project settings

Use the arrow keys and Space to select workdays and integrations in setup. Press Enter to confirm. Automatic discovery includes Git and connected accounts. Choose fixed sources to restrict reports. Outlook offers an ICS subscription or Microsoft OAuth. OAuth requires your own client registration. The project Google credentials file takes precedence over `credentials/google.json` in the Logit home. For Outlook, copy `.env.example` to `.env` if you do not already have one. Uncomment the lines for one connection method and replace the placeholders. Exported variables override file values. Named profiles and the environment-only backend skip `.env`, so export the variables for those invocations.

```sh
logit --profile work setup
logit --profile work config --email me@company.example --email alias@company.example
logit --profile work sync
logit --profile work standup
logit --profile personal setup
```

Choose the projects directory in each profile's setup. Saved Git email filters apply to reports, cache scopes, diagnostics and sync. A command-line `--email` overrides the saved list. Use `logit --profile work config --email ""` to restore repository defaults.

Put `--profile NAME` before the command or after its arguments, or set `LOGIT_PROFILE`. Named profiles have independent TOML files in `~/.config/logit/profiles/`, separate saved credentials and databases in `~/.config/logit/data/profiles/`. Only the unnamed profile reads the project Outlook .env file, unless environment-only mode is selected. Explicit environment tokens, feed URLs and OAuth client registrations can apply across profiles. Unset environment credentials when switching accounts.

For an explicit project override, run `LOGIT_CONFIG="$PWD/.logit.toml" logit setup` and use the same variable when running reports. This selects a settings file. Use a named profile to separate stored accounts and history.

## Sync and offline history

Run `sync` to start saving activity for the selected sources and settings. Until then, reports fetch live activity. Sync defaults to ten dates.

```sh
uv run logit sync -d 10
uv run logit last 10 --offline
uv run logit cache status
uv run logit sync --source jira -d 30 --full
uv run logit cache clear --source jira
```

Sync refreshes today and yesterday and fills missing or stale dates. Ordinary reports reuse synced data for five minutes for today and yesterday and 24 hours for older dates. Online reports always refresh today's Git history. Logit fetches adjacent dates together. Use `--full` to pick up older edits immediately. Each Outlook ICS refresh downloads the whole feed.

Use `-v` or `--verbose` on reports and sync for per-source timing, activity counts and cache details on stderr. Errors and fallback warnings always remain visible.

A green check means the source completed successfully, even if it returned zero meetings. To recheck a day immediately, run `logit yesterday --sources google,outlook --refresh`. This bypasses the freshness timer and updates only previously synced sources. Failed refreshes keep the last saved results with a warning. Google reads the primary calendar by default. All-day, cancelled and declined calendar events are excluded when the source provides those fields.

Offline reports read matching snapshots and local entries without contacting providers. Use the same time zone, project path and source settings as the sync. Missing dates are reported as incomplete. A failed refresh preserves previous snapshots and reports the error. Run `uv run logit doctor --offline` to check saved coverage and last sync times.

### Privacy and retention

```sh
logit config --retention-days 30
logit config --no-persistence
logit config --persistence
logit config --retention-days 0
```

**Setting a retention limit immediately deletes older synced dates** across sources in the current database. Logit checks the limit again on reports, sync and other settings-aware commands. The count includes today in the configured time zone. Older dates remain available online. Zero means unlimited retention, the default.

Disabling persistence makes online reports fetch live and disables sync. Existing snapshots remain available with `--offline`. Use `logit cache clear` to remove them. Manual entries and links are always saved until explicitly removed. If you manage a handwritten `[defaults]` table, edit `retention_days` and `persistence` there directly.

SQLite stores notes, plans, blockers, links and synced history in plain text in `~/.config/logit/data/logit.db` with owner-only permissions on creation. Set `LOGIT_DATABASE` to change the location. Refresh deadlines do not delete history. Run `uv run logit cache clear` to remove all snapshots while keeping local entries and manual links.

## Preferences and diagnostics

- `uv run logit setup` prompts for a projects directory, time zone, working days, sources and display density. Confirm to save. You can then connect accounts or skip that step to keep your logins. Choose the parent of your repositories to scan multiple projects.
- `uv run logit config` displays preferences and the configuration path without printing tokens. Setup manages a marked block in `~/.config/logit/config.toml` and preserves provider sections. Set `LOGIT_CONFIG` for an alternate file. Command flags override saved defaults.
- `uv run logit doctor` checks Git discovery and requests today's activity from configured accounts. It reports configured Jira project counts, Outlook subscription health, credential errors, database integrity and the age of the most recent matching sync without displaying event titles. Use `--offline` for local checks only or `--sources jira` to diagnose a specific integration.
- Sources fetch concurrently with up to four workers. A failing source reports an error while the others finish. Reports retain the selected source order for diagnostics.

- **Git** uses the enclosing repository or scans non-hidden directories up to three levels down. It reads local refs, skips merges and uses committer timestamps with each repository's configured author name. Pass `--email work@example.org --email other@example.org` to select exact author emails instead.
- **Time** defaults to the system time zone on macOS and Linux. Pass an IANA name with `--tz` to override.
- **Output** defaults to Rich on terminals and plain text in pipes. Use `--format rich|text|markdown|slack|json` to override it. Exit codes are 0 for success, 1 for collection failure, 2 for invalid arguments and 3 for partial reports. Check stderr or JSON's complete map before sharing.

## Connected sources

With automatic discovery, `uv run logit standup -d 10` includes Git, every account with a saved login or environment token, and Outlook when an ICS subscription is configured. Client registration files alone do not count as a login. Logit checks stored credentials locally and refreshes OAuth tokens during collection. Failed sources report errors alongside available results.

Pass `--sources git` for an offline report without credential checks, or `--sources git,google` to select only those sources. Logit includes [keyring](https://keyring.readthedocs.io/) for saved accounts.

| Source | What to create | Where to save it |
| --- | --- | --- |
| [Jira Cloud](#jira-cloud) | Atlassian API token | Paste it into the hidden login prompt |
| [Google Calendar](#google-calendar) | Desktop OAuth client | `google-credentials.json` beside `pyproject.toml` |
| [Outlook ICS](#published-ics-feed) | Published calendar link | `OUTLOOK_ICS_URL` in `.env` beside `pyproject.toml` |
| [Outlook via Microsoft Graph](#microsoft-graph) | Microsoft desktop app registration | `LOGIT_OUTLOOK_CLIENT_ID` in `.env` beside `pyproject.toml` |

Run the commands below from the Logit checkout. Set up only the sources you use. Git ignores the local credential files and `.env`. Keep their contents out of chat, screenshots and commits.

### Optional calendar settings

To change calendar selection or hide titles, edit `~/.config/logit/config.toml` with just the sections you use. Google and Microsoft Graph default to the primary calendar. Replace primary with a list of calendar IDs to select other calendars.

```toml
[google]
calendars = ["primary"]
hide_titles = false

[outlook]
calendars = ["primary"]
hide_titles = false
```

Set `hide_titles = true` to display meetings as Busy. For Outlook ICS, the feed URL selects the calendar. Review reports before sharing, especially JSON which includes identifiers.

## Jira Cloud

1. Sign in to [Atlassian API tokens](https://id.atlassian.com/manage-profile/security/api-tokens) with the account you use for Jira.
2. Select **Create API token with scopes**. Name it Logit, choose an expiration date and select **Jira**.
3. Select the read scopes `read:jira-user` and `read:jira-work` where classic scopes are available. Review the permissions, create the token and copy it before closing the dialog. See [Atlassian’s token guide](https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/).
4. Run `uv run logit auth login jira`. Enter your site (for example, `team.atlassian.net`), account email and comma-separated project keys such as `PAY,OPS`. For ticket `PAY-42`, the key is `PAY`.
5. Press Enter for a scoped token. If you used **Create API token** without scopes, enter `n`. Paste the token at the hidden prompt and press Enter.

Logit verifies your account and tests issue search before saving the settings and token in your selected credential store. Test a range in which you moved a ticket.

```sh
uv run logit auth status jira
uv run logit standup --sources jira -d 10
```

Status checks local storage only. Run login again to change projects or replace an expired token. `uv run logit auth logout jira` removes the local record. Revoke tokens separately in Atlassian.

Logit includes status transitions you made, including reopened issues, even without a matching commit. It checks authors and timestamps in issue history. Commits mentioning matching issue keys appear under the same ticket. The report excludes edits without a status change and moves by other users or automation.

Older token-only logins and `LOGIT_JIRA_TOKEN` use the following section in `~/.config/logit/config.toml`. Set scoped to true for a scoped API token.

```toml
[jira]
site = "example.atlassian.net"
email = "you@example.org"
projects = ["PAY", "OPS"]
scoped = false
```

## Google Calendar

1. Open [Google Cloud Console](https://console.cloud.google.com/), select or create a project and [enable the Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com). Keep the same project selected throughout setup.
2. Under **Google Auth Platform → Branding**, choose **Get started** if prompted. Enter an app name such as Logit, your support email and contact details. For a personal Google account, select **External** as the audience.
3. If the external app is in testing, open **Audience → Test users → Add users**. Add the email address that owns the calendar you want to read and save it. This can differ from the account that created the project.
4. Open [Google Auth Platform → Clients](https://console.cloud.google.com/auth/clients), select **Create client**, choose **Desktop app** and name the client Logit. A Web application client will not work with Logit’s browser callback.
5. Create the client, download the JSON and rename it to `google-credentials.json`. Place it beside `pyproject.toml`. The file should contain an `installed` section. See [Google’s Calendar setup guide](https://developers.google.com/workspace/calendar/api/quickstart/python).
6. Run the login command below. Select the calendar account in the browser and grant read-only calendar event access. Return to the terminal and run the standup command to verify meeting titles and times.

```sh
uv run logit auth login google
uv run logit standup --sources google -d 10
```

Keep the JSON file for token refresh. Logit stores the refresh token in your selected credential store. To switch accounts, run login again. A standalone installation looks for the JSON in the current directory. Both installations fall back to `~/.config/logit/credentials/google.json`. Setting both `LOGIT_GOOGLE_CLIENT_ID` and `LOGIT_GOOGLE_CLIENT_SECRET` overrides the file.

## Outlook setup

### Published ICS feed

This option needs no Azure registration or Microsoft login in Logit. **Anyone with the link can read the published details.** If you cannot share those details, use [Microsoft Graph](#microsoft-graph) instead.

1. Open [Outlook Calendar](https://outlook.live.com/calendar/) in a browser. Go to **Settings → Calendar → Shared calendars**.
2. Under **Publish a calendar**, select your calendar. Choose the least detail that includes the meeting titles you need. Availability-only feeds cannot show titles.
3. Select **Publish** and copy the **ICS** link. The HTML link opens a web page that Logit cannot parse. See [Microsoft’s publishing instructions](https://support.microsoft.com/en-us/outlook/share-your-calendar-in-outlook-com).
4. Either run `uv run logit setup`, choose Outlook and enter the link at the hidden ICS prompt to save it in your selected credential store, or open or create `.env` beside `pyproject.toml`. Add the following line, replacing the entire example URL with your link. Preserve any other entries.

```dotenv
OUTLOOK_ICS_URL=https://outlook.live.com/owa/calendar/EXAMPLE/calendar.ics
```

Save the file and test the feed. Skip `auth login outlook` for ICS.

```sh
uv run logit standup --sources outlook -d 10
```

Published history may be limited. A standalone installation reads `.env` from the current directory. The environment variable overrides the file and both take precedence over a saved feed. Set `OUTLOOK_ICS_URL` to an empty string to use Graph instead. `uv run logit auth logout outlook` removes the saved Graph and ICS entries from the active store. It leaves your external settings untouched. To revoke the link, select **Unpublish** in Outlook. Removing it locally does not revoke it.

The reader handles timed meetings, daily through yearly recurrence rules, exclusions and rescheduled instances. It skips cancelled and all-day events. A feed may omit your RSVP status. Use Graph for account-specific RSVP filtering and multiple calendars.

### Microsoft Graph

1. In [Microsoft Entra](https://entra.microsoft.com/), open App registrations → New registration. Name the app Logit and select the audience for the account that owns your calendar.
2. Under Authentication → Add a platform → Mobile and desktop applications, register `http://localhost` for the system browser. See [Microsoft's desktop registration guide](https://learn.microsoft.com/en-us/entra/identity-platform/scenario-desktop-app-registration).
3. Under API permissions, add Microsoft Graph delegated [Calendars.ReadBasic](https://learn.microsoft.com/en-us/graph/api/calendar-list-calendarview?view=graph-rest-1.0). Logit requests offline_access at sign-in for token refresh. No client secret is needed.
4. Add the following settings to `.env` beside `pyproject.toml` or export them in your shell. For a standalone installation, use the current directory. Replace the client ID with the Application (client) ID from Overview. If you previously used Outlook JSON, transfer its `client_id` and `tenant_id` manually. Logit no longer reads that file.

```dotenv
OUTLOOK_ICS_URL=
LOGIT_OUTLOOK_CLIENT_ID=your-application-client-id
LOGIT_OUTLOOK_TENANT_ID=common
```

Leave the ICS URL empty to select Graph. The tenant defaults to `common` for both work and personal accounts. Use `consumers` for personal accounts, `organizations` for multiple organizations, or the Directory (tenant) ID for one organization.

```sh
uv run logit auth login outlook
uv run logit standup --sources outlook -d 10
uv run logit standup --sources git,google,outlook -d 10
```

## GitHub and GitLab

Both integrations are optional. Setup prompts for repositories when connecting a code host for the first time. To configure them manually, add only the repositories you want to read to `~/.config/logit/config.toml` alongside any existing settings.

```toml
[github]
repositories = ["owner/repo"]

[gitlab]
repositories = ["group/project", "group/subgroup/another-project"]
```

Use a read-only token that can read your account and the specified projects. For GitHub, grant read access to pull requests and issues in the selected repositories. For GitLab.com use a token with read API access. Run only the login commands for services you use, paste tokens at the hidden prompts, then check access.

```sh
uv run logit auth login github
uv run logit doctor --sources github
uv run logit auth login gitlab
uv run logit doctor --sources gitlab
uv run logit last 10 --sources git,github,gitlab
```

The environment alternatives are `LOGIT_GITHUB_TOKEN` and `LOGIT_GITLAB_TOKEN`. The readers query GitHub.com and GitLab.com only. Both integrations include your opened requests, merges of your requests and merges you performed on other authors’ requests when the API identifies you as the merger. A merge can appear even if the request predates the window.

- GitHub captures [submitted reviews](https://docs.github.com/en/rest/pulls/reviews), including changes requested, and [inline review comments](https://docs.github.com/en/rest/pulls/comments).
- GitLab reads [merge request notes](https://docs.gitlab.com/api/notes/), including discussion and diff comments. Approval, withdrawal and requested-change events depend on recognizable system notes. Actions missing from the notes feed or using unfamiliar wording may be absent.
- Both capture issues you opened and closures you performed, including issues subsequently reopened. Attribution uses [GitHub issue events](https://docs.github.com/en/rest/issues/events) and [GitLab state events](https://docs.gitlab.com/api/resource_state_events/). Review and comment activity stores the event label and parent title, excluding comment bodies.

Large projects can require many requests. Set `issues = false` under either code host to skip issue history if permissions or rate limits are restrictive. Refresh older saved activity with `logit sync --source github,gitlab --full -d 30` after upgrading, selecting only configured providers.

## Verify the combined report

```sh
uv run logit standup -d 10
```

Compare the report with a known meeting or ticket transition. Use the individual source commands above to isolate missing results. For one-off API access, `LOGIT_GOOGLE_TOKEN` and `LOGIT_OUTLOOK_TOKEN` override saved OAuth credentials. An Outlook ICS feed takes precedence over Graph.

## Development

Run `uv run pytest -q`. The suite uses temporary Git repositories and simulated API responses. See the [contributing guide](CONTRIBUTING.md).

### Code layout

- `domain/` defines `ActivityType`, `Activity`, `WorkItem`, `DateRange`, `HealthStatus` and `SyncResult`.
- `providers/base.py` defines the async `ActivityProvider` contract. Each integration owns its `providers/<name>/provider.py` class. Register it in `providers/registry.py`. Existing blocking clients run off the event loop. The cursor argument is reserved for providers supporting incremental reads. Current providers fetch complete requested windows.
- `services/` coordinates bounded parallel reads, correlation, daily reports and counts.
- `cli/`, `config/`, `auth/` and `renderers/` handle commands, preferences, credentials and output separately.
- `storage/` contains the SQLite repository and versioned migrations for user-entered data and daily source snapshots.

## License

[GPL-3.0](LICENSE)
