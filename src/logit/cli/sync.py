"""Sync and cache commands."""

from dataclasses import dataclass
from typing import Annotated

import typer

from logit import config
from logit.cli import runtime
from logit.cli.arguments import Collection, Day, Days, choice
from logit.providers.registry import REGISTRY
from logit.services.history import timestamp
from logit.storage import snapshots


@dataclass(kw_only=True)
class Sync(Collection):
    """Save complete days for later offline reports."""

    days: Days = None
    date: Day = None
    full: Annotated[bool, typer.Option("--full", help="Replace every date in the requested window")] = False


def cache(
    action: Annotated[str, typer.Argument(callback=choice(["status", "clear"]))],
    source: Annotated[
        str | None,
        typer.Option("-s", "--source", "--sources", callback=choice([s for s in REGISTRY if s != "local"])),
    ] = None,
) -> int:
    """Inspect or clear fetched snapshots without changing manual entries."""
    runtime.prune(config.load())
    if action == "clear":
        count = snapshots.clear(source)
        print(f"Cleared {count} saved source-days. Local entries and links were preserved.")
        return 0
    found = False
    for (name, _), (days, stamp) in snapshots.inventory().items():
        if source and source != name:
            continue
        found = True
        print(f"{name} · {days} saved days · last sync {timestamp(stamp)}")
    if not found:
        print("No synced activity.")
    return 0


def show_sync(results):
    """Summarize fetched and reused dates for each provider."""
    for name, result in results.items():
        state = "incomplete" if result.errors else "ok"
        print(
            f"{name} · {state} · {len(result.items)} activities · "
            f"{result.fetched_days} fetched days · {result.cached_days} saved days"
            + (f" · last sync {result.last_sync}" if result.last_sync else "")
        )
