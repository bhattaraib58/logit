"""Resolve per-user paths without creating files on import."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

from logit import profiles


def home():
    """Resolve the user root, honoring an explicit LOGIT_HOME."""
    return Path(os.environ["LOGIT_HOME"]).expanduser() if os.getenv("LOGIT_HOME") else Path.home() / ".config/logit"


def config():
    """Select the profile's settings file relative to the configuration override."""
    path = Path(os.getenv("LOGIT_CONFIG") or home() / "config.toml").expanduser()
    return path.parent / "profiles" / f"{profiles.name()}.toml" if profiles.name() else path


def database():
    """Resolve the active database, retaining the legacy layout for explicit overrides."""
    if os.getenv("LOGIT_DATABASE"):
        path = Path(os.environ["LOGIT_DATABASE"]).expanduser()
        return path.parent / "profiles" / profiles.name() / path.name if profiles.name() else path
    directory = home() / "data"
    return directory / "profiles" / f"{profiles.name()}.db" if profiles.name() else directory / "logit.db"


def secrets():
    """Return the profile-specific path used only by the plaintext backend."""
    directory = home() / "credentials"
    if profiles.name():
        directory = directory / "profiles" / profiles.name()
    return directory / "secrets.toml"


def client(source):
    """Locate shared OAuth application registration data for a calendar source."""
    return home() / "credentials" / f"{source}.json"


def _import(old, target, *, sqlite=False):
    """Stage a consistent copy and link it into place only if the destination is absent."""
    if target.exists() or not old.is_file():
        return
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete_on_close=False) as staged:
        if sqlite:
            staged.close()
            with (
                closing(sqlite3.connect(old.resolve().as_uri() + "?mode=ro", uri=True)) as src,
                closing(sqlite3.connect(staged.name)) as dst,
            ):
                src.backup(dst)
        else:
            staged.write(old.read_bytes())
            staged.close()
        try:
            os.link(staged.name, target)
        except FileExistsError:
            pass  # Another invocation finished the import first.


def migrate():
    """Only import legacy user files into the default home. Leave originals intact."""
    if os.getenv("LOGIT_HOME"):
        return
    if not os.getenv("LOGIT_DATABASE"):
        legacy = Path.home() / ".local/share/logit"
        if profiles.name():
            legacy = legacy / "profiles" / profiles.name()
        _import(legacy / "logit.db", database(), sqlite=True)
    for source in ("google", "outlook"):
        _import(home() / f"{source}-credentials.json", client(source))
