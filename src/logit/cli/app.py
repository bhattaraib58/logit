"""Route one CLI invocation and restore profile state before returning."""

import re
import sqlite3
import sys
from collections.abc import Sequence
from importlib.metadata import version
from typing import Annotated
from zoneinfo import ZoneInfoNotFoundError

import click
import typer
from typer.main import get_command

from logit import profiles
from logit.auth import credentials
from logit.cli import auth, doctor, local, preferences, setup, standup, sync
from logit.cli import help as cli_help
from logit.domain import dates
from logit.network import SourceError


def make_parser() -> cli_help.Group:
    """Register handlers and attach the profile selector shared by every command."""
    app = typer.Typer(cls=cli_help.Group, add_completion=False, rich_markup_mode=None)
    app.callback()(_profile_option)
    local.register(app)
    standup.register(app)
    app.command("auth")(auth.auth)
    app.command("setup")(setup.setup)
    app.command("doctor")(doctor.check)
    app.command("config")(preferences.preferences)
    app.command("cache")(sync.cache)
    app.command("sync")(sync.Sync)
    group = get_command(app)
    assert isinstance(group, cli_help.Group)
    # Routing puts --profile after the command. Move its declaration there too.
    profile_option = group.params.pop()
    for command in group.commands.values():
        command.params.append(profile_option)
    return group


def _select_profile(value: str | None) -> None:
    """Bind the selected profile before the handler reads settings or credentials."""
    profile = profiles.default() if value is None else value
    if (profile or value is not None) and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile):
        raise click.BadParameter("Use lowercase letters, digits, underscores or hyphens", param_hint="--profile")
    profiles.current.set(profile)


def _profile_option(
    profile: Annotated[
        str | None,
        typer.Option(
            "--profile", metavar="NAME", help="Use a named profile", expose_value=False, callback=_select_profile
        ),
    ] = None,
) -> None:
    """Declare the profile option once for all registered commands."""


def _invoke(raw: list[str]) -> int:
    """Move a leading profile past the shortcut so Typer parses both spellings alike."""
    if raw == ["--version"]:
        print("logit " + version("logit"))
        return 0
    prefix = 0
    if raw[:1] == ["--profile"]:
        if len(raw) == 1 or raw[1].startswith("-"):
            raise click.UsageError("--profile requires a name")
        prefix = 2
    elif raw and raw[0].startswith("--profile="):
        prefix = 1
    if raw[prefix : prefix + 1] in (["--verbose"], ["-v"]):
        prefix += 1
    group = make_parser()
    name, *args = cli_help.route(dates.normalize(raw[prefix:]), group)
    result = group.main(args=[name, *raw[:prefix], *args], prog_name="logit", standalone_mode=False)
    if isinstance(result, (standup.Report, sync.Sync)):
        return standup.run_report(result)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Translate expected failures to shell exit codes and restore invocation state."""
    token = profiles.current.set("")
    auth_token = credentials.selected.set("auto")
    try:
        return _invoke(list(sys.argv[1:] if argv is None else argv))
    except (click.ClickException, typer.TyperException) as exc:
        print(f"logit: {exc.format_message()}\nTry 'logit --help'.", file=sys.stderr)
        raise SystemExit(exc.exit_code) from None
    except sqlite3.Error as exc:
        print(f"Local storage: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt, click.Abort, typer.Abort):
        print("Interrupted.", file=sys.stderr)
        return 1
    except (SourceError, OSError, ValueError, ZoneInfoNotFoundError) as exc:
        print(f"Logit configuration: {exc}", file=sys.stderr)
        return 1
    finally:
        credentials.selected.reset(auth_token)
        profiles.current.reset(token)
