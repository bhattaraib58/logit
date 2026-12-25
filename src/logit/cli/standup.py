import asyncio
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfoNotFoundError

from logit import config
from logit.cli import interactive
from logit.domain import DateRange, dates
from logit.providers import registry
from logit.providers.base import Query
from logit.renderers import brief, render, terminal
from logit.services import history, sync
from logit.cli.sync import show_sync
from logit.services.standup import build
from logit.services.brief import generate
from logit.storage.repositories import links


def run_report(parser, args, settings, cutoff=None):
    if getattr(args, "summary", False) and args.details:
        parser.error("Choose --summary or --details")
    syncing = args.command == "sync"
    if syncing:
        if not settings.persistence:
            raise ValueError("Sync disabled. Use logit config --persistence to allow sync.")
        if args.days is None and not args.date:
            args.days = 10
        mode = "full" if args.full else "sync"
    else:
        mode = "offline" if args.offline else "auto" if settings.persistence else "live"
        if mode == "auto" and getattr(args, "refresh", False):
            mode = "refresh"
    if args.command == "last":
        if args.period in dates.WEEKDAYS:
            args.command = "last " + args.period
        elif args.period.isdecimal() and len(args.period) < 8 and int(args.period) > 0:
            args.days = int(args.period)
        else:
            parser.error("last requires a positive number of days or a weekday")
    if args.command == "ui":
        if not interactive.enabled():
            parser.error("logit ui requires an interactive terminal. Use logit last N for redirected output.")
        if args.days <= 0:
            parser.error("Choose a positive number of days")
    elif not syncing and (args.edit or args.copy) and args.format in ("rich", "json"):
        parser.error("--edit and --copy require Markdown, Slack or text")
    try:
        zone = config.timezone(args.tz or settings.zone)
        today = datetime.now(zone).date()
        window, selected = dates.select(
            args.command, today, zone,
            days=getattr(args, "days", None), on=getattr(args, "date", None), workdays=settings.weekdays,
        )
        if args.command == "report":
            if args.end < args.start:
                parser.error("--to must be on or after --from")
            window = DateRange(args.start, args.end, zone)
        if syncing and cutoff and window.first < cutoff:
            if window.last < cutoff:
                parser.error("Requested date is outside the configured retention period")
            print(f"Retention limits sync to {cutoff} onwards.", file=sys.stderr)
            window = DateRange(cutoff, window.last, window.zone)
        window.end  # Validate that the exclusive boundary is representable.
    except (OSError, ZoneInfoNotFoundError, ValueError, OverflowError) as exc:
        parser.error(f"Invalid date range or timezone (try --tz UTC): {exc}")
    path = (args.path or settings.path).expanduser().resolve()
    try:
        sources = registry.names(args.sources) if args.sources is not None else settings.sources
    except ValueError as exc:
        parser.error(str(exc))
    query = Query(window, path, frozenset(s.casefold() for s in (args.email or settings.emails)), settings.providers, cutoff)
    warnings = {}
    if not sources and mode == "offline":
        saved = history.available(query)
        sources = [name for name in registry.REGISTRY if name in saved]
        if registry.REGISTRY["local"](query).configured():
            sources.append("local")
        if not sources:
            print("No saved history for these settings. Run logit sync first.", file=sys.stderr)
            return 1
    if not sources:
        sources, warnings = asyncio.run(sync.discover(query))
        for name, warning in warnings.items():
            print(f"Skipped account check: {name}: {warning}", file=sys.stderr)
    if mode != "offline" and "git" in sources and not path.is_dir():
        parser.error(f"Not a directory: {path}")
    if sys.stderr.isatty() and len(sources) > 1:
        from rich.console import Console
        with Console(stderr=True).status("Fetching " + ", ".join(sources)):
            results = asyncio.run(sync.run(sources, query, mode=mode))
    else:
        results = asyncio.run(sync.run(sources, query, mode=mode))
    for source, result in results.items():
        for error in result.errors:
            print(f"{source}: {error}", file=sys.stderr)
    status = 3 if any(r.errors for r in results.values()) else 0
    if all(r.errors and not r.items for r in results.values()):
        status = 1
    if syncing:
        if warnings and not status:
            status = 3
        show_sync(results)
        return status
    report = build(window, results, {**settings.providers.get("associations", {}), **links()})
    report["sync"] = {name: {"cached_days": r.cached_days, "fetched_days": r.fetched_days,
                              "oldest_sync": r.oldest_sync, "last_sync": r.last_sync} for name, r in results.items() if r.oldest_sync}
    if args.command == "ui":
        from logit.cli.timeline import browse
        browse(report, args.rich)
        return status
    if args.format != "json":
        for name, r in results.items():
            if r.cached_days:
                print(f"{name}: {r.cached_days} saved day(s), last sync {r.last_sync}, oldest {r.oldest_sync}", file=sys.stderr)
    if args.command == "work":
        for day, rows in report["days"].items():
            report["days"][day] = [row for row in rows if row["work_item"].casefold() == args.key.casefold()]
    if selected:
        report["days"] = {k: v for k, v in report["days"].items() if k in selected}
    if args.command == "standup" and (args.summary or (selected and not args.details)):
        report["standup"] = generate(report, today.isoformat(), previous_pair=bool(selected))
    periods = {"week": "This week", "month": "This month", "report": "Report"}
    if args.command in periods and not (args.details or args.show_empty):
        report["standup"] = generate(report, today.isoformat(), period=periods[args.command])
    if not display(args, settings, report, selected):
        return 1
    return status


def display(args, settings, report, selected):
    fmt = args.format or ("markdown" if args.edit or args.copy else "rich" if sys.stdout.isatty() else "text")
    if fmt != "json" and not args.show_empty and not selected:
        active = {k: v for k, v in report["days"].items() if v}
        if active:
            report["days"] = active
        elif len(report["days"]) > 1:
            first, last = next(iter(report["days"])), next(reversed(report["days"]))
            report["days"] = {f"{first} – {last}": []}
    if fmt == "rich":
        compact = settings.compact if args.compact is None else args.compact
        if "standup" in report:
            brief.show(report, compact)
            if args.command == "standup" and not args.format and not args.no_input and interactive.enabled():
                interactive.actions(report, compact)
        else:
            terminal.show(report, compact, details=args.details)
    else:
        output = render(report, fmt)
        try:
            if args.edit:
                output = terminal.edit(output)
            if args.copy and output:
                terminal.copy(output)
                print("Copied report to clipboard", file=sys.stderr)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            print(f"Export failed: {exc}", file=sys.stderr)
            return False
        print(output)
    return True
