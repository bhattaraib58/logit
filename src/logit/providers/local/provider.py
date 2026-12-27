from logit.domain import SyncResult
from logit.providers.base import BlockingProvider
from logit.storage import database, repositories


class LocalProvider(BlockingProvider):
    """Read user-entered work from the active SQLite database."""

    name = "local"

    def configured(self):
        """Include local work in automatic reports only after the first entry is saved."""
        if not database.location().is_file():
            return False
        with database.connect() as db:
            return bool(db.execute("SELECT 1 FROM entries LIMIT 1").fetchone())

    def read(self, window):
        """Return notes, plans and blockers within the requested dates."""
        return SyncResult(items=repositories.activities(window))
