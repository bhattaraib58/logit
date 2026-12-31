"""Resolve per-user paths without creating files on import."""

import os
from pathlib import Path

from logit import profiles


def home():
    """Resolve the user root, honoring an explicit LOGIT_HOME."""
    return Path(os.environ["LOGIT_HOME"]).expanduser() if os.getenv("LOGIT_HOME") else Path.home() / ".config/logit"


def config():
    """Select the profile's settings file relative to the configuration override."""
    path = Path(os.getenv("LOGIT_CONFIG") or home() / "config.toml").expanduser()
    return path.parent / "profiles" / f"{profiles.name()}.toml" if profiles.name() else path


def database():
    """Resolve the active database, honoring an explicit LOGIT_DATABASE."""
    if os.getenv("LOGIT_DATABASE"):
        path = Path(os.environ["LOGIT_DATABASE"]).expanduser()
        return path.parent / "profiles" / profiles.name() / path.name if profiles.name() else path
    directory = home() / "data"
    return directory / "profiles" / f"{profiles.name()}.db" if profiles.name() else directory / "logit.db"
