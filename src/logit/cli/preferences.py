"""Manage the selected configuration even if the TOML needs repair."""

import os
import shlex
import subprocess
from dataclasses import replace
from typing import Annotated
from uuid import uuid4

import click
import typer
from rich.prompt import Confirm

from logit import config, paths
from logit.auth import credentials
from logit.cli import runtime, setup
from logit.cli.arguments import Emails


def manage(action):
    """Print, open or back up the selected file even if it contains invalid TOML."""
    path = paths.config()
    if action == "path":
        print(path)
        return 0
    if action == "open":
        editor = os.getenv("VISUAL") or os.getenv("EDITOR")
        command = shlex.split(editor) if editor else ["notepad" if os.name == "nt" else "vi"]
        if not command:
            raise ValueError("Set EDITOR to an editor command")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            path.touch(mode=0o600, exist_ok=False)
        return subprocess.run([*command, str(path)]).returncode
    if not path.exists():
        print("No settings to reset.")
        return 0
    print(f"Reset {path} including provider settings and the credential backend choice?")
    if Confirm.ask("Keep a backup and restore defaults?", default=False):
        backup = path.with_name(f"{path.name}.{uuid4().hex[:10]}.bak")
        path.rename(backup)
        print(f"Settings backed up to {backup}. Credentials and history are unchanged.")
    else:
        print("No changes saved.")
    return 0


def preferences(
    action: Annotated[str | None, typer.Argument(click_type=click.Choice(["path", "list", "open", "reset"]))] = None,
    auth_backend: Annotated[
        str | None, typer.Option(help="file opts into plaintext storage", click_type=click.Choice(credentials.BACKENDS))
    ] = None,
    email: Emails = None,
    edit: Annotated[bool, typer.Option("--edit", help="Run the settings wizard")] = False,
    persistence: Annotated[
        bool | None, typer.Option("--persistence/--no-persistence", help="Allow syncing fetched activity")
    ] = None,
    retention_days: Annotated[int | None, typer.Option(min=0, max=36500, help="0 keeps all dates")] = None,
) -> int:
    """Inspect, repair or update preferences for the active profile."""
    updates = bool(email) or persistence is not None or retention_days is not None
    if sum(map(bool, (action, auth_backend, edit, updates))) > 1:
        raise click.UsageError("Run configuration actions separately from preference changes")
    # Repair commands must work even if the existing file cannot be parsed.
    if action and action != "list":
        return manage(action)
    settings = runtime.load(backend=auth_backend)
    if email:
        emails = tuple(dict.fromkeys(e.strip().casefold() for e in email if e.strip()))
        if any("@" not in address for address in emails):
            raise click.UsageError("Use exact Git author email addresses")
        settings = replace(settings, emails=emails)
    if retention_days is not None:
        settings = replace(settings, retention_days=retention_days)
    if persistence is not None:
        settings = replace(settings, persistence=persistence)
    if updates:
        config.save(settings)
    runtime.prune(settings)
    if edit:
        return setup.wizard(settings)
    setup.describe(settings)
    return 0
