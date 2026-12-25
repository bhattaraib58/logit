from datetime import date, datetime

from logit.config import timezone
from logit.domain import ActivityType
from logit.storage import repositories


KINDS = {"add": ActivityType.NOTE, "block": ActivityType.BLOCKER, "plan": ActivityType.PLAN}
COMMANDS = {*KINDS, "link", "unlink", "edit", "remove"}


def register(commands):
    """Register note, plan, blocker and manual association commands."""
    for command, label in KINDS.items():
        cmd = commands.add_parser(command, help=f"Save a local {label}")
        cmd.add_argument("message", help="Text to record")
        cmd.add_argument("--ticket", help="Associate with a ticket, e.g. PAY-42")
        cmd.add_argument("--date", type=date.fromisoformat, help="Date to record (YYYY-MM-DD)")
        cmd.add_argument("--tz", help="IANA time zone")
    for action in ("edit", "remove"):
        entry_parser = commands.add_parser(action, help=f"{action.title()} one local entry by its full ID")
        entry_parser.add_argument("identity", metavar="local:ID")
        if action == "edit":
            entry_parser.add_argument("message")
    for action in ("link", "unlink"):
        cmd = commands.add_parser(action, help=f"{action.title()} an activity and a work item")
        cmd.add_argument("identity", metavar="SOURCE:ID")
        if action == "link":
            cmd.add_argument("ticket")


def handle(args, settings):
    """Apply one local change using the profile time zone for backdated entries."""
    target = getattr(args, "ticket", None)
    if target is not None and not target.strip():
        raise ValueError("Enter a work item key")
    if args.command in ("link", "unlink"):
        repositories.link(args.identity, target)
        return 0
    if args.command in ("edit", "remove"):
        repositories.revise(args.identity, getattr(args, "message", None))
        return 0
    kind = KINDS[args.command]
    zone = timezone(args.tz or settings.zone)
    now = datetime.now(zone)
    at = datetime.combine(args.date, now.time(), zone) if args.date else now
    identity = repositories.add(kind, args.message, at, target)
    print(f"Saved {kind.value} {identity}")
    return 0
