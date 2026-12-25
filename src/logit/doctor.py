from datetime import datetime
from shutil import which

from rich.console import Console

from . import providers, config
from .domain import Window
from .sources import git


def check(settings, args):
    console = Console(markup=False, highlight=False)
    zone = config.timezone(settings.zone)
    window = Window.ending(datetime.now(zone).date(), 1, zone)
    path = (args.path or settings.path).expanduser().resolve()
    requested = providers.names(args.sources) if args.sources is not None else settings.sources
    console.print(f"Logit · {config.location()} · {window.last} ({settings.zone})", style="bold")
    failed = False
    if not requested or "git" in requested:
        errors = []
        count = sum(1 for _ in git.discover(path, errors)) if path.is_dir() else 0
        if not which("git") or not count or errors:
            failed = True
            console.print(f"! git      Check Git installation and projects directory {path}", style="yellow")
        else:
            label = "repository" if count == 1 else "repositories"
            console.print(f"✓ git      {count} {label} in {path}", style="green")
    candidates = [name for name in (requested or providers.CONNECTED) if name != "git"]
    connected, warnings = providers.discover(candidates)
    query = providers.Query(window, path, frozenset(), settings.providers)
    results = {} if args.offline else providers.collect(connected, query)
    for name in candidates:
        if name in warnings:
            console.print(f"! {name:<8} {warnings[name]}", style="yellow")
            failed = True
        elif name not in connected:
            console.print(f"· {name:<8} No usable credential found. Run logit setup.")
            failed |= bool(requested)
        elif args.offline:
            console.print(f"· {name:<8} Configured locally (access unverified)")
        elif results[name].errors:
            failed = True
            console.print(f"! {name:<8} {results[name].errors[0]}", style="red")
        else:
            console.print(f"✓ {name:<8} Connected · {len(results[name].items)} items today", style="green")
    return int(failed)
