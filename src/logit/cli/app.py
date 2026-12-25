import argparse
import asyncio
from ..services import sync
import sys
import subprocess
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from .. import config, providers
from ..domain import dates
from . import setup
from ..renderers import terminal
from ..auth.credentials import manage
from ..network import SourceError
from ..services.standup import build
from ..renderers import render


def make_parser():
    parser = argparse.ArgumentParser(
        prog="logit",
        description="Show today’s activity, or choose a report below.",
        epilog="Examples: logit last 10 · logit last friday · logit 2026-12-24 · logit standup --copy",
    )
    commands = parser.add_subparsers(required=True, dest="command")
    auth = commands.add_parser("auth", help="Manage saved credentials")
    auth.add_argument("action", choices=["login", "logout", "status"])
    auth.add_argument("source", choices=providers.CONNECTED)
    commands.add_parser("setup", help="Set preferences and connect accounts")
    commands.add_parser("config", help="Show preferences without secrets")
    doctor = commands.add_parser("doctor", help="Check Git and connected accounts")
    doctor.add_argument("--offline", action="store_true", help="Skip remote checks")
    doctor.add_argument("--sources", help="Limit diagnostics to selected sources")
    doctor.add_argument("-p", "--path", type=Path)
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("-p", "--path", type=Path)
    options.add_argument("--tz", help="IANA time zone")
    options.add_argument("--email", action="append", default=[], help="Exact Git author email (repeatable)")
    options.add_argument("--format", choices=["text", "rich", "markdown", "json"])
    options.add_argument("--sources", help="Comma-separated sources (default: Git and connected accounts)")
    options.add_argument("--compact", action=argparse.BooleanOptionalAction, help="Reduce terminal spacing and hide counts")
    options.add_argument("--show-empty", action="store_true", help="Include inactive days")
    options.add_argument("--copy", action="store_true", help="Copy report to clipboard (Markdown by default)")
    options.add_argument("--edit", action="store_true", help="Edit locally before printing or copying")
    for name, help_text in [("today", "Today (default)"), ("standup", "Previous workday and today")]:
        cmd = commands.add_parser(name, parents=[options], help=help_text)
        period = cmd.add_mutually_exclusive_group()
        period.add_argument("-d", "--days", type=int, help="N calendar dates ending today")
        period.add_argument("--date", type=date.fromisoformat, help="YYYY-MM-DD")
    commands.add_parser("yesterday", parents=[options], help="Previous calendar day")
    commands.add_parser("week", parents=[options], help="Monday through today")
    last = commands.add_parser("last", parents=[options], help="Last N days or last Friday")
    last.add_argument("period", type=str.lower, metavar="N|WEEKDAY")
    return parser


def main(argv=None):
    parser = make_parser()
    args = parser.parse_args(dates.normalize(sys.argv[1:] if argv is None else argv))
    if args.command == "auth":
        try:
            manage(args.action, args.source)
            return 0
        except (SourceError, OSError) as exc:
            print(exc, file=sys.stderr)
            return 1
    try:
        settings = config.load()
        if args.command == "setup":
            return setup.wizard(settings)
        if args.command == "config":
            setup.describe(settings)
            return 0
        if args.command == "doctor":
            from .doctor import check
            return check(settings, args)
    except (EOFError, KeyboardInterrupt):
        print("Setup interrupted.", file=sys.stderr)
        return 1
    except (SourceError, OSError, ValueError, ZoneInfoNotFoundError) as exc:
        print(f"Logit configuration: {exc}", file=sys.stderr)
        return 1
    return run_report(parser, args, settings)


def run_report(parser, args, settings):
    if args.command == "last":
        if args.period in dates.WEEKDAYS:
            args.command = "last " + args.period
        elif args.period.isdecimal() and len(args.period) < 8 and int(args.period) > 0:
            args.days = int(args.period)
        else:
            parser.error("last requires a positive number of days or a weekday")
    if (args.edit or args.copy) and args.format in ("rich", "json"):
        parser.error("--edit and --copy require Markdown or text")
    try:
        zone = config.timezone(args.tz or settings.zone)
        window, selected = dates.select(
            args.command, datetime.now(zone).date(), zone,
            days=getattr(args, "days", None), on=getattr(args, "date", None), workdays=settings.weekdays,
        )
        window.end  # Validate that the exclusive boundary is representable.
    except (OSError, ZoneInfoNotFoundError, ValueError, OverflowError) as exc:
        parser.error(f"Invalid date range or timezone (try --tz UTC): {exc}")
    path = (args.path or settings.path).expanduser().resolve()
    try:
        sources = providers.names(args.sources) if args.sources is not None else settings.sources
    except ValueError as exc:
        parser.error(str(exc))
    query = providers.Query(window, path, frozenset(s.casefold() for s in args.email), settings.providers)
    if not sources:
        sources, warnings = asyncio.run(sync.discover(query))
        for name, warning in warnings.items():
            print(f"Skipped account check: {name}: {warning}", file=sys.stderr)
    if "git" in sources and not path.is_dir():
        parser.error(f"Not a directory: {path}")
    if sys.stderr.isatty() and len(sources) > 1:
        from rich.console import Console
        with Console(stderr=True).status("Fetching " + ", ".join(sources)):
            results = asyncio.run(sync.run(sources, query))
    else:
        results = asyncio.run(sync.run(sources, query))
    for source, result in results.items():
        for error in result.errors:
            print(f"{source}: {error}", file=sys.stderr)
    report = build(window, results, settings.providers.get("associations"))
    if selected:
        report["days"] = {k: v for k, v in report["days"].items() if k in selected}
    if not display(args, settings, report, selected):
        return 1
    if all(r.errors and not r.items for r in results.values()):
        return 1
    return 3 if any(r.errors for r in results.values()) else 0


def display(args, settings, report, selected):
    fmt = args.format or ("markdown" if args.edit or args.copy else "rich" if sys.stdout.isatty() else "text")
    if fmt != "json" and not args.show_empty and not selected:
        active = {k: v for k, v in report["days"].items() if v}
        if active:
            report["days"] = active
        elif len(report["days"]) > 1:
            first, last = next(iter(report["days"])), next(reversed(report["days"]))
            report["days"] = {f"{first} – {last}": []}
    if fmt == "rich":
        terminal.show(report, settings.compact if args.compact is None else args.compact)
    else:
        output = render(report, fmt)
        try:
            if args.edit:
                output = terminal.edit(output)
            if args.copy and output:
                terminal.copy(output)
                print("Copied report to clipboard", file=sys.stderr)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            print(f"Export failed: {exc}", file=sys.stderr)
            return False
        print(output)
    return True
