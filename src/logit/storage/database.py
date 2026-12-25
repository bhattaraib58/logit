"""Open a private local store lazily. Only writes initialize the store."""
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from logit import profiles
from logit.storage.migrations import MIGRATIONS


def location():
    path = Path(os.getenv("LOGIT_DATABASE", "~/.local/share/logit/logit.db")).expanduser()
    return path.parent / "profiles" / profiles.name() / path.name if profiles.name() else path


@contextmanager
def connect():
    path = location()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path, autocommit=False)) as db:
        with db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > len(MIGRATIONS):
                raise sqlite3.DatabaseError("Upgrade Logit to read this database")
            for index in range(version, len(MIGRATIONS)):
                for statement in MIGRATIONS[index]:
                    db.execute(statement)
                db.execute(f"PRAGMA user_version = {index + 1}")
            yield db
