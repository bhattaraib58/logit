import asyncio
import sqlite3
from datetime import UTC, datetime

from rich.console import Console

from logit import config
from logit.auth import credentials
from logit.network import SourceError
from logit.domain import DateRange
from logit.providers import registry
from logit.providers.base import Query
from logit.services import history, sync
from logit.storage import database, snapshots


def check(settings, args):
    console = Console(markup=False, highlight=False)
    zone = config.timezone(settings.zone)
    window = DateRange.ending(datetime.now(zone).date(), 1, zone)
    path = (args.path or settings.path).expanduser().resolve()
    requested = registry.names(args.sources) if args.sources is not None else settings.sources
    console.print(f"Logit · {config.location()} · {window.last} ({settings.zone})", style="bold")
    query = Query(window, path, frozenset(settings.emails), settings.providers)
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
    try:
        if database.location().exists():
            with database.connect() as db:
                if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise sqlite3.DatabaseError
            inventory = snapshots.inventory()
            console.print("✓ Database  Healthy", style="green")
        else:
            console.print("· Database  Created on first sync or local entry")
            inventory = {}
    except (sqlite3.Error, OSError):
        console.print("! Database  Cannot read or verify history. Check permissions and backups.", style="red")
        return 1
    latest = None
    for (name, key), (count, stamp) in inventory.items():
        if name in candidates and key == snapshots.scope(name, query):
            latest = max(latest or stamp, stamp)
            console.print(f"  {name} · {count} saved days · last sync {history.timestamp(stamp)}", style="dim")
    if latest is not None:
        seconds = max(0, int(datetime.now(UTC).timestamp()) - latest)
        amount, unit = ((seconds // 86400, "day") if seconds >= 86400 else
                        (seconds // 3600, "hour") if seconds >= 3600 else (seconds // 60, "minute"))
        age = f"{amount} {unit}{'s' if amount != 1 else ''} ago" if amount else "just now"
        console.print(f"Last sync   {age}")
    else:
        console.print("Last sync   No saved dates for these settings")
    return int(failed)
