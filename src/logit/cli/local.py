from datetime import date, datetime

from logit.config import timezone
from logit.domain import ActivityType
from logit.storage import repositories


def register(commands):
    for command, label in (("add", "note"), ("block", "blocker")):
        cmd = commands.add_parser(command, help=f"Save a local {label}")
        cmd.add_argument("message")
        cmd.add_argument("--ticket")
        cmd.add_argument("--date", type=date.fromisoformat)
        cmd.add_argument("--tz")
    for action in ("link", "unlink"):
        cmd = commands.add_parser(action, help=f"{action.title()} an activity and a work item")
        cmd.add_argument("identity", metavar="SOURCE:ID")
        if action == "link":
            cmd.add_argument("ticket")


def handle(args, settings):
    target = getattr(args, "ticket", None)
    if target is not None and not target.strip():
        raise ValueError("Enter a work item key")
    if args.command in ("link", "unlink"):
        repositories.link(args.identity, target)
        return 0
    kind = ActivityType.NOTE if args.command == "add" else ActivityType.BLOCKER
    zone = timezone(args.tz or settings.zone)
    now = datetime.now(zone)
    at = datetime.combine(args.date, now.time(), zone) if args.date else now
    identity = repositories.add(kind, args.message, at, target)
    print(f"Saved {kind.value} {identity}")
    return 0
