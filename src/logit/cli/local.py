from datetime import date, datetime

from logit.config import timezone
from logit.domain import ActivityType
from logit.storage import repositories


KINDS = {"add": ActivityType.NOTE, "block": ActivityType.BLOCKER, "plan": ActivityType.PLAN}
COMMANDS = {*KINDS, "link", "unlink", "edit", "remove"}


def register(commands):
    for command, label in KINDS.items():
        cmd = commands.add_parser(command, help=f"Save a local {label}")
        cmd.add_argument("message")
        cmd.add_argument("--ticket")
        cmd.add_argument("--date", type=date.fromisoformat)
        cmd.add_argument("--tz")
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
