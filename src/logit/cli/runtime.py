"""Initialize profile storage only after Typer has validated the selected command."""

from datetime import date, datetime, timedelta

from logit import config, paths
from logit.auth import credentials
from logit.config.settings import save_backend
from logit.storage import snapshots


def load(*, backend: str | None = None) -> config.Settings:
    """Load preferences and bind credentials, leaving help and config recovery independent of disk."""
    paths.migrate()
    if backend:
        save_backend(backend)
    settings = config.load()
    credentials.configure(settings.providers.get("auth", {}))
    return settings


def prune(settings: config.Settings) -> date | None:
    """Expire synced activity and return the oldest date a refresh may persist."""
    if not settings.retention_days:
        return None
    today = datetime.now(config.timezone(settings.zone)).date()
    cutoff = today - timedelta(days=settings.retention_days - 1)
    snapshots.prune(cutoff)
    return cutoff
