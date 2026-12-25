import asyncio
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfoNotFoundError

from logit import config
from logit.domain import dates
from logit.providers import registry
from logit.providers.base import Query
from logit.renderers import render, terminal
from logit.services import sync
from logit.services.standup import build
from logit.storage.repositories import links


def run_report(parser, args, settings):
    if args.command == "last":
        if args.period in dates.WEEKDAYS:
            args.command = "last " + args.period
        elif args.period.isdecimal() and len(args.period) < 8 and int(args.period) > 0:
            args.days = int(args.period)
        else:
            parser.error("last requires a positive number of days or a weekday")
    if (args.edit or args.copy) and args.format in ("rich", "json"):
        parser.error("--edit and --copy require Markdown, Slack or text")
    try:
        zone = config.timezone(args.tz or settings.zone)
        window, selected = dates.select(
            args.command, datetime.now(zone).date(), zone,
            days=getattr(args, "days", None), on=getattr(args, "date", None), workdays=settings.weekdays,
        )
        window.end  # Validate that the exclusive boundary is representable.
    except (OSError, ZoneInfoNotFoundError, ValueError, OverflowError) as exc:
        parser.error(f"Invalid date range or timezone (try --tz UTC): {exc}")
    path = (args.path or settings.path).expanduser().resolve()
    try:
        sources = registry.names(args.sources) if args.sources is not None else settings.sources
    except ValueError as exc:
        parser.error(str(exc))
    query = Query(window, path, frozenset(s.casefold() for s in args.email), settings.providers)
    if not sources:
        sources, warnings = asyncio.run(sync.discover(query))
        for name, warning in warnings.items():
            print(f"Skipped account check: {name}: {warning}", file=sys.stderr)
    if "git" in sources and not path.is_dir():
        parser.error(f"Not a directory: {path}")
    if sys.stderr.isatty() and len(sources) > 1:
        from rich.console import Console
        with Console(stderr=True).status("Fetching " + ", ".join(sources)):
            results = asyncio.run(sync.run(sources, query))
    else:
        results = asyncio.run(sync.run(sources, query))
    for source, result in results.items():
        for error in result.errors:
            print(f"{source}: {error}", file=sys.stderr)
    report = build(window, results, {**settings.providers.get("associations", {}), **links()})
    if args.command == "work":
        for day, rows in report["days"].items():
            report["days"][day] = [row for row in rows if row["work_item"].casefold() == args.key.casefold()]
    if selected:
        report["days"] = {k: v for k, v in report["days"].items() if k in selected}
    if not display(args, settings, report, selected):
        return 1
    if all(r.errors and not r.items for r in results.values()):
        return 1
    return 3 if any(r.errors for r in results.values()) else 0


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
        terminal.show(report, settings.compact if args.compact is None else args.compact)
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
