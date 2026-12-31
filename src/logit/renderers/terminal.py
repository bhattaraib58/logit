"""Human-facing output and explicit local export actions."""

import os
import shlex
import shutil
import subprocess
from collections import defaultdict
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from rich.console import Console
from rich.style import Style
from rich.table import Table
from rich.text import Text

from logit.renderers.activity import carried, description, state, statistics, time_prefix


def clean(value):
    """Replace control characters in provider text before terminal rendering."""
    return "".join(c if c.isprintable() else " " for c in value)


def hanging(console, prefix, body, style="", prefix_style="dim"):
    """Wrap long text under the body while keeping the timestamp or bullet fixed."""
    table = Table.grid()
    table.add_column(no_wrap=True)
    table.add_column(overflow="fold")
    table.add_row(Text(prefix, style=prefix_style), Text(clean(body), style=style))
    console.print(table)


def footer(report, console):
    """Show source health and distinguish an empty calendar from an incomplete one."""
    line = Text()
    labels = {"github": "GitHub", "gitlab": "GitLab"}
    for name, ok in report["complete"].items():
        line.append(("✓ " if ok else "! ") + (labels.get(name) or name.title()) + "   ", style="green" if ok else "red")
    console.rule(style="dim")
    calendars = [name for name in ("google", "outlook") if name in report["complete"]]
    if calendars and not any(row["end"] for rows in report["days"].values() for row in rows):
        complete = all(report["complete"][name] for name in calendars)
        message = "No timed meetings found" if complete else "Calendar results incomplete"
        console.print(Text(message, style="dim" if complete else "yellow"))
    cached = [info["oldest_sync"] for info in report.get("sync", {}).values() if info["cached_days"]]
    if cached:
        line.append("Oldest sync " + min(cached)[:16].replace("T", " ") + " UTC", style="dim")
    console.print(line)


def work(console, entries, show_time=True):
    """Display each timed activity under its linked ticket."""
    symbol, color = {
        "done": ("✓", "green"),
        "blocked": ("○", "red"),
        "active": ("◐", "yellow"),
        "unknown": ("·", "cyan"),
    }[state(entries)]
    first = entries[0]
    title = Text(f"  {symbol} ", style=color)
    link = first["work_link"]
    title.append(clean(first["group"]), Style(bold=True, link=link if link.startswith("https://") else None))
    console.print(title)
    for row in entries:
        prefix = row["project"] + " · " if row["kind"] == "commit" else ""
        hanging(
            console,
            "    • " + time_prefix(row, show_time),
            prefix + description(row),
            "bold red" if row["kind"] == "blocker" else "",
        )


def _counts(console: Console, rows) -> None:
    """Wrap between whole statistics so a duration stays with its unit."""
    separator = "   ·   "
    line = ""
    for count in statistics(rows):
        candidate = separator.join(filter(None, (line, count)))
        if line and len(candidate) + 2 > console.width:
            console.print(Text("  " + line, style="bold"))
            line = count
        else:
            line = candidate
    console.print(Text("  " + line, style="bold"))


def _sections(rows):
    """Keep meetings chronological, even when a manual link also gives them a ticket."""
    groups = {
        "WORK": defaultdict(list),
        "OTHER DEVELOPMENT": defaultdict(list),
        "NOTES & PLANS": defaultdict(list),
        "MEETINGS": defaultdict(list),
    }
    for row in rows:
        if row["end"]:
            groups["MEETINGS"][""].append(row)
        elif row["work_item"]:
            groups["WORK"][row["work_item"]].append(row)
        elif row["kind"] == "commit":
            groups["OTHER DEVELOPMENT"][row["project"]].append(row)
        else:
            groups["NOTES & PLANS"][row["project"]].append(row)
    return groups


def _meetings(console: Console, entries, show_time) -> None:
    """Show each booking with local times and any explicit ticket assignment."""
    for row in sorted(entries, key=lambda entry: entry["at"]):
        stamp = time_prefix(row, show_time)
        prefix = row["work_item"] + " · " if row["work_item"] else ""
        hanging(console, "  • " + stamp, prefix + description(row), prefix_style="cyan")


def _project(console: Console, group: str, entries, show_time) -> None:
    """Print unlinked commits and local entries under their project."""
    if group:
        console.print(Text("  " + clean(group), style="bold green"))
    bullet = "    • " if group else "  • "
    for row in entries:
        stamp = time_prefix(row, show_time)
        style = "bold red" if row["kind"] == "blocker" else ""
        hanging(console, bullet + stamp, description(row), style)


def show(report, compact=False, console=None, *, show_time=True) -> None:
    """Render daily counts and grouped activity followed by one source status line."""
    console = console or Console()
    for index, (day, rows) in enumerate(report["days"].items()):
        if index and not compact:
            console.print()
        heading = date.fromisoformat(day).strftime("%A, %b %d · %Y") if rows else day
        console.rule(Text(heading, style="bold cyan"), align="left", style="dim cyan")
        if not rows:
            message = "No activity found" if all(report["complete"].values()) else "Incomplete data"
            console.print("  " + message, style="dim")
            continue
        if not compact:
            _counts(console, rows)
        for title, groups in _sections(rows).items():
            if not groups:
                continue
            if not compact:
                console.print()
            console.print(Text(title, style="bold cyan"))
            for position, (group, entries) in enumerate(groups.items()):
                if position and not compact:
                    console.print()
                if title == "WORK":
                    work(console, entries, show_time)
                elif title == "MEETINGS":
                    _meetings(console, entries, show_time)
                else:
                    _project(console, group, entries, show_time)
    outstanding = carried(report)
    if outstanding:
        if not compact:
            console.print()
        console.print(Text("STILL OPEN", style="bold cyan"))
        for entry in outstanding:
            hanging(
                console,
                "  • " + entry["at"][:10] + "  ",
                description(entry),
                "red" if entry["kind"] == "blocker" else "",
            )
    footer(report, console)


def edit(text):
    """Open a temporary draft in the configured editor and return its final contents."""
    command = shlex.split(os.getenv("VISUAL") or os.getenv("EDITOR") or "vi")
    if not command:
        raise ValueError("Set EDITOR to a terminal editor")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "standup.md"
        path.write_text(text, encoding="utf-8")
        subprocess.run([*command, str(path)], check=True)
        return path.read_text(encoding="utf-8").rstrip()


def copy(text):
    """Send the draft to the first available platform clipboard program over stdin."""
    for command in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["clip.exe"]):
        if shutil.which(command[0]):
            subprocess.run(command, input=text, text=True, check=True)
            return
    raise OSError("No clipboard utility available. Install wl-copy or xclip.")
