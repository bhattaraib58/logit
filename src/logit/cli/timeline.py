"""Navigate a fixed report without fetching again or modifying saved activity."""

from collections import defaultdict
from dataclasses import dataclass
from importlib.util import find_spec
from typing import Annotated

import typer
from rich.console import Console
from rich.text import Text

from logit.cli import interactive
from logit.cli.arguments import Collection, Days, Offline
from logit.renderers.terminal import clean
from logit.services.summary import description


@dataclass(kw_only=True)
class Browse(Collection):
    """Load a timeline for interactive inspection."""

    days: Days = 10
    offline: Offline = False
    rich: Annotated[bool, typer.Option("--rich", help="Use the built-in Rich viewer")] = False


class Timeline:
    """Maintain the current date, source filter, expanded groups and selection."""

    def __init__(self, report):
        """Start at the latest date with all sources visible."""
        self.report = report
        self.dates = list(report["days"])
        self.index = len(self.dates) - 1
        self.filters = [None, *report["complete"]]
        self.filter_index = 0
        self.expanded = set()
        self.cursor = 0

    def rows(self):
        """Build the visible group headings and child entries for the current filter."""
        groups = defaultdict(list)
        source = self.filters[self.filter_index]
        for row in self.report["days"][self.dates[self.index]]:
            if not source or row["source"] == source:
                groups[row["group"]].append(row)
        lines = []
        for group, entries in groups.items():
            opened = group in self.expanded
            title = f"{'▾' if opened else '▸'} {clean(group)}  ·  {len(entries)}"
            lines.append((group, title, "bold cyan"))
            if opened:
                for row in entries:
                    when = row["at"][11:16]
                    if row["end"]:
                        when += "–" + row["end"][11:16]
                    repo = row["project"] + " " if row["source"] == "git" else ""
                    label = f"   {when}  {row['source']}  {repo}{description(row)}"
                    lines.append((group, clean(label), ""))
        return lines

    def move(self, key):
        """Apply a navigation key and keep the selection valid after expanding or filtering."""
        if key in ("left", "right", "s"):
            if key == "s":
                self.filter_index = (self.filter_index + 1) % len(self.filters)
            else:
                self.index = max(0, min(len(self.dates) - 1, self.index + (1 if key == "right" else -1)))
            self.cursor = 0
            self.expanded.clear()
            return
        rows = self.rows()
        if not rows:
            return
        if key in ("up", "down"):
            self.cursor = max(0, min(len(rows) - 1, self.cursor + (1 if key == "down" else -1)))
        elif key in ("\n", "\r", "enter", " "):
            group = rows[self.cursor][0]
            self.cursor = next(i for i, row in enumerate(rows) if row[0] == group)
            self.expanded.symmetric_difference_update([group])

    def view(self, height, width):
        """Render the visible page and a wrapped preview of the selected line."""
        rows = self.rows()
        source = self.filters[self.filter_index] or "All sources"
        output = Text(no_wrap=True, overflow="ellipsis")
        output.append(
            f" LOGIT   {self.dates[self.index]}   {source}   {self.index + 1}/{len(self.dates)}\n", "bold cyan"
        )
        output.append(" ←/→ Date   ↑/↓ Move   Enter Expand   s Source   q Quit\n", "dim")
        failed = [name for name, ok in self.report["complete"].items() if not ok]
        if failed:
            output.append(" Incomplete data · " + ", ".join(failed) + "\n", "yellow")
        if self.report.get("sync"):
            oldest = min(info["oldest_sync"] for info in self.report["sync"].values())
            output.append(f" Oldest sync · {oldest}\n", "dim")
        if not rows:
            output.append("\n No recorded activity", "dim")
            return output
        size = max(1, height - output.plain.count("\n") - 5)
        start = max(0, min(self.cursor - size // 2, len(rows) - size))
        for index, (_, label, style) in enumerate(rows[start : start + size], start):
            output.append(" " + label + "\n", "reverse bold" if index == self.cursor else style)
        selected = Text(rows[self.cursor][1].strip())
        output.append("\n")
        for line in selected.wrap(Console(), max(1, width - 3))[:3]:
            output.append(" " + line.plain + "\n", "yellow")
        return output


def browse(report, rich=False):
    """Use Textual when available, otherwise navigate the report in a Rich screen."""
    model = Timeline(report)
    if not rich and find_spec("textual") is not None:
        from logit.cli.dashboard import Dashboard

        Dashboard(model).run()
        return
    console = Console()
    with console.screen(hide_cursor=True) as screen:
        while True:
            screen.update(model.view(console.height, console.width))
            key = interactive.key()
            if key in ("q", "escape", "", "\x03", "\x04"):
                return
            model.move(key)
