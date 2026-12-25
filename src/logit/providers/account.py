import os

from logit.auth.credentials import vault
from logit.domain import SyncResult
from logit.network import SourceError, session
from logit.providers.base import BlockingProvider


class AccountProvider(BlockingProvider):
    def configured(self):
        return bool(os.getenv(f"LOGIT_{self.name.upper()}_TOKEN") or vault("get", self.name))

    def activities(self, window, options):
        raise NotImplementedError

    def read(self, window):
        result = SyncResult()
        seen = set()
        try:
            with session():
                for item in self.activities(window, self.query.settings.get(self.name, {})):
                    if item.id not in seen:
                        result.items.append(item)
                        seen.add(item.id)
        except SourceError as exc:
            result.errors.append(str(exc))
        except (KeyError, TypeError, AttributeError, ValueError, OSError, OverflowError):
            result.errors.append("Invalid account configuration or unexpected API response")
        return result
