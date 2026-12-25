from datetime import UTC, datetime
from uuid import uuid4

from logit.domain import Activity, ActivityType
from logit.storage.database import connect, location


def add(kind, title, at, target=None):
    if not title.strip():
        raise ValueError("Enter a nonempty description")
    identity = uuid4().hex
    with connect() as db:
        db.execute("INSERT INTO entries VALUES (?,?,?,?)",
                   (identity, at.astimezone(UTC).isoformat(), kind.value, title.strip()))
        if target:
            db.execute("INSERT INTO associations VALUES (?,?)", ("local:" + identity, target))
    return "local:" + identity


def link(identity, target):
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
    if not location().exists():
        return {}
    with connect() as db:
        return dict(db.execute("SELECT identity, target FROM associations"))


def activities(window):
    if not location().exists():
        return []
    with connect() as db:
        rows = db.execute("SELECT id, at, kind, title FROM entries WHERE at >= ? AND at < ? ORDER BY at, id",
                          (window.start.isoformat(), window.end.isoformat()))
        return [Activity("local", key, datetime.fromisoformat(at), title, kind=ActivityType(kind))
                for key, at, kind, title in rows]


def revise(identity, message):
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
