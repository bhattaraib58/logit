from logit.domain import SyncResult
from logit.providers.base import BlockingProvider
from logit.storage import database, repositories


class LocalProvider(BlockingProvider):
    name = "local"

    def configured(self):
        return database.location().is_file()

    def read(self, window):
        return SyncResult(items=repositories.activities(window))
