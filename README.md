# Logit

Build a daily standup from local Git history with optional read-only Jira Cloud, Google Calendar and Outlook activity.

## Setup

Install Git (2.37 or newer) and [uv](https://docs.astral.sh/uv/). From the repository root run

```sh
uv sync --locked
uv run logit standup
uv run logit standup -p ~/projects -d 10
uv run logit standup --date 2026-12-23 --tz America/Los_Angeles --format markdown
uv run logit standup --format json
```

uv manages Python 3.13 and the project environment. To install the command outside this checkout, run `uv tool install .` and use `logit standup -p ~/projects`.

- **History** includes exactly N calendar dates ending today. The old CLI added today to N previous days. Both 0 and 1 now mean today. Use `--date YYYY-MM-DD` instead of `-d` for one historical day.
- **Git** uses the enclosing repository or scans non-hidden directories up to three levels down. It reads local refs, skips merges and uses committer timestamps with each repository's configured author name. Pass `--email work@example.org --email other@example.org` to select exact author emails instead.
- **Time** defaults to the system time zone on macOS and Linux. Pass an IANA name with `--tz` to override.
- **Output** supports text, Markdown and JSON. Exit codes are 0 for success, 1 for collection failure, 2 for invalid arguments and 3 for partial reports. Check stderr or JSON's complete map before sharing.

## Connected sources

By default, `uv run logit standup -d 10` includes Git, every account with a saved login or environment token, and Outlook when an ICS subscription is configured. Client registration files alone do not count as a login. Logit checks stored credentials locally and refreshes OAuth tokens during collection. Failed sources report errors alongside available results.

Pass `--sources git` for an offline report without credential checks, or `--sources git,google` to select only those sources. Logit includes [keyring](https://keyring.readthedocs.io/) for saved accounts. In a checkout, prefix the commands below with `uv run`.

Create `~/.config/logit/config.toml` with just the sections you use. Both calendars default to the primary calendar. Replace primary with a list of calendar IDs to select other calendars.

```toml
[google]
calendars = ["primary"]
hide_titles = false

[outlook]
calendars = ["primary"]
hide_titles = true
```

1. **Jira Cloud** uses [interactive setup](#jira-cloud) and requires no configuration file for new logins.
2. **Google** requires a [desktop OAuth client](https://developers.google.com/identity/protocols/oauth2/native-app) with Calendar API enabled. Save the downloaded Desktop app JSON (with an `installed` section) as `google-credentials.json` next to `pyproject.toml` in the Logit checkout. Git ignores this file. A standalone tool installation looks in the current working directory. Both use `~/.config/logit/google-credentials.json` as a fallback. Alternatively, set both LOGIT_GOOGLE_CLIENT_ID and LOGIT_GOOGLE_CLIENT_SECRET to override the file. Keep the same client for refresh. For an external app in testing, add the calendar account as a test user and select it at login. Grant calendar.events.readonly.
3. **Outlook** supports a [published ICS feed or Microsoft Graph](#outlook-setup).

```sh
logit auth login jira
logit auth login google
logit auth login outlook
logit auth status jira
logit standup --sources git,jira,google,outlook -d 10 --format markdown
logit auth logout jira
```

Status checks local storage only. Logout removes the saved credential locally. For one-off use without keyring, supply LOGIT_JIRA_TOKEN (API token), LOGIT_GOOGLE_TOKEN or LOGIT_OUTLOOK_TOKEN (short-lived access tokens) through your environment. These override stored credentials. Keep secrets out of project files.

Meetings show scheduled time only. Declined, cancelled and all-day events are skipped. Private events display as Busy. Review output before sharing, particularly JSON which includes identifiers.

## Jira Cloud

Create a [personal API token](https://id.atlassian.com/manage-profile/security/api-tokens) with Jira read access. For scoped tokens choose Jira and grant `read:jira-user` and `read:jira-work` where classic scopes are available. See [Atlassian’s token guide](https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/).

```sh
uv run logit auth login jira
uv run logit standup --sources jira -d 10
uv run logit standup -d 10
```

Enter your site (e.g. `team.atlassian.net`), email, project keys separated by commas, token type and token at the hidden prompt. For issue PAY-42 the project key is PAY. Logit verifies your account and tests issue search before saving your settings and token together in the OS keyring. Run login again to change projects. Logout removes the local record. Revoke tokens separately in Atlassian.

Logit includes status transitions you made, including reopened issues, even without a matching commit. It checks authors and timestamps in issue history. Commits mentioning matching issue keys appear under the same ticket. The report excludes edits without a status change and moves by other users or automation.

Older token-only logins and `LOGIT_JIRA_TOKEN` use the following section in `~/.config/logit/config.toml`. Set scoped to true for a scoped API token.

```toml
[jira]
site = "example.atlassian.net"
email = "you@example.org"
projects = ["PAY", "OPS"]
scoped = false
```

## Outlook setup

### Published ICS feed

Add `OUTLOOK_ICS_URL=https://outlook.live.com/.../calendar.ics` to a local `.env` beside pyproject.toml, replacing the example with the published ICS link. For a standalone installation use the current directory. The environment variable overrides the file. Set it to an empty string to switch back to Graph.

Run `uv run logit standup --sources git,outlook -d 10`. A configured feed takes precedence over Graph and needs no Microsoft login or keyring. Logit fetches the feed on each run. It only sees dates and titles Outlook publishes. A missing meeting can mean the published history is limited. Only publish details you are comfortable exposing to anyone with the link. Keep the URL out of messages and version control. Unpublish the calendar to revoke access.

The reader handles timed meetings, daily through yearly recurrence rules, exclusions and rescheduled instances. It skips cancelled and all-day events. A feed may omit your RSVP status. Use Graph for account-specific RSVP filtering and multiple calendars.

### Microsoft Graph

1. In [Microsoft Entra](https://entra.microsoft.com/), open App registrations → New registration. Name the app Logit and select the audience for the account that owns your calendar.
2. Under Authentication → Add a platform → Mobile and desktop applications, register `http://localhost` for the system browser. See [Microsoft's desktop registration guide](https://learn.microsoft.com/en-us/entra/identity-platform/scenario-desktop-app-registration).
3. Under API permissions, add Microsoft Graph delegated [Calendars.ReadBasic](https://learn.microsoft.com/en-us/graph/api/calendar-list-calendarview?view=graph-rest-1.0). Logit requests offline_access at sign-in for token refresh. No client secret is needed.
4. Copy `outlook-credentials.example.json` to `outlook-credentials.json` beside pyproject.toml. Set client_id to the Application (client) ID from Overview. For tenant_id use the Directory (tenant) ID for a single organization, `consumers` for personal accounts, `organizations` for multiple organizations or `common` for both work and personal accounts. The environment alternative is LOGIT_OUTLOOK_CLIENT_ID plus optional LOGIT_OUTLOOK_TENANT_ID.

```sh
uv run logit auth login outlook
uv run logit standup --sources outlook -d 10
uv run logit standup --sources git,google,outlook -d 10
```

## Development

Run `uv run python -m unittest discover -s tests -v`. The suite uses temporary Git repositories and simulated API responses. See [the roadmap](plan.md) and [contributing guide](CONTRIBUTING.md).

## Legacy WFH commands

The existing Vyaguta scripts and requirements.txt remain separate from the new standup package. Their APIs are pending updates. The following is historical usage for the legacy installation only.

**3. Set Config**

Set your Vyaguta refresh token. _Only for Leapfrog Users_, the config token will be used to Request/Report/Response your Work From Home (WFH) Requests.

```bash
logit set-config
```

**4. WFH Request**

Send your WFH request for the particular day. The WFH Request is sent based on the project work done for day on git repo (i.e: standup).

```bash
logit wfh-request [-p/--path <Path to your Project Folder> Optional, by default current directory path is used ]
                  [-d/--days <Apply Since Days Ago> Optional, by default only current day ]
```

**5. WFH Report**

Send your WFH Report for the particular day. This only works if the WFH Request has been accepted by Supervisor.

```bash
logit wfh-report
```

**6. WFH Response**

Are your overwhelmed by the number of Request/Report from Team Member. This command will help you increase your response time.

Send your WFH Response to your Team's WFH Request/Report from command line. No Need to jump between Browser tabs.

```bash
logit wfh-response  [-a/--all <Accept All Request/Response> Optional, Trust to your team member/s (as you should have), save a lot of time++ ]
```

## License

[GPL-3.0](LICENSE)
