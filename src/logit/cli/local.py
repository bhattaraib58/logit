"""Local work entries and explicit ticket links."""

from datetime import datetime
from typing import Annotated

import click
import typer

from logit.cli import runtime
from logit.cli.arguments import Day, Zone
from logit.config import timezone
from logit.domain import ActivityType
from logit.storage import repositories

KINDS = {"add": ActivityType.NOTE, "block": ActivityType.BLOCKER, "plan": ActivityType.PLAN}
Entry = Annotated[str, typer.Argument(metavar="local:ID")]
Identity = Annotated[str, typer.Argument(metavar="SOURCE:ID")]


def _ticket(value: str | None) -> str | None:
    """Distinguish a missing link from an explicitly empty key."""
    if value is not None and not value.strip():
        raise click.UsageError("Enter a work item key")
    return value


def record(ctx: typer.Context, message: str, ticket: str | None = None, date: Day = None, tz: Zone = None) -> int:
    """Record a note, plan or blocker, optionally backdated in the selected time zone."""
    settings = runtime.load()
    runtime.prune(settings)
    kind = KINDS[ctx.info_name]
    zone = timezone(tz or settings.zone)
    now = datetime.now(zone)
    at = datetime.combine(date, now.time(), zone) if date else now
    identity = repositories.add(kind, message, at, _ticket(ticket))
    print(f"Saved {kind.value} {identity}")
    return 0


def finish(ctx: typer.Context, identity: str) -> int:
    """Record an outcome for an open plan or blocker in the active profile."""
    runtime.load()
    kind = ActivityType.PLAN if ctx.info_name == "done" else ActivityType.BLOCKER
    key = repositories.resolve(identity)
    repositories.finish(key, kind)
    print(f"Closed {kind.value} {key}")
    return 0


def edit(identity: Entry, message: str) -> int:
    """Change the text of a local entry without changing its links."""
    runtime.prune(runtime.load())
    repositories.revise(identity, message)
    return 0


def remove(identity: Entry) -> int:
    """Delete a local entry and its manual links."""
    runtime.prune(runtime.load())
    repositories.revise(identity, None)
    return 0


def link(identity: Identity, ticket: str) -> int:
    """Assign an activity to a ticket."""
    runtime.prune(runtime.load())
    repositories.link(identity, _ticket(ticket))
    return 0


def unlink(identity: Identity) -> int:
    """Remove a manual link and restore automatic correlation."""
    runtime.prune(runtime.load())
    repositories.link(identity, None)
    return 0


def register(app: typer.Typer) -> None:
    """Register local commands, sharing one signature for all three entry kinds."""
    for command in KINDS:
        app.command(command)(record)
    for command in ("done", "unblock"):
        app.command(command)(finish)
    for handler in (edit, remove, link, unlink):
        app.command()(handler)
