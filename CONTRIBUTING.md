# Contributing to Logit

Create a branch from `main`. Install [uv](https://docs.astral.sh/uv/) and run `uv sync --locked` from the repository root. Logit requires Python 3.13 or newer.

## Code and tests

- Use absolute imports rooted at `logit`. Keep `__init__.py` empty or limited to public exports.
- Write short docstrings for public functions and classes.
- Test changed behavior. For bug fixes, add a regression test. Mock external services so tests run without credentials.

## Before opening a pull request

```sh
make format
make check
```

Describe the change, why it matters and how you tested it. Update the relevant docs if behavior changed.
