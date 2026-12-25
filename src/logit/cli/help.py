"""Short entry points and a searchable command index. Help never loads user settings."""
import argparse
import difflib
import sys
from io import StringIO
from typing import NoReturn

from rich.console import Console
from rich.table import Table
from rich.text import Text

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
    "block": ('"Waiting on access"', "Record a blocker"),
    "edit": ('local:ID "New text"', "Change a saved entry"),
    "remove": ("local:ID", "Delete a saved entry"),
    "link": ("SOURCE:ID PAY-42", "Attach activity to a ticket"),
    "unlink": ("SOURCE:ID", "Remove a manual link"),
}
SETTINGS = {
    "setup": ("", "Connect accounts and choose defaults"),
    "doctor": ("", "Check sources, storage and sync"),
    "config": ("", "Show preferences and paths"),
    "auth": ("login jira", "Log in, log out or check an account"),
    "sync": ("", "Save activity for offline use"),
    "cache": ("status", "Inspect or clear saved activity"),
}
GROUPS = {"report": REPORTS, "notes": NOTES}
DAILY = {
    "": REPORTS["today"], "yesterday": REPORTS["yesterday"], "standup": REPORTS["standup"],
    "week": REPORTS["week"], "last": REPORTS["last"], "add": NOTES["add"],
}
MORE = {
    "report": ("", "Dates, monthly summaries and tickets"),
    "notes": ("", "Notes, plans, blockers and links"),
    "ui": ("", "Browse the interactive timeline"),
    "setup": SETTINGS["setup"], "doctor": SETTINGS["doctor"],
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
        sections = [("Reports", REPORTS), ("Notes", NOTES), ("Timeline", {"ui": MORE["ui"]}),
                    ("Setup and storage", SETTINGS)]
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
    "auth": "ACTION SOURCE", "config": "[ACTION]", "cache": "ACTION",
    "last": "N|WEEKDAY", "work": "KEY", "report": "--from DATE --to DATE",
    "edit": "local:ID MESSAGE", "remove": "local:ID", "link": "SOURCE:ID KEY",
    "unlink": "SOURCE:ID", "add": "MESSAGE", "plan": "MESSAGE", "block": "MESSAGE",
}
EXAMPLES = {
    "standup": "standup --copy   ·   logit standup -d 10 --summary",
    "today": "--sources git,jira", "report": "report --from 2026-12-01 --to 2026-12-25",
    "sync": "sync -s jira -d 7", "ui": "ui -d 14 --offline",
    "config": "config --edit", "cache": "cache clear --source jira",
    "auth": "auth login jira", "doctor": "doctor --offline",
}


class Parser(argparse.ArgumentParser):
    """Keep errors concise even when argparse knows many compatibility aliases."""

    example: str | None = None
    command_names: tuple[str, ...] = ()

    def format_help(self):
        """Use the short guide at the root and argparse's generated options for each command."""
        if self.prog == "logit":
            return guide()
        buffer = StringIO()
        console = output(buffer)
        for line in super().format_help().splitlines():
            style = "bold cyan" if line and not line.startswith(" ") else ""
            console.print(Text(line, style=style))
        if self.example:
            console.print(Text("\nExample  " + self.example, style="cyan"))
        return buffer.getvalue()

    def configure_command(self, name):
        """Attach concise usage, examples and the trailing profile option to a command."""
        syntax = SYNTAX.get(name, "")
        self.usage = " ".join(filter(None, ("%(prog)s", syntax, "[options]")))
        args, description = (REPORTS | NOTES | SETTINGS | MORE).get(name, ("", ""))
        if name == "report":
            description = "Summarize an inclusive date range."
        self.description = description
        self.example = "logit " + EXAMPLES.get(name, f"{name} {args}") if args or name in EXAMPLES else None
        # Accept a trailing profile without replacing the value supplied at the root.
        self.add_argument("--profile", default=argparse.SUPPRESS, metavar="NAME", help="Use a named profile")

    def error(self, message: str) -> NoReturn:
        """Exit with a focused diagnostic instead of repeating the entire command list."""
        self.exit(2, f"{self.prog}: {message}\nTry '{self.prog} --help'.\n")


def unknown(parser, name, choices, prefix="logit"):
    """Suggest a close spelling without executing it."""
    matches = difflib.get_close_matches(name, choices, n=1, cutoff=0.6)
    hint = f" Did you mean '{prefix} {matches[0]}'?" if matches else ""
    parser.error(f"Unknown command {name!r}.{hint}")


def route(parser, argv, commands):
    """Resolve grouped spellings to the existing commands before parsing their flags."""
    asking = argv[:1] == ["help"]
    if asking:
        argv = argv[1:]
        if not argv or argv in (["all"], ["--help"], ["-h"]):
            print(guide("all" if argv == ["all"] else ""), end="")
            parser.exit()
    if argv in (["auth"], ["cache"]):
        return [*argv, "--help"]
    if argv and argv[0] in GROUPS:
        topic, *rest = argv
        if not rest or rest in (["--help"], ["-h"]):
            print(guide(topic), end="")
            parser.exit()
        # A leading option retains the original report --from ... --to ... syntax.
        if topic == "report" and not rest[0].startswith("-"):
            rest = dates.normalize(rest)
        if rest[0] in GROUPS[topic]:
            argv = ["report", *rest[1:]] if rest[0] == "range" else rest
        elif topic != "report" or not rest[0].startswith("-"):
            unknown(parser, rest[0], GROUPS[topic], "logit " + topic)
    if asking:
        if len(argv) != 1 or argv[0].startswith("-"):
            parser.error("Use 'logit help COMMAND' or 'logit help all'")
        argv = [*argv, "--help"]
    if argv and argv[0] not in commands and not argv[0].startswith("-"):
        unknown(parser, argv[0], [*commands, "notes", "help"])
    return argv
