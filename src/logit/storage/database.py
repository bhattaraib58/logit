"""Open a private local store lazily. Only writes initialize the store."""

import sqlite3
from contextlib import closing, contextmanager

from logit.paths import database as location

SCHEMA_VERSION = 3
SCHEMA = """
CREATE TABLE entries (
    id TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    closed_at TEXT
);
CREATE INDEX entries_at ON entries(at);
CREATE INDEX entries_closed ON entries(closed_at);

CREATE TABLE associations (
    identity TEXT PRIMARY KEY,
    target TEXT NOT NULL
);

CREATE TABLE snapshots (
    source TEXT NOT NULL,
    scope TEXT NOT NULL,
    day TEXT NOT NULL,
    synced INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(source, scope, day)
);
"""


@contextmanager
def connect():
    """Initialize the schema on first use and reject incompatible databases."""
    path = location()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path, autocommit=False)) as db:
        with db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript(SCHEMA)
                db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif version != SCHEMA_VERSION:
                raise sqlite3.DatabaseError(f"Unsupported Logit database version {version} at {path}")
            yield db
