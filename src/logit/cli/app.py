import argparse
import re
import sqlite3
import sys
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from logit import config, paths, profiles
from logit.auth import credentials
from logit.config.settings import save_backend
from logit.cli import help as cli_help
from logit.cli import local, preferences as settings_commands, setup
from logit.cli.standup import run_report
from logit.domain import dates
from logit.network import SourceError
from logit.providers import registry


def make_parser():
    parser = cli_help.Parser(prog="logit", usage="logit [--profile NAME] [command] [options]")
    parser.add_argument("--profile", metavar="NAME", help="Use separate preferences, saved accounts and history")
    commands = parser.add_subparsers(required=True, dest="command", prog="logit", metavar="command")
    local.register(commands)
    auth_parser = commands.add_parser("auth", help="Manage saved credentials")
    auth_parser.add_argument("action", choices=["login", "logout", "status"], metavar="ACTION", help="login, logout or status")
    auth_parser.add_argument("source", choices=registry.CONNECTED, metavar="SOURCE", help=", ".join(registry.CONNECTED))
    commands.add_parser("setup", help="Set preferences and connect accounts")
    preferences = commands.add_parser("config", help="Show or change preferences")
    preferences.add_argument("action", nargs="?", choices=["path", "list", "open", "reset"], metavar="ACTION",
                             help="path, list, open or reset")
    preferences.add_argument("--auth-backend", choices=credentials.BACKENDS, help="file explicitly opts into plaintext storage")
    preferences.add_argument("--email", action="append", help="Save exact Git author emails (repeatable)")
    preferences.add_argument("--edit", action="store_true", help="Run the settings wizard")
    preferences.add_argument("--persistence", action=argparse.BooleanOptionalAction, help="Allow syncing fetched activity")
    preferences.add_argument("--retention-days", type=int, help="Keep N activity dates, 0 for unlimited")
    doctor_parser = commands.add_parser("doctor", help="Check Git and connected accounts")
    doctor_parser.add_argument("--offline", action="store_true", help="Skip remote checks")
    doctor_parser.add_argument("-s", "--sources", "--source", help="Limit diagnostics to selected sources")
    doctor_parser.add_argument("-p", "--path", type=Path, help="Repository or projects directory")
    cache_parser = commands.add_parser("cache", help="Inspect or clear synced history")
    cache_parser.add_argument("action", choices=["status", "clear"], metavar="ACTION", help="status or clear")
    cache_parser.add_argument("-s", "--source", "--sources", metavar="SOURCE", help="Limit to one source",
                              choices=[s for s in registry.REGISTRY if s != "local"])
    common_parser = argparse.ArgumentParser(add_help=False)
    common_parser.add_argument("-p", "--path", type=Path, help="Repository or projects directory")
    common_parser.add_argument("--tz", help="IANA time zone")
    common_parser.add_argument("--email", action="append", default=[], help="Exact Git author email (repeatable)")
    sync_parser = commands.add_parser("sync", parents=[common_parser], help="Sync activity to local SQLite storage")
    sync_parser.add_argument("-s", "--sources", "--source", dest="sources", help="Comma-separated sources")
    sync_parser.add_argument("--full", action="store_true", help="Replace every date in the requested window")
    range_group = sync_parser.add_mutually_exclusive_group()
    range_group.add_argument("-d", "--days", type=int, help="Number of days (default 10)")
    range_group.add_argument("--date", type=date.fromisoformat, help="One date (YYYY-MM-DD)")
    report_parser = argparse.ArgumentParser(add_help=False, parents=[common_parser])
    data = report_parser.add_argument_group("Sources")
    data.add_argument("-s", "--sources", "--source", metavar="LIST", help="Comma-separated sources, e.g. git,jira")
    freshness = data.add_mutually_exclusive_group()
    freshness.add_argument("--offline", action="store_true", help="Read synced activity without account checks")
    freshness.add_argument("--refresh", action="store_true", help="Fetch live activity and update previously synced sources")
    display = report_parser.add_argument_group("Display and export")
    display.add_argument("-f", "--format", metavar="FORMAT", choices=["text", "rich", "markdown", "slack", "json"],
                         help="text, rich, markdown, slack or json")
    display.add_argument("--compact", action=argparse.BooleanOptionalAction, help="Reduce terminal spacing and hide counts")
    display.add_argument("--show-empty", action="store_true", help="Include inactive days")
    display.add_argument("--copy", action="store_true", help="Copy report to clipboard (Markdown by default)")
    display.add_argument("--edit", action="store_true", help="Edit locally before printing or copying")
    display.add_argument("--details", action="store_true", help="Show the full timeline")
    for name, help_text in [("today", "Today (default)"), ("standup", "Previous workday and today")]:
        cmd_parser = commands.add_parser(name, parents=[report_parser], help=help_text)
        if name == "standup":
            cmd_parser.add_argument("--no-input", action="store_true", help="Print and exit without interactive actions")
            cmd_parser.add_argument("--summary", action="store_true", help="Generate a concise update for any date range")
        period = cmd_parser.add_argument_group("Dates").add_mutually_exclusive_group()
        period.add_argument("-d", "--days", type=int, help="N calendar dates ending today")
        period.add_argument("--date", type=date.fromisoformat, help="YYYY-MM-DD")
    timeline = commands.add_parser("ui", parents=[common_parser], help="Browse a timeline of activity")
    timeline.add_argument("-d", "--days", type=int, default=10, help="Dates to load, ending today")
    timeline.add_argument("--offline", action="store_true", help="Browse saved history")
    timeline.add_argument("-s", "--sources", "--source", help="Comma-separated sources")
    timeline.add_argument("--rich", action="store_true", help="Use the built-in Rich viewer even if Textual is installed")
    work_parser = commands.add_parser("work", parents=[report_parser], help="Inspect one work item across dates")
    work_parser.add_argument("key", help="Ticket or work item key")
    work_parser.add_argument("-d", "--days", type=int, default=10, help="History length (default 10 days)")
    commands.add_parser("yesterday", parents=[report_parser], help="Previous calendar day")
    commands.add_parser("week", parents=[report_parser], help="Monday through today")
    commands.add_parser("month", parents=[report_parser], help="First of this month through today")
    custom = commands.add_parser("report", parents=[report_parser], help="Summarize an inclusive date range")
    custom.add_argument("--from", dest="start", required=True, type=date.fromisoformat, metavar="DATE", help="First date (YYYY-MM-DD)")
    custom.add_argument("--to", dest="end", required=True, type=date.fromisoformat, metavar="DATE", help="Last date, inclusive")
    last_parser = commands.add_parser("last", parents=[report_parser], help="Last N days or last Friday")
    last_parser.add_argument("period", type=str.lower, metavar="N|WEEKDAY", help="A day count or weekday, e.g. 10 or friday")
    for name, command in commands.choices.items():
        command.configure_command(name)
    parser.command_names = tuple(commands.choices)
    return parser


def main(argv=None):
    parser = make_parser()
    raw = list(sys.argv[1:] if argv is None else argv)
    prefix = 2 if raw[:1] == ["--profile"] else 1 if raw and raw[0].startswith("--profile=") else 0
    if prefix == 2 and (len(raw) < 2 or raw[1].startswith("-")):
        parser.error("--profile requires a name")
    tail = cli_help.route(parser, dates.normalize(raw[prefix:]), parser.command_names)
    args = parser.parse_args([*raw[:prefix], *tail])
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


def dispatch(parser, args):
    try:
        if args.command == "config" and args.action:
            if args.auth_backend or args.edit or args.email or args.persistence is not None or args.retention_days is not None:
                parser.error("Run config actions separately from preference changes")
            if args.action != "list":
                return settings_commands.manage(args.action)
        paths.migrate()
        if args.command == "config" and args.auth_backend:
            if args.edit or args.email or args.persistence is not None or args.retention_days is not None:
                parser.error("Change --auth-backend separately from other preferences")
            save_backend(args.auth_backend)
        settings = config.load()
        credentials.configure(settings.providers.get("auth", {}))
        if args.command == "auth":
            credentials.manage(args.action, args.source)
            return 0
        if args.command == "config" and (args.email or args.persistence is not None or args.retention_days is not None):
            if args.edit:
                parser.error("Run config --edit separately from storage changes")
            if args.email:
                emails = tuple(dict.fromkeys(e.strip().casefold() for e in args.email if e.strip()))
                if any("@" not in e for e in emails):
                    parser.error("Use exact Git author email addresses")
                settings = replace(settings, emails=emails)
            if args.retention_days is not None:
                if not 0 <= args.retention_days <= 36500:
                    parser.error("Retention must be 0–36500 days")
                settings = replace(settings, retention_days=args.retention_days)
            if args.persistence is not None:
                settings = replace(settings, persistence=args.persistence)
            config.save(settings)
        cutoff = None
        if settings.retention_days and args.command != "doctor":
            from logit.storage import snapshots
            today = datetime.now(config.timezone(settings.zone)).date()
            cutoff = today - timedelta(days=settings.retention_days - 1)
            snapshots.prune(cutoff)
        if args.command == "cache":
            from logit.cli.sync import cache
            return cache(args)
        if args.command in local.COMMANDS:
            return local.handle(args, settings)
        if args.command == "setup" or (args.command == "config" and args.edit):
            return setup.wizard(settings)
        if args.command == "config":
            setup.describe(settings)
            return 0
        if args.command == "doctor":
            from logit.cli.doctor import check
            return check(settings, args)
        return run_report(parser, args, settings, cutoff)
    except sqlite3.Error as exc:
        print(f"Local storage: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("Interrupted.", file=sys.stderr)
        return 1
    except (SourceError, OSError, ValueError, ZoneInfoNotFoundError) as exc:
        print(f"Logit configuration: {exc}", file=sys.stderr)
        return 1
