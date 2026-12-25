import argparse
import sys
import subprocess
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from . import accounts, config, dates, setup, terminal
from .credentials import manage
from .network import SourceError
from .report import build, render
from .sources import git


def main(argv=None):
    parser = argparse.ArgumentParser(prog="logit")
    commands = parser.add_subparsers(required=True, dest="command")
    auth = commands.add_parser("auth", help="Manage saved credentials")
    auth.add_argument("action", choices=["login", "logout", "status"])
    auth.add_argument("source", choices=accounts.CONNECTED)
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
    if args.sources is None and settings.sources:
        sources = settings.sources
    elif args.sources is None:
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
            results[source] = accounts.collect(source, window, settings.providers)
    for source, result in results.items():
        for error in result.errors:
            print(f"{source}: {error}", file=sys.stderr)
    report = build(window, results)
    if selected:
        report["days"] = {k: v for k, v in report["days"].items() if k in selected}
    fmt = args.format or ("markdown" if args.edit or args.copy else "rich" if sys.stdout.isatty() else "text")
    if fmt != "json" and not args.show_empty and not selected:
        active = {k: v for k, v in report["days"].items() if v}
        if active:
            report["days"] = active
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
            return 1
        print(output)
    if all(r.errors and not r.items for r in results.values()):
        return 1
    return 3 if any(r.errors for r in results.values()) else 0
