"""Coordinate report collection, filtering and export for the command line."""
import argparse
import asyncio
import subprocess
import sys
from contextlib import nullcontext
from datetime import date, datetime, tzinfo
from zoneinfo import ZoneInfoNotFoundError

from rich.console import Console

from logit import config
from logit.cli import interactive
from logit.cli.sync import show_sync
from logit.domain import DateRange, SyncResult, dates
from logit.providers import registry
from logit.providers.base import Query
from logit.renderers import brief, render, terminal
from logit.services import history, sync
from logit.services.brief import generate
from logit.services.standup import build
from logit.storage.repositories import links

PERIOD_LABELS = {"week": "This week", "month": "This month", "report": "Report"}


def _validate(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Catch incompatible output choices before starting a provider request."""
    if getattr(args, "summary", False) and args.details:
        parser.error("Choose --summary or --details")
    if args.command == "ui":
        if not interactive.enabled():
            parser.error("logit ui requires an interactive terminal. Use logit last N for redirected output.")
        if args.days <= 0:
            parser.error("Choose a positive number of days")
    elif args.command != "sync" and (args.edit or args.copy) and args.format in ("rich", "json"):
        parser.error("--edit and --copy require Markdown, Slack or text")


def _mode(args: argparse.Namespace, settings: config.Settings) -> str:
    """Respect offline access even when new persistent writes are disabled."""
    if args.command == "sync":
        if not settings.persistence:
            raise ValueError("Sync disabled. Use logit config --persistence to allow sync.")
        return "full" if args.full else "sync"
    if args.offline:
        return "offline"
    if not settings.persistence:
        return "live"
    return "refresh" if getattr(args, "refresh", False) else "auto"


def _period(args: argparse.Namespace, today: date, zone: tzinfo, workdays: tuple[int, ...],
            cutoff: date | None) -> tuple[DateRange, set[str] | None]:
    """Resolve the fetch window separately from the dates shown in a workday pair."""
    command = args.command
    days = getattr(args, "days", None)
    on = getattr(args, "date", None)
    if command == "report":
        if args.end < args.start:
            raise ValueError("--to must be on or after --from")
        return DateRange(args.start, args.end, zone), None
    if command == "last":
        if args.period in dates.WEEKDAYS:
            command = "last " + args.period
        elif args.period.isdecimal() and len(args.period) < 8 and int(args.period) > 0:
            days = int(args.period)
        else:
            raise ValueError("last requires a positive number of days or a weekday")
    if command == "sync" and days is None and not on:
        days = 10
    window, selected = dates.select(command, today, zone, days=days, on=on, workdays=workdays)
    if command == "sync" and cutoff and window.first < cutoff:
        if window.last < cutoff:
            raise ValueError("Requested date is outside the configured retention period")
        print(f"Retention limits sync to {cutoff} onwards.", file=sys.stderr)
        window = DateRange(cutoff, window.last, window.zone)
    return window, selected


def _query(parser, args, settings: config.Settings, cutoff: date | None) -> tuple[Query, date, set[str] | None]:
    """Combine command overrides with the active profile, taking one reading of today."""
    try:
        zone = config.timezone(args.tz or settings.zone)
        today = datetime.now(zone).date()
        window, selected = _period(args, today, zone, settings.weekdays, cutoff)
        window.end  # Validate the exclusive boundary before contacting any provider.
    except (OSError, ZoneInfoNotFoundError, ValueError, OverflowError) as exc:
        parser.error(f"Invalid date range or timezone (try --tz UTC): {exc}")
    path = (args.path or settings.path).expanduser().resolve()
    aliases = frozenset(email.casefold() for email in (args.email or settings.emails))
    return Query(window, path, aliases, settings.providers, cutoff), today, selected


def _sources(parser, args, settings, query: Query, mode: str):
    """Prefer explicit sources and keep offline discovery independent of account access."""
    try:
        requested = registry.names(args.sources) if args.sources is not None else settings.sources
    except ValueError as exc:
        parser.error(str(exc))
    if requested:
        return requested, {}
    if mode != "offline":
        return asyncio.run(sync.discover(query))
    saved = history.available(query)
    sources = [name for name in registry.REGISTRY if name in saved]
    if asyncio.run(registry.REGISTRY["local"](query).is_configured()):
        sources.append("local")
    return sources, {}


def _collect(sources, query: Query, mode: str):
    """Keep progress and errors on stderr so stdout remains suitable for piping."""
    progress = nullcontext()
    if sys.stderr.isatty() and len(sources) > 1:
        progress = Console(stderr=True).status("Fetching " + ", ".join(sources))
    with progress:
        results = asyncio.run(sync.run(sources, query, mode=mode))
    for source, result in results.items():
        for error in result.errors:
            print(f"{source}: {error}", file=sys.stderr)
    return results


def _exit_status(results: dict[str, SyncResult]) -> int:
    """Distinguish total failure (1) from useful partial results (3)."""
    if all(result.errors and not result.items for result in results.values()):
        return 1
    return 3 if any(result.errors for result in results.values()) else 0


def _prepare(args, report, selected, today: date) -> None:
    """Filter after correlation so a related change on a different day can supply context."""
    if args.command == "work":
        for day, rows in report["days"].items():
            report["days"][day] = [row for row in rows if row["work_item"].casefold() == args.key.casefold()]
    if selected:
        report["days"] = {k: v for k, v in report["days"].items() if k in selected}
    if args.command == "standup" and (args.summary or (selected and not args.details)):
        report["standup"] = generate(report, today.isoformat(), previous_pair=bool(selected))
    if args.command in PERIOD_LABELS and not (args.details or args.show_empty):
        report["standup"] = generate(report, today.isoformat(), period=PERIOD_LABELS[args.command])


def _show_report(args, settings, query, results, today, selected) -> bool:
    """Attach sync metadata and render a timeline, a standup or a period summary."""
    associations = {**settings.providers.get("associations", {}), **links()}
    report = build(query.window, results, associations)
    report["sync"] = {
        name: {
            "cached_days": result.cached_days,
            "fetched_days": result.fetched_days,
            "oldest_sync": result.oldest_sync,
            "last_sync": result.last_sync,
        }
        for name, result in results.items() if result.oldest_sync
    }
    if args.command == "ui":
        from logit.cli.timeline import browse
        browse(report, args.rich)
        return True
    if args.format != "json":
        for name, info in report["sync"].items():
            if info["cached_days"]:
                print(f"{name}: {info['cached_days']} saved day(s), last sync {info['last_sync']}, "
                      f"oldest {info['oldest_sync']}", file=sys.stderr)
    _prepare(args, report, selected, today)
    return display(args, settings, report, selected)


def run_report(parser: argparse.ArgumentParser, args: argparse.Namespace,
               settings: config.Settings, cutoff: date | None = None) -> int:
    """Resolve a single request, collect all sources and return the command exit status."""
    _validate(parser, args)
    mode = _mode(args, settings)
    query, today, selected = _query(parser, args, settings, cutoff)
    sources, warnings = _sources(parser, args, settings, query, mode)
    for name, warning in warnings.items():
        print(f"Skipped account check: {name}: {warning}", file=sys.stderr)
    if not sources:
        print("No saved history for these settings. Run logit sync first.", file=sys.stderr)
        return 1
    if mode != "offline" and "git" in sources and not query.path.is_dir():
        parser.error(f"Not a directory: {query.path}")

    results = _collect(sources, query, mode)
    status = _exit_status(results)
    if args.command == "sync":
        show_sync(results)
        return status or (3 if warnings else 0)
    if not _show_report(args, settings, query, results, today, selected):
        return 1
    return status


def display(args, settings, report, selected) -> bool:
    """Select a terminal or export format, always retaining empty dates in JSON."""
    fmt = args.format
    if not fmt:
        fmt = "rich" if sys.stdout.isatty() else "text"
        if args.edit or args.copy:
            fmt = "markdown"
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
