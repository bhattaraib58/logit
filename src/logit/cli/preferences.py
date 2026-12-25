"""Manage the selected configuration even if the TOML needs repair."""
import argparse
import os
import shlex
import subprocess
from dataclasses import replace
from uuid import uuid4

from rich.prompt import Confirm

from logit import config, paths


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


def validate(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Reject conflicting configuration actions before making any changes."""
    updates = args.email or args.persistence is not None or args.retention_days is not None
    if args.action and (args.auth_backend or args.edit or updates):
        parser.error("Run config actions separately from preference changes")
    if args.auth_backend and (args.edit or updates):
        parser.error("Change --auth-backend separately from other preferences")
    if args.edit and updates:
        parser.error("Run config --edit separately from storage changes")


def update(parser: argparse.ArgumentParser, args: argparse.Namespace, settings: config.Settings) -> config.Settings:
    """Validate author and storage preferences before saving the new configuration."""
    if not args.email and args.persistence is None and args.retention_days is None:
        return settings
    if args.email:
        emails = tuple(dict.fromkeys(e.strip().casefold() for e in args.email if e.strip()))
        if any("@" not in email for email in emails):
            parser.error("Use exact Git author email addresses")
        settings = replace(settings, emails=emails)
    if args.retention_days is not None:
        if not 0 <= args.retention_days <= 36500:
            parser.error("Retention must be 0–36500 days")
        settings = replace(settings, retention_days=args.retention_days)
    if args.persistence is not None:
        settings = replace(settings, persistence=args.persistence)
    config.save(settings)
    return settings
