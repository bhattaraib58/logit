"""Short entry points and a searchable command index. Help never loads user settings."""

import difflib
import sys
from io import StringIO

import click
from rich.console import Console
from rich.table import Table
from rich.text import Text
from typer import Context
from typer.core import TyperArgument, TyperCommand, TyperGroup

from logit.domain import dates

REPORTS = {
    "today": ("", "Today's activity"),
    "yesterday": ("", "Yesterday's activity"),
    "standup": ("", "Previous workday and today"),
    "week": ("", "This week so far"),
    "month": ("", "This month so far"),
    "last": ("10", "Last 10 days, or try last friday"),
    "work": ("PAY-42", "Follow one ticket across dates"),
    "range": ("--from DATE --to DATE", "Both dates included (YYYY-MM-DD)"),
}
NOTES = {
    "add": ('"Helped debug login"', "Record work"),
    "plan": ('"Test the fix"', "Save a next step"),
    "done": ("ID", "Complete a plan"),
    "unblock": ("ID", "Resolve a blocker"),
    "block": ('"Waiting on access"', "Record a blocker"),
    "edit": ('local:ID "New text"', "Change a saved entry"),
    "remove": ("local:ID", "Delete a saved entry"),
    "link": ("SOURCE:ID PAY-42", "Attach activity to a ticket"),
    "unlink": ("SOURCE:ID", "Remove a manual link"),
}
SETTINGS = {
    "setup": ("", "Set up accounts and Outlook ICS"),
    "doctor": ("", "Check sources, storage and sync"),
    "config": ("", "Show preferences and paths"),
    "auth": ("login jira", "Log in, log out or check an account"),
    "sync": ("", "Save activity for offline use"),
    "cache": ("status", "Inspect or clear saved activity"),
}
GROUPS = {"report": REPORTS, "notes": NOTES}
DAILY = {
    "": REPORTS["today"],
    "yesterday": REPORTS["yesterday"],
    "standup": REPORTS["standup"],
    "week": REPORTS["week"],
    "last": REPORTS["last"],
    "add": NOTES["add"],
}
MORE = {
    "report": ("", "Date ranges and tickets"),
    "notes": ("", "Notes, plans, blockers and links"),
    "setup": SETTINGS["setup"],
    "auth": SETTINGS["auth"],
    "doctor": SETTINGS["doctor"],
    "help": ("all", "All commands, sync and accounts"),
}


def output(buffer: StringIO) -> Console:
    """Capture Rich output using the user's terminal width and color capability."""
    return Console(file=buffer, force_terminal=sys.stdout.isatty(), highlight=False, markup=False)


def section(console, title, rows):
    """Lay out examples side by side, stacking descriptions on narrow terminals."""
    console.print(Text(title, style="bold cyan"))
    table = Table.grid(padding=(0, 2), expand=True)
    narrow = console.width < 60
    if not narrow:
        table.add_column(max_width=min(40, console.width // 2), overflow="fold")
        table.add_column(ratio=1)
    for label, detail in rows:
        name = Text(label, style="bold")
        if narrow:
            table.add_row(name)
            table.add_row(Text("  " + detail, style="dim"))
        else:
            table.add_row(name, Text(detail))
    console.print(table)
    console.print()


def guide(topic=""):
    """Render the daily shortcuts, a command group or the full command index."""
    buffer = StringIO()
    console = output(buffer)
    if topic in GROUPS:
        sections = [(topic.title(), GROUPS[topic])]
    elif topic == "all":
        sections = [
            ("Reports", REPORTS),
            ("Notes", {"notes": ("", "List saved entries"), **NOTES}),
            ("Setup and storage", SETTINGS),
        ]
    else:
        sections = [("Everyday", DAILY), ("Explore", MORE)]
    console.print(Text("LOGIT   Activity and standups", style="bold cyan"))
    prefix = "logit" + (" " + topic if topic in GROUPS else "")
    usage = prefix if topic in GROUPS or console.width < 60 else "logit [--profile NAME]"
    console.print(Text(f"Usage  {usage} [command] [options]\n", style="dim"))
    for title, items in sections:
        rows = []
        for name, (args, detail) in items.items():
            label = "report" if name == "range" and topic == "all" else name
            rows.append((" ".join(filter(None, (prefix, label, args))), detail))
        section(console, title, rows)
    if topic == "notes":
        hint = 'logit notes add "Fix login" --ticket PAY-42'
    elif topic == "report":
        hint = "logit report --from 2026-12-01 --to 2026-12-25"
    else:
        hint = "logit help standup" if console.width < 60 else "logit --profile work standup   ·   logit help standup"
    console.print(Text(hint, style="cyan"))
    return "\n".join(line.rstrip() for line in buffer.getvalue().splitlines()) + "\n"


SYNTAX = {
    "auth": "ACTION SOURCE",
    "config": "[ACTION]",
    "cache": "ACTION",
    "last": "N|WEEKDAY",
    "work": "KEY",
    "report": "--from DATE --to DATE",
    "edit": "[ID] [MESSAGE]",
    "remove": "[ID]",
    "link": "SOURCE:ID KEY",
    "unlink": "SOURCE:ID",
    "add": "MESSAGE",
    "plan": "MESSAGE",
    "block": "MESSAGE",
    "done": "[ID]",
    "unblock": "[ID]",
}
EXAMPLES = {
    "standup": "standup --copy   ·   logit standup -d 10",
    "today": "--sources git,jira",
    "report": "report --from 2026-12-01 --to 2026-12-25",
    "sync": "sync -s jira -d 7",
    "ui": "ui -d 14 --offline",
    "config": "config --edit",
    "cache": "cache clear --source jira",
    "auth": "auth login jira",
    "doctor": "doctor --offline",
}


class Group(TyperGroup):
    """Expose registered names for shortcut routing and help coverage."""

    @property
    def command_names(self) -> tuple[str, ...]:
        """List canonical commands in registration order."""
        return tuple(self.commands)


def command_help(name: str, command: TyperCommand) -> str:
    """Render the actual Typer parameters in the same layout as the short guide."""
    buffer = StringIO()
    console = output(buffer)
    syntax = " ".join(filter(None, (name, SYNTAX.get(name), "[options]")))
    console.print(Text("usage: logit " + syntax, style="bold cyan"))
    args, description = (REPORTS | NOTES | SETTINGS | MORE).get(
        name, ("", "Show activity across an inclusive date range.")
    )
    console.print(description + "\n")
    groups = {"Arguments": [], "Options": [], "Sources": []}
    with Context(command, info_name=name, help_option_names=["-h", "--help"]) as ctx:
        for param in command.get_params(ctx):
            record = param.get_help_record(ctx)
            if record:
                title = "Arguments" if isinstance(param, TyperArgument) else "Options"
                if param.name in {"sources", "path", "email", "tz", "refresh", "offline"}:
                    title = "Sources"
                groups[title].append(record)
    for title, rows in groups.items():
        if rows:
            section(console, title, rows)
    if args or name in EXAMPLES:
        console.print(Text("Example  logit " + EXAMPLES.get(name, f"{name} {args}"), style="cyan"))
    return buffer.getvalue()


def unknown(name, choices, prefix="logit"):
    """Suggest a close spelling without executing it."""
    matches = difflib.get_close_matches(name, choices, n=1, cutoff=0.6)
    hint = f" Did you mean '{prefix} {matches[0]}'?" if matches else ""
    raise click.UsageError(f"Unknown command {name!r}.{hint}")


def route(argv: list[str], group: Group) -> list[str]:
    """Resolve grouped spellings to the existing commands before parsing their flags."""
    commands = group.commands
    if argv[:1] in (["-h"], ["--help"]):
        print(guide(), end="")
        raise SystemExit(0)
    asking = argv[:1] == ["help"]
    if asking:
        argv = argv[1:]
        if not argv or argv in (["all"], ["--help"], ["-h"]):
            print(guide("all" if argv == ["all"] else ""), end="")
            raise SystemExit(0)
    if not asking and argv in (["auth"], ["cache"]):
        argv = [*argv, "--help"]
    if argv and argv[0] in GROUPS:
        topic, *rest = argv
        if topic == "notes" and not asking and (not rest or rest[0].startswith("--profile")):
            return argv
        if not rest or rest in (["--help"], ["-h"]):
            print(guide(topic), end="")
            raise SystemExit(0)
        # A leading option retains the original report --from ... --to ... syntax.
        if topic == "report" and not rest[0].startswith("-"):
            rest = dates.normalize(rest)
        if rest[0] in GROUPS[topic]:
            argv = ["report", *rest[1:]] if rest[0] == "range" else rest
        elif topic != "report" or not rest[0].startswith("-"):
            unknown(rest[0], GROUPS[topic], "logit " + topic)
    if asking:
        if len(argv) != 1 or argv[0].startswith("-"):
            raise click.UsageError("Use 'logit help COMMAND' or 'logit help all'")
        argv = [*argv, "--help"]
    if argv and argv[0] not in commands and not argv[0].startswith("-"):
        unknown(argv[0], [*commands, "notes", "help"])
    options = argv[: argv.index("--")] if "--" in argv else argv
    if "-h" in options or "--help" in options:
        command = commands[argv[0]]
        assert isinstance(command, TyperCommand)
        print(command_help(argv[0], command), end="")
        raise SystemExit(0)
    return argv
