import argparse
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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
    commands = parser.add_subparsers(required=True)
    standup = commands.add_parser("standup", help="Show daily work activity")
    standup.add_argument("-p", "--path", type=Path, default=Path.cwd())
    dates = standup.add_mutually_exclusive_group()
    dates.add_argument("-d", "--days", type=int, default=0, help="Last N dates including today (0 means today)")
    dates.add_argument("--date", type=date.fromisoformat)
    standup.add_argument("--tz", default=os.getenv("TZ"), help="IANA time zone")
    standup.add_argument("--email", action="append", default=[], help="Filter by exact author email (repeatable)")
    standup.add_argument("--format", choices=["text", "markdown", "json"], default="text")
    args = parser.parse_args(argv)
    try:
        zone = timezone(args.tz)
        window = Window.ending(args.date or datetime.now(zone).date(), args.days, zone)
        window.end  # Validate that the exclusive boundary is representable.
    except (OSError, ZoneInfoNotFoundError, ValueError, OverflowError) as exc:
        parser.error(f"Invalid date range or timezone (try --tz UTC): {exc}")
    path = args.path.expanduser().resolve()
    if not path.is_dir():
        parser.error(f"Not a directory: {path}")
    results = {"git": git.collect(window, path, {s.casefold() for s in args.email})}
    for source, result in results.items():
        for error in result.errors:
            print(f"{source}: {error}", file=sys.stderr)
    print(render(build(window, results), args.format))
    if all(r.errors and not r.items for r in results.values()):
        return 1
    return 3 if any(r.errors for r in results.values()) else 0
