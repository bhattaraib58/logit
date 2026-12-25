"""Successful daily snapshots, including empty dates, scoped to one source configuration."""
import hashlib
import json
import os
from dataclasses import fields
from datetime import date, datetime, timedelta

from logit.domain import Activity, ActivityType
from logit.storage.database import connect, location


def scope(name, query):
    zone = query.window.zone
    # A local ZoneInfo loaded from /etc/localtime has no IANA key.
    zone_id = getattr(zone, "key", None) or (str(zone) if str(zone) == "UTC" else os.path.realpath("/etc/localtime"))
    parts = [zone_id, query.settings.get(name, {})]
    if name == "git":
        parts.extend([str(query.path), sorted(query.aliases)])
    else:
        from logit.auth.credentials import backend
        if backend() in ("file", "env"):
            parts.append(backend())
        parts.append(os.getenv(f"LOGIT_{name.upper()}_TOKEN"))
        if name == "outlook":
            from logit.providers.outlook.ics import subscription
            parts.append(subscription(include_saved=False))
    # Never persist credentials, URL or raw configuration. Login/logout clears saved-account data.
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def dates(window):
    for offset in range((window.last - window.first).days + 1):
        yield window.first + timedelta(days=offset)


def encode(item):
    row = {field.name: getattr(item, field.name) for field in fields(item)}
    row["at"] = item.at.isoformat()
    if item.end:
        row["end"] = item.end.isoformat()
    if item.private:
        row["title"] = "Busy"
    return row


def decode(row):
    row["at"] = datetime.fromisoformat(row["at"])
    if row["end"]:
        row["end"] = datetime.fromisoformat(row["end"])
    row["kind"] = ActivityType(row["kind"])
    row["references"] = tuple(row["references"])
    return Activity(**row)


def load(name, key, window):
    if not location().is_file():
        return {}
    with connect() as db:
        rows = db.execute(
            "SELECT day, synced, payload FROM snapshots WHERE source=? AND scope=? AND day BETWEEN ? AND ?",
            (name, key, str(window.first), str(window.last)),
        )
        return {date.fromisoformat(day): (stamp, [decode(row) for row in json.loads(payload)])
                for day, stamp, payload in rows}


def store(name, key, window, items, stamp):
    buckets = {day: [] for day in dates(window)}
    for item in items:
        if item.at >= window.end or (item.end <= window.start if item.end else item.at < window.start):
            continue
        day = max(window.first, item.at.astimezone(window.zone).date())
        last = ((item.end - timedelta(microseconds=1)).astimezone(window.zone).date()
                if item.end else day)
        row = encode(item)
        while day <= min(last, window.last):
            buckets[day].append(row)
            day += timedelta(days=1)
    with connect() as db:
        db.executemany(
            """INSERT INTO snapshots VALUES (?,?,?,?,?)
               ON CONFLICT(source,scope,day) DO UPDATE SET synced=excluded.synced, payload=excluded.payload
               WHERE excluded.synced >= snapshots.synced""",
            [(name, key, str(day), stamp, json.dumps(rows)) for day, rows in buckets.items()],
        )


def inventory():
    if not location().is_file():
        return {}
    with connect() as db:
        return {(source, key): (count, stamp) for source, key, count, stamp in db.execute(
            "SELECT source,scope,count(*),max(synced) FROM snapshots GROUP BY source,scope")}


def clear(source=None):
    if not location().is_file():
        return 0
    with connect() as db:
        if source:
            return db.execute("DELETE FROM snapshots WHERE source=?", (source,)).rowcount
        return db.execute("DELETE FROM snapshots").rowcount


def prune(before):
    """Expire activity dates across source scopes, preserving manual entries and links."""
    if not location().is_file():
        return 0
    with connect() as db:
        return db.execute("DELETE FROM snapshots WHERE day < ?", (before.isoformat(),)).rowcount
