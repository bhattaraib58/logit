# Using Logit

[Back to Logit](../README.md) · [Connect accounts](integrations.md)

## Reports

```sh
logit 2026-12-23
logit last 10 --show-empty
logit week --details
logit report --from 2026-12-01 --to 2026-12-25
logit standup -d 10 --summary
logit standup --date 2026-12-23 --tz America/Los_Angeles --format json
```

Date ranges include both endpoints in the report time zone. Weeks start on Monday. The default standup shows the previous working day and today. Explicit dates override that selection. Use `--details` for a timeline, `--compact` for less spacing or `--show-empty` to include inactive dates. JSON retains every requested date.

Git reads the enclosing repository or scans visible directories up to three levels down. It uses local refs and committer timestamps, skips merges and matches the configured author name in each repository. To select exact author emails, repeat `--email`.

```sh
logit last 10 --path ~/projects --email me@example.org --email alias@example.org
logit week --format markdown > weekly.md
logit standup --format slack
logit standup --edit --copy
```

Reports use Rich in terminals and plain text in pipes. Choose `rich`, `text`, `markdown`, `slack` or `json` with `-f`. In the interactive standup, press **c** to copy, **e** to edit, **d** for details or **q** to quit. Use `--no-input` to skip the controls. Editing opens a temporary draft in `VISUAL`, `EDITOR` or vi. Copy defaults to Markdown. Neither action changes stored activity.

## Interactive timeline

`logit ui -d 30` loads 30 days once. Use `--offline` for saved history or `--sources git,jira` to limit collection.

| Keys | Action |
| --- | --- |
| ← / → | Change dates |
| ↑ / ↓ | Move the selection |
| Enter / **a** | Toggle one group or all groups |
| **s** | Cycle sources |
| **/** then Enter | Find a title, project, ticket or source |
| **p** / **n** | Previous or next nonempty date matching the filters |
| **g** / **t** | First or latest date |
| Esc | Cancel or clear a search |
| **?** / **q** | Help or quit |

The viewer uses Textual when installed. Force the built-in Rich viewer with `logit ui --rich`. Try Textual from a checkout with `uv run --with "textual>=1" logit ui`.

## Plans, blockers and links

```sh
logit add "Reviewed deployment plan" --date 2026-12-24
logit plan "Verify retries" --ticket PAY-142
logit block "Waiting for access" --ticket PAY-142
logit notes
```

Open plans and blockers appear in the default standup with their original dates. Closing one records an outcome on the day you close it. Explicit date reports show events in that period. The default standup JSON also includes an `open` list. Suggestions based on Jira transitions appear separately from recorded plans.

Use the arrows and Enter to select an entry with `logit edit`, `logit remove`, `logit done` or `logit unblock`. Press **q** to cancel. Scripts can pass a full local ID or a unique prefix of at least four hexadecimal characters. **Removing by explicit ID skips confirmation.**

```sh
logit edit a31f "Revised deployment plan"
logit done b27d
logit unblock c82a
```

Logit groups related activity by ticket keys, issue references and branch names. Inspect a ticket with `logit work PAY-142 -d 14`. To correct a match, find the row's `identity` in JSON and use it in place of `git:FULL_COMMIT_SHA` below.

```sh
logit last 10 --format json
logit link git:FULL_COMMIT_SHA PAY-142
logit unlink git:FULL_COMMIT_SHA
```

Manual links override inferred matches. Jira transitions stay with their original ticket. A work query filters by the primary `work_item`. Secondary references appear in `related`.

## Profiles

```sh
logit --profile work setup
logit --profile work config --email me@company.example
logit --profile work standup
logit --profile personal setup
```

Each profile has its own settings, saved accounts and database. Set `LOGIT_PROFILE` to choose a default. Environment credentials can apply across profiles. Clear them before switching accounts. Named profiles skip the project Outlook `.env` file.

Use `logit config path` to find the active TOML file, `logit config open` to edit it and `logit config list` to inspect settings. `logit config reset` asks before backing up preferences. It leaves credentials and history in place. Use `logit config --email ""` to restore repository author matching.

The default home is `~/.config/logit/`. The main settings file is `config.toml`, named profiles use `profiles/NAME.toml` and databases live under `data/`. Override paths with `LOGIT_HOME`, `LOGIT_CONFIG` or `LOGIT_DATABASE`. A project-specific settings file alone does not isolate credentials or history.

## Offline history

Run `sync` once to start saving activity for the chosen sources and settings. Until then reports fetch live data. Use the same profile, project path, time zone and source settings when reading saved history.

```sh
logit sync -d 10
logit last 10 --offline
logit cache status
logit sync --source jira -d 30 --full
```

Reports reuse synced data for five minutes for today and yesterday, and 24 hours for older days. Online reports refresh today's Git history each time. Use `--refresh` to bypass these timers. A failed refresh keeps the previous snapshot and displays a warning.

**SQLite stores activity in plain text.** Keep the data directory private. Retention is unlimited by default. Setting `logit config --retention-days 30` immediately deletes older synced dates across the active database. Set it to `0` to remove the limit.

`logit config --no-persistence` stops new syncs. Existing snapshots remain available offline. `logit cache clear` deletes snapshots and preserves manual entries and links. Re-enable syncing with `logit config --persistence`.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Missing commits | Run `logit doctor --offline`, check the projects directory and try `--email`. |
| Missing meetings | Run `logit yesterday --sources google,outlook --refresh` with your connected calendars. A green check can mean zero timed events. |
| Missing notes | Include `local` if you configured a fixed source list. |
| A connection fails | Run `logit doctor --sources jira`, replacing `jira` with the affected source. |
| Unexpected cached activity | Add `--verbose` for source timings, counts and sync dates on stderr. |

Reports keep successful results when a source fails. Check the warning or the JSON `complete` map before sharing. Exit codes are `0` for success, `1` for failure, `2` for invalid arguments and `3` for a partial report.
