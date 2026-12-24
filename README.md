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

Pass `--sources git` for an offline report without credential checks, or `--sources git,google` to select only those sources. Logit includes [keyring](https://keyring.readthedocs.io/) for saved accounts.

| Source | What to create | Where to save it |
| --- | --- | --- |
| [Jira Cloud](#jira-cloud) | Atlassian API token | Paste it into the hidden login prompt |
| [Google Calendar](#google-calendar) | Desktop OAuth client | `google-credentials.json` beside `pyproject.toml` |
| [Outlook ICS](#published-ics-feed) | Published calendar link | `OUTLOOK_ICS_URL` in `.env` beside `pyproject.toml` |
| [Outlook via Microsoft Graph](#microsoft-graph) | Microsoft desktop app registration | `outlook-credentials.json` beside `pyproject.toml` |

Run the commands below from the Logit checkout. Set up only the sources you use. Git ignores the local credential files and `.env`. Keep their contents out of chat, screenshots and commits.

### Optional calendar settings

To change calendar selection or hide titles, create `~/.config/logit/config.toml` with just the sections you use. Google and Microsoft Graph default to the primary calendar. Replace primary with a list of calendar IDs to select other calendars.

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

Logit verifies your account and tests issue search before saving the settings and token in the OS keyring. No local token file is needed. Test a range in which you moved a ticket.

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

Keep the JSON file for token refresh. Logit stores the refresh token in the OS keyring. To switch accounts, run login again. A standalone installation looks for the JSON in the current directory. Both installations fall back to `~/.config/logit/google-credentials.json`. Setting both `LOGIT_GOOGLE_CLIENT_ID` and `LOGIT_GOOGLE_CLIENT_SECRET` overrides the file.

## Outlook setup

### Published ICS feed

This option needs no Azure registration or Microsoft login in Logit. **Anyone with the link can read the published details.** If you cannot share those details, use [Microsoft Graph](#microsoft-graph) instead.

1. Open [Outlook Calendar](https://outlook.live.com/calendar/) in a browser. Go to **Settings → Calendar → Shared calendars**.
2. Under **Publish a calendar**, select your calendar. Choose the least detail that includes the meeting titles you need. Availability-only feeds cannot show titles.
3. Select **Publish** and copy the **ICS** link. The HTML link opens a web page that Logit cannot parse. See [Microsoft’s publishing instructions](https://support.microsoft.com/en-us/outlook/share-your-calendar-in-outlook-com).
4. Open or create `.env` beside `pyproject.toml`. Add the following line, replacing the entire example URL with your link. Preserve any other entries.

```dotenv
OUTLOOK_ICS_URL=https://outlook.live.com/owa/calendar/EXAMPLE/calendar.ics
```

Save the file and test the feed. Skip `auth login outlook` for ICS.

```sh
uv run logit standup --sources outlook -d 10
```

Logit fetches the feed on each run. Published history may be limited. A standalone installation reads `.env` from the current directory. The environment variable overrides the file. To switch to Graph, remove the setting from both locations or set it to an empty string. To revoke the link, select **Unpublish** in Outlook. Removing it locally does not revoke it.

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

## Verify the combined report

```sh
uv run logit standup -d 10
```

Compare the report with a known meeting or ticket transition. Use the individual source commands above to isolate missing results. For one-off API access, `LOGIT_GOOGLE_TOKEN` and `LOGIT_OUTLOOK_TOKEN` override saved OAuth credentials. An Outlook ICS feed takes precedence over Graph.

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
