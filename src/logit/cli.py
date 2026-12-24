import argparse
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import accounts
from .credentials import manage
from .network import SourceError
from .domain import Window
from .report import build, render
from .sources import git


def timezone(name):
    if name:
        return ZoneInfo(name)
    with open("/etc/localtime", "rb") as local:
        return ZoneInfo.from_file(local)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="logit")
    commands = parser.add_subparsers(required=True, dest="command")
    auth = commands.add_parser("auth", help="Manage saved credentials")
    auth.add_argument("action", choices=["login", "logout", "status"])
    auth.add_argument("source", choices=accounts.CONNECTED)
    standup = commands.add_parser("standup", help="Show daily work activity")
    standup.add_argument("-p", "--path", type=Path, default=Path.cwd())
    dates = standup.add_mutually_exclusive_group()
    dates.add_argument("-d", "--days", type=int, default=0, help="Last N dates including today (0 means today)")
    dates.add_argument("--date", type=date.fromisoformat)
    standup.add_argument("--tz", default=os.getenv("TZ"), help="IANA time zone")
    standup.add_argument("--email", action="append", default=[], help="Filter by exact author email (repeatable)")
    standup.add_argument("--format", choices=["text", "markdown", "json"], default="text")
    standup.add_argument("--sources", help="Comma-separated sources (default: Git and all connected accounts)")
    args = parser.parse_args(argv)
    if args.command == "auth":
        try:
            manage(args.action, args.source)
            return 0
        except (SourceError, OSError) as exc:
            print(exc, file=sys.stderr)
            return 1
    try:
        zone = timezone(args.tz)
        window = Window.ending(args.date or datetime.now(zone).date(), args.days, zone)
        window.end  # Validate that the exclusive boundary is representable.
    except (OSError, ZoneInfoNotFoundError, ValueError, OverflowError) as exc:
        parser.error(f"Invalid date range or timezone (try --tz UTC): {exc}")
    path = args.path.expanduser().resolve()
    if args.sources is None:
        sources, warnings = accounts.discover()
        for warning in warnings:
            print(f"Skipped account check: {warning}", file=sys.stderr)
    else:
        sources = list(dict.fromkeys(s.strip() for s in args.sources.split(",")))
        if not set(sources) <= {"git", *accounts.CONNECTED}:
            parser.error("Unknown activity source")
    if "git" in sources and not path.is_dir():
        parser.error(f"Not a directory: {path}")
    results = {}
    for source in sources:
        if source == "git":
            results[source] = git.collect(window, path, {s.casefold() for s in args.email})
        else:
            results[source] = accounts.collect(source, window)
    for source, result in results.items():
        for error in result.errors:
            print(f"{source}: {error}", file=sys.stderr)
    print(render(build(window, results), args.format))
    if all(r.errors and not r.items for r in results.values()):
        return 1
    return 3 if any(r.errors for r in results.values()) else 0
