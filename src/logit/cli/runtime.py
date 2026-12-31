"""Initialize profile storage only after Typer has validated the selected command."""

from datetime import date, datetime, timedelta

from logit import config
from logit.storage import snapshots


def load() -> config.Settings:
    """Load preferences for the selected profile."""
    return config.load()


def prune(settings: config.Settings) -> date | None:
    """Expire synced activity and return the oldest date a refresh may persist."""
    if not settings.retention_days:
        return None
    today = datetime.now(config.timezone(settings.zone)).date()
    cutoff = today - timedelta(days=settings.retention_days - 1)
    snapshots.prune(cutoff)
    return cutoff
