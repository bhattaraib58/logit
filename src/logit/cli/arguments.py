"""Define command syntax separately from command execution."""
import argparse
from datetime import date
from pathlib import Path

from logit.auth import credentials
from logit.cli import help as cli_help
from logit.cli import local
from logit.domain import dates
from logit.providers import registry


def _settings_commands(commands) -> None:
    """Register account, configuration, storage and diagnostic commands."""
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


def _collection_options() -> argparse.ArgumentParser:
    """Build the common repository, time zone and author options."""
    common_parser = argparse.ArgumentParser(add_help=False)
    common_parser.add_argument("-p", "--path", type=Path, help="Repository or projects directory")
    common_parser.add_argument("--tz", help="IANA time zone")
    common_parser.add_argument("--email", action="append", default=[], help="Exact Git author email (repeatable)")
    return common_parser


def _sync_commands(commands, common_parser) -> None:
    """Register commands that load a date window without exporting a report."""
    sync_parser = commands.add_parser("sync", parents=[common_parser], help="Sync activity to local SQLite storage")
    sync_parser.add_argument("-s", "--sources", "--source", dest="sources", help="Comma-separated sources")
    sync_parser.add_argument("--full", action="store_true", help="Replace every date in the requested window")
    range_group = sync_parser.add_mutually_exclusive_group()
    range_group.add_argument("-d", "--days", type=int, help="Number of days (default 10)")
    range_group.add_argument("--date", type=date.fromisoformat, help="One date (YYYY-MM-DD)")
    timeline = commands.add_parser("ui", parents=[common_parser], help="Browse a timeline of activity")
    timeline.add_argument("-d", "--days", type=int, default=10, help="Dates to load, ending today")
    timeline.add_argument("--offline", action="store_true", help="Browse saved history")
    timeline.add_argument("-s", "--sources", "--source", help="Comma-separated sources")
    timeline.add_argument("--rich", action="store_true", help="Use the built-in Rich viewer even if Textual is installed")


def _report_options(common_parser) -> argparse.ArgumentParser:
    """Share source selection, freshness and rendering options across reports."""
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
    return report_parser


def _report_commands(commands, report_parser) -> None:
    """Register report shortcuts and the arguments specific to each period."""
    for name, help_text in [("today", "Today (default)"), ("standup", "Previous workday and today")]:
        cmd_parser = commands.add_parser(name, parents=[report_parser], help=help_text)
        if name == "standup":
            cmd_parser.add_argument("--no-input", action="store_true", help="Print and exit without interactive actions")
            cmd_parser.add_argument("--summary", action="store_true", help="Generate a concise update for any date range")
        period = cmd_parser.add_argument_group("Dates").add_mutually_exclusive_group()
        period.add_argument("-d", "--days", type=int, help="N calendar dates ending today")
        period.add_argument("--date", type=date.fromisoformat, help="YYYY-MM-DD")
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


def make_parser() -> cli_help.Parser:
    """Build the command tree without accessing local configuration or credentials."""
    parser = cli_help.Parser(prog="logit", usage="logit [--profile NAME] [command] [options]")
    parser.add_argument("--profile", metavar="NAME", help="Use separate preferences, saved accounts and history")
    commands = parser.add_subparsers(required=True, dest="command", prog="logit", metavar="command")
    local.register(commands)
    _settings_commands(commands)
    common = _collection_options()
    _sync_commands(commands, common)
    _report_commands(commands, _report_options(common))
    for name, command in commands.choices.items():
        command.configure_command(name)
    parser.command_names = tuple(commands.choices)
    return parser


def parse(parser: cli_help.Parser, raw: list[str]) -> argparse.Namespace:
    """Normalize shortcuts after the optional leading profile argument."""
    prefix = 0
    if raw[:1] == ["--profile"]:
        if len(raw) == 1 or raw[1].startswith("-"):
            parser.error("--profile requires a name")
        prefix = 2
    elif raw and raw[0].startswith("--profile="):
        prefix = 1
    tail = cli_help.route(parser, dates.normalize(raw[prefix:]), parser.command_names)
    return parser.parse_args([*raw[:prefix], *tail])
