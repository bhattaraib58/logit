import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from logit import config
from logit.auth.credentials import manage
from logit.cli import local, setup
from logit.cli.standup import run_report
from logit.domain import dates
from logit.network import SourceError
from logit.providers import registry


def make_parser():
    parser = argparse.ArgumentParser(
        prog="logit",
        description="Show today’s activity, or choose a report below.",
        epilog="Examples: logit last 10 · logit last friday · logit 2026-12-24 · logit standup --copy",
    )
    commands = parser.add_subparsers(required=True, dest="command")
    local.register(commands)
    auth = commands.add_parser("auth", help="Manage saved credentials")
    auth.add_argument("action", choices=["login", "logout", "status"])
    auth.add_argument("source", choices=registry.CONNECTED)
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
    options.add_argument("--format", choices=["text", "rich", "markdown", "slack", "json"])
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
    work = commands.add_parser("work", parents=[options], help="Inspect one work item across dates")
    work.add_argument("key", help="Ticket or work item key")
    work.add_argument("-d", "--days", type=int, default=10, help="History length (default 10 days)")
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
        if args.command in ("add", "block", "link", "unlink"):
            return local.handle(args, settings)
        if args.command == "setup":
            return setup.wizard(settings)
        if args.command == "config":
            setup.describe(settings)
            return 0
        if args.command == "doctor":
            from logit.cli.doctor import check
            return check(settings, args)
        return run_report(parser, args, settings)
    except sqlite3.Error as exc:
        print(f"Local storage: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("Setup interrupted.", file=sys.stderr)
        return 1
    except (SourceError, OSError, ValueError, ZoneInfoNotFoundError) as exc:
        print(f"Logit configuration: {exc}", file=sys.stderr)
        return 1
