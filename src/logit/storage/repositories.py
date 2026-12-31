import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from logit.domain import Activity, ActivityType
from logit.storage.database import connect, location


def add(kind, title, at, target=None):
    """Save an entry and optional ticket association atomically, returning its public ID."""
    if not title.strip():
        raise ValueError("Enter a nonempty description")
    identity = uuid4().hex
    with connect() as db:
        db.execute(
            "INSERT INTO entries(id, at, kind, title) VALUES (?,?,?,?)",
            (identity, at.astimezone(UTC).isoformat(), kind.value, title.strip()),
        )
        if target:
            db.execute("INSERT INTO associations VALUES (?,?)", ("local:" + identity, target))
    return "local:" + identity


def link(identity, target):
    """Assign a primary work item or delete the override when target is None."""
    if ":" not in identity or identity.startswith("local:"):
        suffix = "/closed" if identity.endswith("/closed") else ""
        identity = resolve(identity.removesuffix(suffix)) + suffix
    if not all(identity.partition(":")[::2]):
        raise ValueError("Use a source:id from the JSON report")
    if identity.startswith("jira:"):
        raise ValueError("A Jira transition always belongs to its original ticket")
    with connect() as db:
        if target is None:
            db.execute("DELETE FROM associations WHERE identity=?", (identity,))
        else:
            db.execute("INSERT OR REPLACE INTO associations VALUES (?,?)", (identity, target))


def links():
    """Load manual overrides without creating a database on first use."""
    if not location().exists():
        return {}
    with connect() as db:
        return dict(db.execute("SELECT identity, target FROM associations"))


def activities(window):
    """Read local entries by UTC timestamp, excluding the next day's midnight."""
    if not location().exists():
        return []
    with connect() as db:
        rows = db.execute(
            "SELECT id, at, kind, title FROM entries WHERE at >= ? AND at < ? ORDER BY at, id",
            (window.start.isoformat(), window.end.isoformat()),
        )
        items = [
            Activity("local", key, datetime.fromisoformat(at), title, kind=ActivityType(kind))
            for key, at, kind, title in rows
        ]
        # Closing an entry adds a dated outcome without moving the original activity.
        closed = db.execute(
            """SELECT e.id, closed_at, kind, title, target FROM entries e
               LEFT JOIN associations ON identity = 'local:' || e.id
               WHERE closed_at >= ? AND closed_at < ?""",
            (window.start.isoformat(), window.end.isoformat()),
        )
        for key, at, kind, title, target in closed:
            label = "Completed" if kind == ActivityType.PLAN else "Unblocked"
            items.append(
                Activity(
                    "local",
                    key + "/closed",
                    datetime.fromisoformat(at),
                    f"{label} · {title}",
                    kind=ActivityType.NOTE,
                    association=target or "",
                )
            )
        return items


def revise(identity, message):
    """Edit a local entry or delete it and its manual link when message is None."""
    if not identity.startswith("local:") or not location().exists():
        raise ValueError("Use a full local:ID from a local entry")
    if message is not None and not message.strip():
        raise ValueError("Enter a nonempty description")
    with connect() as db:
        key = identity.removeprefix("local:")
        if message is None:
            changed = db.execute("DELETE FROM entries WHERE id=?", (key,))
            db.execute("DELETE FROM associations WHERE identity=?", (identity,))
        else:
            changed = db.execute("UPDATE entries SET title=? WHERE id=?", (message.strip(), key))
        if not changed.rowcount:
            raise ValueError("Local entry not found")


def resolve(identity: str) -> str:
    """Accept only unique hexadecimal prefixes, optionally prefixed by local:."""
    prefix = identity.removeprefix("local:").lower()
    if len(prefix) < 4 or any(char not in "0123456789abcdef" for char in prefix):
        raise ValueError("Use a local ID or at least four hexadecimal characters")
    if not location().exists():
        raise ValueError("Local entry not found")
    with connect() as db:
        matches = db.execute("SELECT id FROM entries WHERE id LIKE ? LIMIT 2", (prefix + "%",)).fetchall()
    if not matches:
        raise ValueError("Local entry not found")
    if len(matches) > 1:
        raise ValueError("Ambiguous ID. Use a longer prefix")
    return "local:" + matches[0][0]


def finish(identity: str, kind: ActivityType) -> None:
    """Close a matching open entry once, leaving future entries untouched."""
    if kind not in (ActivityType.PLAN, ActivityType.BLOCKER):
        raise ValueError("Only plans and blockers can be closed")
    now = datetime.now(UTC).isoformat()
    with connect() as db:
        changed = db.execute(
            "UPDATE entries SET closed_at=? WHERE id=? AND kind=? AND at<=? AND closed_at IS NULL",
            (now, identity.removeprefix("local:"), kind, now),
        )
        if not changed.rowcount:
            raise ValueError(f"Expected an open {kind.value} dated no later than now")


def pending(zone, associations):
    """List unresolved plans and blockers across the entire active profile."""
    if not location().exists():
        return []
    with connect() as db:
        rows = db.execute(
            """SELECT id, at, kind, title FROM entries WHERE kind IN ('plan','blocker')
               AND closed_at IS NULL AND at <= ? ORDER BY at, id""",
            (datetime.now(UTC).isoformat(),),
        )
        return [
            dict(
                identity="local:" + key,
                kind=kind,
                title=title,
                work_item=associations.get("local:" + key, ""),
                at=datetime.fromisoformat(at).astimezone(zone).isoformat(),
            )
            for key, at, kind, title in rows
        ]


def entries():
    """List manual entries newest first, including their current status and link."""
    if not location().exists():
        return []
    with connect() as db:
        db.row_factory = sqlite3.Row
        return db.execute(
            """SELECT id, at, kind, title, closed_at, target FROM entries
               LEFT JOIN associations ON identity = 'local:' || id ORDER BY at DESC, id"""
        ).fetchall()
