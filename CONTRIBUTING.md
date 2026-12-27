# Contributing

### Table Of Contents

[What should I know before I get started?](#what-should-i-know-before-i-get-started)

- [Code of Conduct](#code-of-conduct)
- [Installation](#installation)

[How Can I Contribute?](#how-can-i-contribute)

- [Reporting Bugs](#reporting-bugs)
- [Feature Requests](#feature-requests)

[Style Guidelines](#style-guidelines)

- [Git Commit Messages](#git-commit-messages)
- [Code Format](#code-format)
- [Documentation](#documentation)

[Additional Stuff](#additional-stuff)

- [Tests](#tests)

## What should I know before I get started?

### Code of Conduct

This project adheres to the Contributor Covenant [code of conduct](CODE_OF_CONDUCT.md). By participating, you are expected to uphold this code.

Please report unacceptable behavior to [opensource@lftechnology.com](mailto:opensource@lftechnology.com).

### Installation

To setup logit on your machine go through the [installation guide](README.md#setup).

## How Can I Contribute?

### Reporting Bugs

Please make sure you go through the [issues](https://github.com/bhattaraib58/logit/issues) and [pull requests](https://github.com/bhattaraib58/logit/pulls) before reporting a bug. There could be a chance that someone might already have reported a bug. When you are creating a bug report, please include as many details as possible.

Explain the problem and include additional details to help maintainers reproduce the problem.

### Feature Requests

If you have any suggestions or new feature requests, create an [issue](https://github.com/bhattaraib58/logit/issues/new). Try to explain why the feature is important and how it helps.

## Style Guidelines

### Git Commit Messages

- Use the present tense ("Add feature" not "Added feature")
- Use the imperative mood ("Move file to..." not "Moves file to...")

### Imports and package layout

- Use absolute imports rooted at `logit` throughout the package and tests, including imports between modules in the same package. For example, use `from logit.domain import Activity`.
- Leave `__init__.py` empty or use it to re-export a small public API with `__all__`. Define functions, classes, registries and migration data in named modules.
- Implement each integration in `src/logit/providers/<name>/provider.py`. Keep provider-specific clients and authentication helpers alongside it. Register the class in `src/logit/providers/registry.py`.
- Run `uv run --locked pytest -q` from the repository root to check these conventions and the CLI.

### Developer commands

Run `make setup` once and `make check` before pushing. The latter runs lint, import and format checks, Pyright and pytest. Run `make typecheck`, `make test`, `make coverage` (including branches) or `make build` individually. CI runs these checks and tests installed packages. Dependency updates are grouped weekly.

For optional staged-file checks run `make hooks`. The local pre-commit hooks use uvx and leave staged files unchanged. Run `uvx pre-commit uninstall` to remove the hook. On Windows without Make, use the recipes in the Makefile with `.venv/Scripts/python.exe` as the Pyright interpreter.

### Code Format

Ruff handles Python linting, import sorting and formatting. The project uses four spaces, double quotes, LF endings and a 120-character line width. See `ruff.toml` for rules and exclusions. Ruff also respects `.gitignore`.

Run these commands from the repository root with uv installed. The Make targets and the direct commands are equivalent.

| Task | Make | Direct command |
| --- | --- | --- |
| Lint | `make lint` | `uvx ruff@0.12.11 check src tests scripts` |
| Sort imports and format | `make format` | `uvx ruff@0.12.11 check --select I --fix src tests scripts` then `uvx ruff@0.12.11 format src tests scripts` |
| Check without writing | `make format-check` | `uvx ruff@0.12.11 check --select I src tests scripts` then `uvx ruff@0.12.11 format --check src tests scripts` |

In VS Code, install the recommended extensions for formatting on save. Explicit saves also apply safe fixes and organize imports. Other editors can use `.editorconfig` for indentation and whitespace.

### Documentation

Make sure you properly document the code you've written. For more information on how to properly document your code click [here](https://docs.python-guide.org/writing/documentation/).

Example:

```python
def some_function(argument1):
    """Summary or Description of the Function

    Parameters:
    argument1 (int): Description of arg1

    Returns:
    int:Returning value

   """

    return argument1
```

## Additional Stuff

### Tests

We recommend you to write tests for any changes you've made. If you are not good at writing tests feel free to start a discussion. We will be happy to help.

## License

Licensed under [The License](LICENSE).

### GitHub and Homebrew releases

1. In a pull request, run `uv version X.Y.Z` with a higher stable version, update the changelog and commit `pyproject.toml`, `uv.lock` and `CHANGELOG.md`. Run `make check`.
2. Merge the PR. Every push to `main` compares the project version before and after the entire push. Unchanged versions only run CI. A downgrade or invalid release version fails the release check. Feature branches and pull requests cannot publish.
3. After tests, quality checks and the Git installation smoke test pass, Actions creates an annotated `vX.Y.Z` tag at the tested commit and publishes a GitHub release with the source archive and SHA-256 checksum. The workflow publishes directly, without depending on a second workflow run for the generated tag.
4. The workflow prepares `Formula/logit.rb` and tests the candidate on macOS and Linux. After both pass, it commits the tested formula to `main` using the built-in GitHub token. Allow Actions to create tags and releases and write to `main`. If branch rules block the formula push, apply the workflow's `logit-formula` artifact through a pull request.
5. Pull the formula commit with `git pull --ff-only`. Verify with `brew update`, `brew install bhattaraib58/logit/logit` and `brew test bhattaraib58/logit/logit` after following the [tap setup](README.md#install-a-stable-release-with-homebrew).

Retry failed jobs from the original Actions run. Repeated runs reuse the published archive and skip an identical formula. An existing tag pointing at another commit stops publication. The optional `make release VERSION=X.Y.Z` remains available for explicit releases from a clean `main` checkout at the matching project version. A normal version-bump PR needs no manual tag or release command.

The application and tap share this repository. The formula update follows the tag so the release archive never needs to contain its own checksum. The initial formula pins a known application commit until the first successful release.

### Code quality

Run these checks from the repository root. The lint and type-check tools use isolated uv environments so they do not ship with Logit.

```sh
uv sync --locked --python 3.13
uvx ruff@0.12.11 check src tests scripts
uvx pyright@1.1.405 --pythonpath .venv/bin/python
uv run --locked pytest -q
```

Ruff checks source and tests, including public API docstrings in application code. Pyright initially covers the domain, services and provider protocol. On Windows, use `.venv/Scripts/python.exe` for the interpreter path.

Declare Typer options beside their command handlers. Keep shared annotations in `cli/arguments.py` and register commands in `cli/app.py`. Report commands use typed dataclass constructors so the same collection pipeline can serve multiple shortcuts. Providers translate external data into activities. Services handle correlations, sync policy and report construction. Renderers format the resulting rows. Document assumptions near the code that relies on them, especially for calendar boundaries, privacy and partial failures.
