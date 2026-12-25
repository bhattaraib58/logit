from logit.services.history import timestamp
from logit.storage import snapshots


def cache(args):
    """Inspect or clear fetched snapshots without changing manual entries."""
    if args.action == "clear":
        count = snapshots.clear(args.source)
        print(f"Cleared {count} saved source-days. Local entries and links were preserved.")
        return 0
    found = False
    for (name, _), (days, stamp) in snapshots.inventory().items():
        if args.source and args.source != name:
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
        print(f"{name} · {state} · {len(result.items)} activities · "
              f"{result.fetched_days} fetched days · {result.cached_days} saved days"
              + (f" · last sync {result.last_sync}" if result.last_sync else ""))
