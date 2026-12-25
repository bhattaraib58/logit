"""Human-facing output and explicit local export actions."""
import os
import shlex
import shutil
import subprocess
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from rich.console import Console
from rich.table import Table
from rich.text import Text


def clean(value):
    return "".join(c if c.isprintable() else " " for c in value)


def show(report, compact=False, console=None):
    console = console or Console()
    for day, rows in report["days"].items():
        heading = date.fromisoformat(day).strftime("%A, %b %d · %Y") if rows else day
        console.rule(Text(heading, style="bold cyan"), align="left", style="dim cyan")
        if not rows:
            console.print("  No activity found" if all(report["complete"].values()) else "  Incomplete data", style="dim")
            continue
        groups = defaultdict(list)
        for row in rows:
            groups[row["group"]].append(row)
        if not compact:
            commits = sum(row["source"] == "git" for row in rows)
            tickets = len({row["ticket"] for row in rows if row["ticket"]})
            meetings = [row for row in rows if row["end"]]
            minutes = sum((datetime.fromisoformat(r["end"]) - datetime.fromisoformat(r["at"])).total_seconds()
                          for r in meetings) // 60
            counts = [f"{n} {label}{'s' if n != 1 else ''}" for n, label in
                      [(commits, "commit"), (tickets, "ticket"), (len(meetings), "meeting")] if n]
            if minutes:
                counts.append(f"{int(minutes)} min scheduled")
            console.print(Text("  " + "   ·   ".join(counts), style="dim"))
        for group, entries in sorted(groups.items(), key=lambda pair: bool(pair[1][0]["end"])):
            title = Text("  " + clean(group), style="bold cyan" if entries[0]["end"] else "bold green")
            link = next((r["link"] for r in entries if r["link"]), "")
            if link:
                title.stylize("link " + link)
            if not compact:
                console.print()
            console.print(title)
            table = Table.grid(padding=(0, 2))
            table.add_column(style="dim", no_wrap=True)
            table.add_column(overflow="fold")
            for row in entries:
                stamp = row["at"][11:16]
                if row["end"]:
                    stamp += "–" + row["end"][11:16]
                body = Text()
                if row["related"] and row["source"] == "git":
                    body.append(clean(row["project"]) + " · ", style="dim")
                body.append(clean(row["title"]), style="yellow" if row["ticket"] else "")
                table.add_row("    " + stamp, body)
            console.print(table)
        console.print()
    footer = Text()
    for name, ok in report["complete"].items():
        footer.append(("✓ " if ok else "! ") + name + "   ", style="green" if ok else "red")
    console.print(footer)


def edit(text):
    command = shlex.split(os.getenv("VISUAL") or os.getenv("EDITOR") or "vi")
    if not command:
        raise ValueError("Set EDITOR to a terminal editor")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "standup.md"
        path.write_text(text, encoding="utf-8")
        subprocess.run([*command, str(path)], check=True)
        return path.read_text(encoding="utf-8").rstrip()


def copy(text):
    for command in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["clip.exe"]):
        if shutil.which(command[0]):
            subprocess.run(command, input=text, text=True, check=True)
            return
    raise OSError("No clipboard utility available. Install wl-copy or xclip.")
