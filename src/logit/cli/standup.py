"""Coordinate report collection, filtering and export for the command line."""

import asyncio
import subprocess
import sys
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import Annotated
from zoneinfo import ZoneInfoNotFoundError

import click
import typer
from rich.console import Console

from logit import config
from logit.cli import interactive, runtime
from logit.cli.arguments import Collection, Day, Days, Offline
from logit.cli.sync import Sync, show_sync
from logit.cli.timeline import Browse
from logit.domain import DateRange, SyncResult, dates
from logit.providers import registry
from logit.providers.base import Query
from logit.renderers import brief, render, terminal
from logit.services import history, sync
from logit.services.brief import generate
from logit.services.standup import build
from logit.storage.repositories import links, pending

PERIOD_LABELS = {"week": "This week", "month": "This month", "report": "Report"}


@dataclass(kw_only=True)
class Report(Collection):
    """Display activity with optional filtering and export."""

    offline: Offline = False
    refresh: Annotated[bool, typer.Option("--refresh", help="Refresh previously synced sources")] = False
    format: Annotated[
        str | None,
        typer.Option(
            "-f",
            "--format",
            metavar="FORMAT",
            help="text, rich, markdown, slack or json",
            click_type=click.Choice(["text", "rich", "markdown", "slack", "json"]),
        ),
    ] = None
    compact: Annotated[bool | None, typer.Option("--compact/--no-compact", help="Reduce spacing and hide counts")] = (
        None
    )
    show_empty: Annotated[bool, typer.Option("--show-empty", help="Include inactive days")] = False
    copy: Annotated[bool, typer.Option("--copy", help="Copy to clipboard")] = False
    edit: Annotated[bool, typer.Option("--edit", help="Edit before printing or copying")] = False
    details: Annotated[bool, typer.Option("--details", help="Show the full timeline")] = False


@dataclass(kw_only=True)
class Daily(Report):
    """Show today or an explicitly selected date window."""

    days: Days = None
    date: Day = None


@dataclass(kw_only=True)
class Standup(Daily):
    """Summarize the previous working day and today."""

    no_input: Annotated[bool, typer.Option("--no-input", help="Print without interactive actions")] = False
    summary: Annotated[bool, typer.Option("--summary", help="Summarize an explicit date range")] = False


@dataclass(kw_only=True)
class Work(Report):
    """Inspect a ticket across multiple dates."""

    key: str
    days: Days = 10


@dataclass(kw_only=True)
class CustomRange(Report):
    """Summarize a range including both endpoints."""

    start: Annotated[date, typer.Option("--from", parser=date.fromisoformat, metavar="DATE")]
    end: Annotated[date, typer.Option("--to", parser=date.fromisoformat, metavar="DATE")]


@dataclass(kw_only=True)
class Last(Report):
    """Select the last N days or the previous occurrence of a weekday."""

    period: Annotated[str, typer.Argument(parser=str.lower, metavar="N|WEEKDAY")]


def register(app: typer.Typer) -> None:
    """Share option sets by registering the same typed constructor for equivalent shortcuts."""
    for name in ("yesterday", "week", "month"):
        app.command(name)(Report)
    app.command("today")(Daily)
    app.command("standup")(Standup)
    app.command("work")(Work)
    app.command("report")(CustomRange)
    app.command("last")(Last)


type Request = Report | Browse | Sync


def _validate(args: Request) -> None:
    """Reject incompatible choices before starting any provider request."""
    if isinstance(args, (Daily, Sync)) and args.days is not None and args.date is not None:
        raise click.UsageError("Choose --days or --date")
    if isinstance(args, Report) and args.offline and args.refresh:
        raise click.UsageError("Choose --offline or --refresh")
    if isinstance(args, Standup) and args.summary and args.details:
        raise click.UsageError("Choose --summary or --details")
    if isinstance(args, Browse):
        if not interactive.enabled():
            raise click.UsageError("logit ui requires an interactive terminal. Use logit last N for redirected output.")
        if args.days <= 0:
            raise click.UsageError("Choose a positive number of days")
    elif isinstance(args, Report) and (args.edit or args.copy) and args.format in ("rich", "json"):
        raise click.UsageError("--edit and --copy require Markdown, Slack or text")


def _mode(args: Request, settings: config.Settings) -> str:
    """Respect offline access even when new persistent writes are disabled."""
    if isinstance(args, Sync):
        if not settings.persistence:
            raise ValueError("Sync disabled. Use logit config --persistence to allow sync.")
        return "full" if args.full else "sync"
    if args.offline:
        return "offline"
    if not settings.persistence:
        return "live"
    return "refresh" if getattr(args, "refresh", False) else "auto"


def _period(
    args: Request, today: date, zone: tzinfo, workdays: tuple[int, ...], cutoff: date | None
) -> tuple[DateRange, set[str] | None]:
    """Resolve the fetch window separately from the dates shown in a workday pair."""
    command = args.command
    days = getattr(args, "days", None)
    on = getattr(args, "date", None)
    if isinstance(args, CustomRange):
        if args.end < args.start:
            raise ValueError("--to must be on or after --from")
        return DateRange(args.start, args.end, zone), None
    if isinstance(args, Last):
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


def _query(args, settings: config.Settings, cutoff: date | None) -> tuple[Query, date, set[str] | None]:
    """Combine command overrides with the active profile, taking one reading of today."""
    try:
        zone = config.timezone(args.tz or settings.zone)
        today = datetime.now(zone).date()
        window, selected = _period(args, today, zone, settings.weekdays, cutoff)
        window.end  # Validate the exclusive boundary before contacting any provider.
    except (OSError, ZoneInfoNotFoundError, ValueError, OverflowError) as exc:
        raise click.UsageError(f"Invalid date range or timezone (try --tz UTC): {exc}")
    path = (args.path or settings.path).expanduser().resolve()
    aliases = frozenset(email.casefold() for email in (args.email or settings.emails))
    return Query(window, path, aliases, settings.providers, cutoff), today, selected


def _sources(args, settings, query: Query, mode: str):
    """Prefer explicit sources and keep offline discovery independent of account access."""
    try:
        requested = registry.names(args.sources) if args.sources is not None else settings.sources
    except ValueError as exc:
        raise click.UsageError(str(exc))
    if requested:
        return requested, {}
    if mode != "offline":
        return asyncio.run(sync.discover(query))
    saved, warnings = history.available(query)
    local, local_errors = asyncio.run(sync.discover(query, ["local"]))
    sources = [name for name in registry.REGISTRY if name in saved]
    return sources + local, {**warnings, **local_errors}


def _collect(sources, query: Query, mode: str, warnings: dict[str, str]):
    """Keep progress and errors on stderr so stdout remains suitable for piping."""
    progress = nullcontext()
    if sys.stderr.isatty() and len(sources) > 1:
        progress = Console(stderr=True).status("Fetching " + ", ".join(sources))
    with progress:
        results = asyncio.run(sync.run(sources, query, mode=mode))
    # Discovery failures count just like failed fetches in exports, summaries and exit codes.
    for name, warning in warnings.items():
        results[name] = SyncResult(errors=[f"Source check failed: {warning}"])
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
    if isinstance(args, Standup) and (args.summary or (selected and not args.details)):
        report["standup"] = generate(report, today.isoformat(), previous_pair=bool(selected))
    if args.command in PERIOD_LABELS and not (args.details or args.show_empty):
        report["standup"] = generate(report, today.isoformat(), period=PERIOD_LABELS[args.command])


def _show_report(args, settings, query, results, today, selected) -> bool:
    """Attach sync metadata and render a timeline, a standup or a period summary."""
    associations = {**settings.providers.get("associations", {}), **links()}
    report = build(query.window, results, associations)
    if isinstance(args, Standup) and selected and not args.details and report["complete"].get("local"):
        report["open"] = pending(query.window.zone, associations)
    report["sync"] = {
        name: {
            "cached_days": result.cached_days,
            "fetched_days": result.fetched_days,
            "oldest_sync": result.oldest_sync,
            "last_sync": result.last_sync,
        }
        for name, result in results.items()
        if result.oldest_sync
    }
    if args.command == "ui":
        from logit.cli.timeline import browse

        browse(report, args.rich)
        return True
    _prepare(args, report, selected, today)
    return display(args, settings, report, selected)


def run_report(args: Request) -> int:
    """Resolve a single request, collect all sources and return the command exit status."""
    _validate(args)
    settings = runtime.load()
    cutoff = runtime.prune(settings)
    mode = _mode(args, settings)
    query, today, selected = _query(args, settings, cutoff)
    sources, warnings = _sources(args, settings, query, mode)
    if not sources and not warnings:
        print("No saved history for these settings. Run logit sync first.", file=sys.stderr)
        return 1
    results = _collect(sources, query, mode, warnings)
    if args.verbose:
        for name, result in results.items():
            timing = f"{result.elapsed:.3f}s" if result.elapsed is not None else "skipped"
            info = f"{name} · {timing} · {len(result.items)} activities · {mode}"
            if result.last_sync:
                info += (
                    f" · {result.cached_days} cached days · {result.fetched_days} refreshed"
                    f" · last sync {result.last_sync} · oldest {result.oldest_sync}"
                )
            print(info, file=sys.stderr)
    status = _exit_status(results)
    if isinstance(args, Sync):
        show_sync(results)
        return status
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
