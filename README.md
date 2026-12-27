# Logit

Turn your Git history, tickets, meetings and notes into a standup you can edit and copy from the terminal. Logit runs locally. Git alone is enough to get started.

```text
$ logit standup
Previous workday · 2026-12-24
- PAY-142 — Fixed duplicate refunds

Today · 2026-12-25
- Reviewed the deployment plan

Plans
- 2026-12-25  PAY-142 · Verify retries in staging
```

## Setup

Choose one installation method.

### Install from GitHub with uv

Install [uv](https://docs.astral.sh/uv/) and Git 2.37 or newer, then install the latest code from `main`.

```sh
uv tool install git+https://github.com/bhattaraib58/logit.git
```

### Install a stable release with Homebrew

```sh
brew tap bhattaraib58/logit https://github.com/bhattaraib58/logit.git
brew install logit
```

### Your first report

```sh
logit setup
logit
```

Choose the folder that contains your repositories, your time zone and your working days. You can skip account setup. To try Logit without saving preferences, run `logit --sources git` inside a repository.

## Daily commands

| Command | What you get |
| --- | --- |
| `logit` | Today's activity |
| `logit yesterday` | Yesterday's activity |
| `logit standup` | Previous working day, today, open plans and blockers |
| `logit standup --edit --copy` | A Markdown draft to edit and copy |
| `logit last 10` | The last ten calendar days, including today |
| `logit "last friday"` | The most recent Friday before today |
| `logit week` / `logit month` | A summary of the current week or month |
| `logit work PAY-142` | Activity linked to one ticket |
| `logit ui` | A searchable timeline |

On Mondays, the default standup covers Friday and Monday. Use `logit standup -d 10` for a daily timeline or add `--summary` for a brief. Logit never posts your report.

## Track work outside Git

```sh
logit add "Reviewed the deployment plan"
logit plan "Verify retries in staging" --ticket PAY-142
logit block "Waiting for staging credentials"
logit notes
```

Plans and blockers carry forward until you close them. Run `logit done` or `logit unblock` to pick an entry. Use `logit edit` or `logit remove` to manage notes.

## Connect your tools

Logit automatically includes connected accounts. Use `--sources git,jira` to narrow a report or `logit doctor` to check your connections.

| Integration | Activity |
| --- | --- |
| [Jira Cloud](docs/integrations.md#jira-cloud) | Ticket status changes you made |
| [Google Calendar](docs/integrations.md#google-calendar) | Scheduled meetings |
| [Outlook ICS](docs/integrations.md#outlook-ics) or [Microsoft Graph](docs/integrations.md#microsoft-graph) | Scheduled Outlook meetings |
| [GitHub and GitLab](docs/integrations.md#github-and-gitlab) | Pull and merge requests, reviews, comments and issues |

## More

- [Reports, exports and keyboard shortcuts](docs/usage.md) · [Profiles and offline history](docs/usage.md#profiles)
- [Credential storage and privacy](docs/integrations.md#credential-storage) · [Troubleshooting](docs/usage.md#troubleshooting)
- [Contributing and releases](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [GPL-3.0 license](LICENSE)

Run `logit --help` for shortcuts or `logit help all` for the full command list.
