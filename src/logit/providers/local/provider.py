from logit.domain import SyncResult
from logit.providers.base import BlockingProvider
from logit.storage import database, repositories


class LocalProvider(BlockingProvider):
    name = "local"

    def configured(self):
        if not database.location().is_file():
            return False
        with database.connect() as db:
            return bool(db.execute("SELECT 1 FROM entries LIMIT 1").fetchone())

    def read(self, window):
        return SyncResult(items=repositories.activities(window))
