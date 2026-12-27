# Connect accounts

[Back to Logit](../README.md) · [Reports and settings](usage.md)

Connect only the services you use. Run `logit setup` to add accounts interactively or follow the steps below. Use `logit config open` to edit the active profile's settings. Keep tokens, calendar links and credential files private.

## Jira Cloud

1. Open [Atlassian API tokens](https://id.atlassian.com/manage-profile/security/api-tokens). Choose **Create API token with scopes**, name it Logit, choose an expiration date and select Jira.
2. Select `read:jira-user` and `read:jira-work` where classic scopes are available. Create the token and copy it. See [Atlassian's token guide](https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/).
3. Run `logit auth login jira`. Enter your site (for example, `team.atlassian.net`), email and project keys such as `PAY,OPS`.
4. Press Enter for a scoped token or enter `n` for a token created without scopes. Paste the token into the hidden prompt.

```sh
logit doctor --sources jira
logit last 10 --sources jira
```

Logit reports status transitions you made, including reopened tickets. It excludes other people's changes, automation and edits that leave the status unchanged. A commit mentioning `PAY-142` can appear alongside transitions for that ticket.

If you supply `LOGIT_JIRA_TOKEN` in the environment, add your account settings to the active config file. Set `scoped` to match your token.

```toml
[jira]
site = "team.atlassian.net"
email = "you@example.org"
projects = ["PAY", "OPS"]
scoped = true
```

## Google Calendar

1. Create or select a [Google Cloud project](https://console.cloud.google.com/) and [enable the Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com).
2. Under **Google Auth Platform → Branding**, enter an app name and contact details. For a personal account, choose **External**. If the app is in testing, add the calendar owner's email under **Audience → Test users**.
3. Go to [Clients](https://console.cloud.google.com/auth/clients) and create a **Desktop app** client. Download the JSON. Look for an `installed` section. Web clients use a different callback.
4. Save the file as `~/.config/logit/credentials/google.json` so login and refresh work from any directory. Create the directory if necessary. Alternatively, use `google-credentials.json` in the current directory or beside `pyproject.toml` for an editable checkout. The local file takes precedence.
5. Sign in with the account that owns the calendar and grant read-only access.

```sh
logit auth login google
logit last 10 --sources google
```

Keep the JSON for token refresh. To switch accounts, sign in again. You can also supply both `LOGIT_GOOGLE_CLIENT_ID` and `LOGIT_GOOGLE_CLIENT_SECRET` as environment variables.

## Outlook ICS

This option works without an Azure app registration. **Anyone with the published URL can read the details you share.**

1. In [Outlook Calendar](https://outlook.live.com/calendar/), open **Settings → Calendar → Shared calendars**.
2. Under **Publish a calendar**, choose a calendar and the least detail that includes meeting titles. Availability-only feeds show busy times.
3. Publish and copy the **ICS** link. The HTML link opens a web page.
4. Run `logit setup`, connect Outlook, choose **Calendar subscription (ICS)** and paste the link into the hidden prompt.

```sh
logit last 10 --sources outlook
```

You can also set `OUTLOOK_ICS_URL` in the environment or in [a local .env file](#outlook-settings). Skip OAuth login for ICS. Outlook can limit published history and omit RSVP information. To revoke a link, choose **Unpublish** in Outlook. Deleting it locally leaves the published link active.

## Microsoft Graph

Use Graph for account-specific RSVP filtering or multiple Outlook calendars.

1. In [Microsoft Entra](https://entra.microsoft.com/), open **App registrations → New registration**. Choose an audience that includes your calendar account.
2. Under **Authentication → Add a platform → Mobile and desktop applications**, register `http://localhost`.
3. Under **API permissions**, add the delegated [Calendars.ReadBasic](https://learn.microsoft.com/en-us/graph/api/calendar-list-calendarview?view=graph-rest-1.0) permission. Logit requests `offline_access` for refresh. No client secret is needed.
4. Set the values below in your environment or `.env`. Replace the client ID with the **Application (client) ID** from Overview.

```dotenv
OUTLOOK_ICS_URL=
LOGIT_OUTLOOK_CLIENT_ID=your-application-client-id
LOGIT_OUTLOOK_TENANT_ID=common
```

The tenant defaults to `common`. Use `consumers` for personal accounts, `organizations` for work accounts or a directory ID for a single organization.

```sh
logit auth login outlook
logit last 10 --sources outlook
```

### Outlook settings

See [.env.example](../.env.example). Installed tools read `.env` from the current directory. Editable installs use the checkout root. Named profiles and the `env` backend skip this file. Exported variables take precedence. For ICS, use a single line such as `OUTLOOK_ICS_URL=https://outlook.live.com/owa/calendar/EXAMPLE/calendar.ics`.

A configured ICS feed takes precedence over Graph. An explicitly empty `OUTLOOK_ICS_URL` disables a saved feed. Keep `.env` out of version control.

## Calendar privacy

Google and Graph use the primary calendar by default. Set `calendars` to a list of IDs to change that. ICS uses the calendar selected by the feed URL. To hide meeting titles, edit the relevant sections with `logit config open`.

```toml
[google]
calendars = ["primary"]
hide_titles = true

[outlook]
hide_titles = true
```

Logit labels hidden meetings **Busy**. It excludes all-day, cancelled and declined meetings when the source provides that information. Scheduled time includes overlaps and does not measure attendance.

## GitHub and GitLab

Run `logit setup` to choose repositories on first connection. To edit the list later, run `logit config open` and update the relevant section.

```toml
[github]
repositories = ["owner/repo"]

[gitlab]
repositories = ["group/project", "group/subgroup/project"]
```

Use a read-only token with access to the selected repositories. For GitHub.com, grant read access to pull requests and issues. For GitLab.com, use read API access. Run the matching commands and paste your token into the hidden prompt.

```sh
logit auth login github
logit doctor --sources github

logit auth login gitlab
logit doctor --sources gitlab
```

Both providers report requests you opened, merges of your requests, merges you performed when identified by the API, and issues you opened or closed. GitHub includes submitted reviews and inline comments. GitLab includes discussion and diff comments and recognizes some approval and change-request actions from system notes. Logit records the action and parent title without comment bodies.

For busy repositories, set `issues = false` under the relevant provider to skip issue history.

## Credential storage

The default `auto` backend uses the OS keyring for saved credentials. Change it in setup or with `logit config --auth-backend NAME`.

| Backend | Behavior |
| --- | --- |
| `auto` | Use environment overrides or the native keyring. Never fall back to plaintext automatically. |
| `keyring` | Explicitly use the system store for saved logins. |
| `file` | Store credentials **unencrypted** in the profile's `secrets.toml`. Keep the folder private. |
| `env` | Read tokens and feed URLs from the environment. Disable interactive login and saved refresh tokens. |

Override the backend for one process with `LOGIT_AUTH_BACKEND`. Supported variables include `LOGIT_JIRA_TOKEN`, `LOGIT_GITHUB_TOKEN`, `LOGIT_GITLAB_TOKEN`, `LOGIT_GOOGLE_TOKEN`, `LOGIT_OUTLOOK_TOKEN` and `OUTLOOK_ICS_URL`. Calendar token variables require access tokens you renew externally.

Use `logit auth status jira` to check a saved login or `logit auth logout jira` to remove it. Substitute the provider name as needed. Switching backends leaves old credentials in place. Log out before switching if you want them removed. Logout leaves environment variables and local files untouched. Revoke tokens at the provider separately.
