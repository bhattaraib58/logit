from datetime import datetime
from shutil import which

from rich.console import Console

from . import accounts, config
from .domain import Window
from .sources import git


def check(settings, args):
    console = Console(markup=False, highlight=False)
    zone = config.timezone(settings.zone)
    window = Window.ending(datetime.now(zone).date(), 1, zone)
    path = (args.path or settings.path).expanduser().resolve()
    requested = tuple(s.strip() for s in args.sources.split(",")) if args.sources else settings.sources
    if any(s not in ("git", *accounts.CONNECTED) for s in requested):
        raise ValueError("Unknown activity source")
    console.print(f"Logit · {config.location()} · {window.last} ({settings.zone})", style="bold")
    failed = False
    if not requested or "git" in requested:
        errors = []
        count = sum(1 for _ in git.discover(path, errors)) if path.is_dir() else 0
        if not which("git") or not count or errors:
            failed = True
            console.print(f"! git      Check Git installation and projects directory {path}", style="yellow")
        else:
            console.print(f"✓ git      {count} repositories in {path}", style="green")
    connected, warnings = accounts.discover(requested or accounts.CONNECTED)
    for warning in warnings:
        console.print(f"! {warning}", style="yellow")
        failed = True
    for name in accounts.CONNECTED:
        if requested and name not in requested:
            continue
        if name not in connected:
            console.print(f"· {name:<8} No usable credential found. Run logit setup.")
            failed |= bool(requested)
        elif args.offline:
            console.print(f"· {name:<8} Configured locally (access unverified)")
        else:
            result = accounts.collect(name, window, settings.providers)
            if result.errors:
                failed = True
                console.print(f"! {name:<8} {result.errors[0]}", style="red")
            else:
                console.print(f"✓ {name:<8} Connected · {len(result.items)} items today", style="green")
    return int(failed)
