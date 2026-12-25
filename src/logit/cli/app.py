"""Route one CLI invocation and restore profile state before returning."""
import argparse
import re
import sqlite3
import sys
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfoNotFoundError

from logit import config, paths, profiles
from logit.auth import credentials
from logit.cli import doctor, local, preferences, setup
from logit.cli.arguments import make_parser, parse
from logit.cli.standup import run_report
from logit.cli.sync import cache
from logit.config.settings import save_backend
from logit.network import SourceError
from logit.storage import snapshots


def main(argv: Sequence[str] | None = None) -> int:
    """Parse commands before touching disk, then isolate the active profile and backend."""
    parser = make_parser()
    args = parse(parser, list(sys.argv[1:] if argv is None else argv))
    profile = args.profile if args.profile is not None else profiles.default()
    if (profile or args.profile is not None) and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile):
        parser.error("Use lowercase letters, digits, underscores or hyphens for the profile")
    token = profiles.current.set(profile)
    auth_token = credentials.selected.set("auto")
    try:
        return dispatch(parser, args)
    finally:
        credentials.selected.reset(auth_token)
        profiles.current.reset(token)


def _prune(settings: config.Settings) -> date | None:
    """Expire synced activity and return the oldest date a refresh may persist."""
    if not settings.retention_days:
        return None
    today = datetime.now(config.timezone(settings.zone)).date()
    cutoff = today - timedelta(days=settings.retention_days - 1)
    snapshots.prune(cutoff)
    return cutoff


def _execute(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """Load the selected settings and run the matching command handler."""
    if args.command == "config":
        preferences.validate(parser, args)
        # Opening and resetting must work even when the TOML cannot be parsed.
        if args.action and args.action != "list":
            return preferences.manage(args.action)

    paths.migrate()
    if args.command == "config" and args.auth_backend:
        save_backend(args.auth_backend)
    settings = config.load()
    credentials.configure(settings.providers.get("auth", {}))
    if args.command == "auth":
        credentials.manage(args.action, args.source)
        return 0
    if args.command == "doctor":
        return doctor.check(settings, args)
    if args.command == "config":
        settings = preferences.update(parser, args, settings)

    cutoff = _prune(settings)
    if args.command == "cache":
        return cache(args)
    if args.command in local.COMMANDS:
        return local.handle(args, settings)
    if args.command == "setup" or (args.command == "config" and args.edit):
        return setup.wizard(settings)
    if args.command == "config":
        setup.describe(settings)
        return 0
    return run_report(parser, args, settings, cutoff)


def dispatch(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """Translate expected storage, configuration and input errors to a shell exit code."""
    try:
        return _execute(parser, args)
    except sqlite3.Error as exc:
        print(f"Local storage: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("Interrupted.", file=sys.stderr)
        return 1
    except (SourceError, OSError, ValueError, ZoneInfoNotFoundError) as exc:
        print(f"Logit configuration: {exc}", file=sys.stderr)
        return 1
