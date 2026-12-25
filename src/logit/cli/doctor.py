import asyncio
from datetime import datetime

from rich.console import Console

from logit import config
from logit.auth import credentials
from logit.network import SourceError
from logit.domain import DateRange
from logit.providers import registry
from logit.providers.base import Query
from logit.services import history, sync
from logit.storage import snapshots


def check(settings, args):
    console = Console(markup=False, highlight=False)
    zone = config.timezone(settings.zone)
    window = DateRange.ending(datetime.now(zone).date(), 1, zone)
    path = (args.path or settings.path).expanduser().resolve()
    requested = registry.names(args.sources) if args.sources is not None else settings.sources
    console.print(f"Logit · {config.location()} · {window.last} ({settings.zone})", style="bold")
    query = Query(window, path, frozenset(), settings.providers)
    candidates = requested or tuple(registry.REGISTRY)
    if any(name in registry.CONNECTED for name in candidates):
        try:
            console.print(f"Credentials · {credentials.backend()} · {credentials.diagnose()}")
        except SourceError as exc:
            console.print(f"! Credentials · {exc}", style="yellow")
    connected, warnings = asyncio.run(sync.discover(query, candidates))
    checks = [name for name in connected if name == "git" or not args.offline]
    results = asyncio.run(sync.run(checks, query, diagnose=True))
    failed = False
    for name in candidates:
        if name in warnings:
            console.print(f"! {name:<8} {warnings[name]}", style="yellow")
            failed = True
        elif name in ("github", "gitlab") and not settings.providers.get(name):
            console.print(f"· {name:<8} No repositories configured")
            failed |= bool(requested)
        elif name == "local" and name not in connected:
            console.print("· local    No local entries yet. Use logit add or logit block.")
        elif name not in connected:
            console.print(f"· {name:<8} No usable credential found. Run logit setup.")
            failed |= bool(requested)
        elif name not in results:
            console.print(f"· {name:<8} Configured locally (access unverified)")
        else:
            status = results[name]
            failed |= not status.ok
            symbol = "✓" if status.ok else "!"
            console.print(f"{symbol} {name:<8} {status.detail}", style="green" if status.ok else "red")
    inventory = snapshots.inventory()
    for (name, key), (count, stamp) in inventory.items():
        if name in candidates and key == snapshots.scope(name, query):
            console.print(f"  {name} · {count} saved days · last sync {history.timestamp(stamp)}", style="dim")
    return int(failed)
