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

        self.search = ""
        self.draft = None
        self.help = False

    def matching(self, index):
        """Filter a date using the active source and the committed search text."""
        source = self.filters[self.filter_index]
        for row in self.report["days"][self.dates[index]]:
            if source and row["source"] != source:
                continue
            if self.search and not any(
                self.search in row[key].casefold() for key in ("group", "title", "project", "work_item", "source")
            ):
                continue
            yield row

    def _jump(self, indices):
        """Skip empty dates and leave the current date selected at a boundary."""
        for index in indices:
            if any(self.matching(index)):
                self.index = index
                break
        self.cursor = 0
        self.expanded.clear()

    def handle(self, key):
        """Route modal search and help input. Return false only when quitting."""
        if key in ("", "\x03", "\x04"):
            return False
        if self.draft is not None:
            if key in ("enter", "\r", "\n"):
                self.search = self.draft.strip().casefold()
                self.draft = None
                self._jump(reversed(range(len(self.dates))))
                self.expanded.update(row["group"] for row in self.matching(self.index))
            elif key == "escape":
                self.draft = None
            elif key in ("backspace", "\x7f", "\b"):
                self.draft = self.draft[:-1]
            elif len(key) == 1 and key.isprintable():
                self.draft += key
        elif self.help:
            self.help = False
        elif key == "?":
            self.help = True
        elif key == "/":
            self.draft = ""
        elif key == "escape" and self.search:
            self.search = ""
            self.cursor = 0
            self.expanded.clear()
        elif key in ("q", "escape"):
            return False
        else:
            self.move(key)
        return True

    def rows(self):
        """Build the visible group headings and child entries for the current filter."""
        groups = defaultdict(list)
        for row in self.matching(self.index):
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
        if key in ("p", "n"):
            indices = range(self.index - 1, -1, -1) if key == "p" else range(self.index + 1, len(self.dates))
            self._jump(indices)
            return
        if key in ("g", "t"):
            self.index = 0 if key == "g" else len(self.dates) - 1
            self.expanded.clear()
            self.cursor = 0
            return
        if key == "a":
            groups = {row["group"] for row in self.matching(self.index)}
            self.expanded = set() if self.expanded == groups else groups
            self.cursor = 0
            return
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
        if self.help:
            output.append(
                " ←/→  Date       ↑/↓  Move\n p/n  Active dates    g/t  First/latest\n"
                " Enter  Toggle group   a  Toggle all\n s  Cycle sources     /  Search\n"
                " Esc  Clear search    q  Quit\n\n Press any key to return",
                "bold",
            )
            return output
        hints = " ←/→ Date  ↑/↓ Move  Enter Expand  s Source  / Search  ? Help  q Quit"
        output.append((hints if width >= len(hints) else " / Search   ? Help   q Quit") + "\n", "dim")
        if self.draft is not None:
            output.append(f" / {self.draft}▏  Enter find · Esc cancel\n", "yellow")
        elif self.search:
            output.append(f" / {self.search} · p/n matches · Esc clear\n", "yellow")
        failed = [name for name, ok in self.report["complete"].items() if not ok]
        if failed:
            output.append(" Incomplete data · " + ", ".join(failed) + "\n", "yellow")
        if self.report.get("sync"):
            oldest = min(info["oldest_sync"] for info in self.report["sync"].values())
            output.append(f" Oldest sync · {oldest}\n", "dim")
        if not rows:
            output.append("\n No matching activity" if self.search else "\n No recorded activity", "dim")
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
            if not model.handle(interactive.key()):
                return
