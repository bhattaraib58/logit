"""Local work entries and explicit ticket links."""

from datetime import datetime
from typing import Annotated

import click
import typer
from rich.console import Console
from rich.text import Text

from logit import config
from logit.cli import interactive, runtime
from logit.cli.arguments import Day, Zone
from logit.config import timezone
from logit.domain import ActivityType
from logit.renderers.terminal import clean
from logit.storage import repositories

KINDS = {"add": ActivityType.NOTE, "block": ActivityType.BLOCKER, "plan": ActivityType.PLAN}
Entry = Annotated[str | None, typer.Argument(metavar="ID")]
Identity = Annotated[
    str, typer.Argument(metavar="SOURCE:ID", help="Short ID from logit notes or source:id from a JSON report.")
]


def _ticket(value: str | None) -> str | None:
    """Distinguish a missing link from an explicitly empty key."""
    if value is not None and not value.strip():
        raise click.UsageError("Enter a work item key")
    return value


def record(ctx: typer.Context, message: str, ticket: str | None = None, date: Day = None, tz: Zone = None) -> int:
    """Record a note, plan or blocker, optionally backdated in the selected time zone."""
    settings = config.load()
    runtime.prune(settings)
    if ctx.info_name is None:
        raise click.UsageError("Expected add, plan or block")
    kind = KINDS[ctx.info_name]
    zone = timezone(tz or settings.zone)
    now = datetime.now(zone)
    at = datetime.combine(date, now.time(), zone) if date else now
    identity = repositories.add(kind, message, at, _ticket(ticket))
    print(f"Saved {kind.value} {identity}")
    return 0


def _show(rows, zone, selected=None):
    """Show stable prefixes for scripts and a selection highlight in terminals."""
    console = Console()
    for i, row in enumerate(rows):
        stamp = datetime.fromisoformat(row["at"]).astimezone(zone).date()
        status = "closed" if row["closed_at"] else row["kind"]
        ticket = f" · {row['target']}" if row["target"] else ""
        text = f"{row['id'][:8]}  {stamp}  {status:<8}  {row['title']}{ticket}"
        console.print(Text(clean(text), style="reverse" if i == selected else ""))


def _select(action, zone, kind=None):
    """Choose a local entry with arrows or cancel without writing anything."""
    if not interactive.enabled():
        raise click.UsageError("Supply an ID in noninteractive mode. See logit notes")
    rows = [row for row in repositories.entries() if not kind or (row["kind"] == kind and not row["closed_at"])]
    if not rows:
        raise ValueError("No matching entries")
    console = Console()
    index = 0
    with console.screen(hide_cursor=True):
        while True:
            console.clear()
            console.print(f"{action} · ↑/↓ move · Enter select · q cancel", style="bold cyan")
            size = max(1, console.height - 3)
            start = max(0, index - size + 1)
            _show(rows[start : start + size], zone, index - start)
            key = interactive.key()
            if key in ("escape", "q", "", "\x03", "\x04"):
                return None
            if key in ("enter", "\r", "\n"):
                return "local:" + rows[index]["id"]
            if key in ("up", "k"):
                index = max(0, index - 1)
            if key in ("down", "j"):
                index = min(len(rows) - 1, index + 1)


def notes() -> int:
    """List all manual entries with their short IDs."""
    settings = config.load()
    rows = repositories.entries()
    if not rows:
        print("No entries yet. Try logit add or logit plan.")
    _show(rows, timezone(settings.zone))
    return 0


def finish(ctx: typer.Context, identity: Entry = None) -> int:
    """Record an outcome for an open plan or blocker in the active profile."""
    settings = config.load()
    kind = ActivityType.PLAN if ctx.info_name == "done" else ActivityType.BLOCKER
    key = repositories.resolve(identity) if identity else _select(ctx.info_name, timezone(settings.zone), kind)
    if key:
        repositories.finish(key, kind)
        print(f"Closed {kind.value} {key}")
    return 0


def edit(identity: Entry = None, message: Annotated[str | None, typer.Argument()] = None) -> int:
    """Change a local entry, prompting for missing fields only on a terminal."""
    settings = config.load()
    key = repositories.resolve(identity) if identity else _select("Edit", timezone(settings.zone))
    if not key:
        return 0
    if message is None:
        if not interactive.enabled():
            raise click.UsageError("Supply a replacement message")
        message = click.prompt("New text")
    repositories.revise(key, message)
    return 0


def remove(identity: Entry = None) -> int:
    """Confirm interactive removal and preserve direct deletion by explicit ID."""
    settings = config.load()
    key = repositories.resolve(identity) if identity else _select("Remove", timezone(settings.zone))
    if key and (identity or click.confirm(f"Delete {key}?")):
        repositories.revise(key, None)
    return 0


def link(identity: Identity, ticket: str) -> int:
    """Assign an activity to a ticket."""
    runtime.prune(config.load())
    repositories.link(identity, _ticket(ticket))
    return 0


def unlink(identity: Identity) -> int:
    """Remove a manual link and restore automatic correlation."""
    runtime.prune(config.load())
    repositories.link(identity, None)
    return 0


def register(app: typer.Typer) -> None:
    """Register local commands, sharing one signature for all three entry kinds."""
    for command in KINDS:
        app.command(command)(record)
    for command in ("done", "unblock"):
        app.command(command)(finish)
    for handler in (notes, edit, remove, link, unlink):
        app.command()(handler)
