# Contributing to Logit

## Run Logit locally

From a checkout of the repository, use Git 2.37 or newer and [uv](https://docs.astral.sh/uv/). The project targets Python 3.13 and newer.

```sh
uv sync --locked
uv run logit --help
uv run logit last 10 --sources git
```

The last command reads local Git history. You can develop and test Logit without connecting any accounts.

## Report a bug or suggest a feature

Search [existing issues](https://github.com/bhattaraib58/logit/issues) first. For a bug, include the command, expected result, actual result, operating system and output of `logit --version`. For date or calendar issues, include the date range and time zone.

Use fictional ticket names and meeting titles. Remove API tokens, OAuth credentials, private calendar URLs and personal data from logs and screenshots.

For a feature request, describe the task you want to accomplish and give an example of the command and output you would find useful.

## Make a change

Start a branch from `main`. Most changes belong in one of these areas under [src/logit](src/logit).

| Area | Responsibility |
| --- | --- |
| `cli/` | Typer commands, options and interactive controls |
| `providers/` | Collect activity from Git, connected services and local entries |
| `domain/` and `services/` | Model activity, correlate work, sync history and build reports |
| `renderers/` | Format reports for the terminal, Markdown, Slack and JSON |
| `auth/`, `config/` and `storage/` | Manage credentials, preferences and SQLite data |

Use absolute imports rooted at `logit`. Keep `__init__.py` empty or use it for public exports. Give public functions and classes short docstrings. Explain non-obvious decisions near the code, especially around time zones, privacy and partial results.

For a new integration, implement [ActivityProvider](src/logit/providers/base.py) in `providers/<name>/provider.py` and register it in [registry.py](src/logit/providers/registry.py). Use simulated responses to test successful collection and failures. Check that a failed source leaves activity from other sources available.

## Test your change

Run a focused test while developing, then run the full checks before opening a pull request.

```sh
uv run --locked pytest -q tests/test_history.py
make format
make check
```

`make format` sorts imports and formats Python files. `make check` runs Ruff, import and formatting checks, Pyright and pytest. Use `make coverage` for branch coverage or `make hooks` to install optional pre-commit checks.

Without Make, use the commands in the [Makefile](Makefile). On Windows, pass `.venv/Scripts/python.exe` to Pyright. For changes to the optional Textual dashboard, also run `uv run --locked --with "textual>=1" pytest -q tests/test_timeline.py`.

## Open a pull request

- Explain what changed, why it matters and how you tested it. Include before-and-after output for CLI changes.
- Add a regression test for a bug fix. Keep tests independent of live accounts and personal settings.
- Update the [README](README.md), [usage guide](docs/usage.md) or [integration guide](docs/integrations.md) when behavior changes.
- Use short, imperative commit subjects such as `Keep local notes when Git is unavailable`. Leave the project version unchanged for ordinary contributions.

## GitHub and Homebrew releases

Maintainers publish a release by merging a version bump into `main`.

1. Run `uv version X.Y.Z` with a higher stable version. Update the [changelog](CHANGELOG.md) and commit it with `pyproject.toml` and `uv.lock`.
2. Merge the pull request. The [release workflow](.github/workflows/release.yml) compares versions across the push. An unchanged version runs CI only.
3. After checks pass, Actions tags the tested commit, publishes the GitHub release with a source archive and SHA-256 checksum, and tests the [Homebrew formula](Formula/logit.rb) on macOS and Linux.
4. Actions commits the tested formula to `main`. Pull that commit with `git pull --ff-only`. After [adding the tap](README.md#install-a-stable-release-with-homebrew), verify the installation with `brew test bhattaraib58/logit/logit`.

The workflow needs permission to create tags, publish releases and update `main`. If branch rules block the formula commit, use the `logit-formula` artifact to open a pull request. Retry failed jobs from the original run. An existing tag that points to another commit stops publication.
