import asyncio
from shutil import which

from logit.domain import HealthStatus
from logit.providers.base import BlockingProvider
from logit.providers.git import repository


class GitProvider(BlockingProvider):
    name = "git"

    def configured(self):
        return True

    def read(self, window):
        return repository.collect(window, self.query.path, self.query.aliases)

    async def health_check(self):
        return await asyncio.to_thread(self.check_repository)

    def check_repository(self):
        path = self.query.path
        errors = []
        count = sum(1 for _ in repository.discover(path, errors)) if path.is_dir() else 0
        if not which("git") or not count or errors:
            return HealthStatus(False, f"Check Git installation and projects directory {path}")
        label = "repository" if count == 1 else "repositories"
        return HealthStatus(True, f"{count} {label} in {path}")
