import asyncio
from shutil import which

from logit.domain import HealthStatus, SyncResult
from logit.providers.base import BlockingProvider
from logit.providers.git import repository


class GitProvider(BlockingProvider):
    """Collect local commits without contacting Git remotes."""

    name = "git"

    def configured(self):
        """Make Git available by default even before running setup."""
        return True

    def read(self, window):
        """Read the requested history using the selected directory and author identities."""
        if not self.query.path.is_dir():
            return SyncResult(errors=[f"Not a directory: {self.query.path}"])
        return repository.collect(window, self.query.path, self.query.aliases)

    async def health_check(self):
        """Run repository discovery outside the event loop."""
        return await asyncio.to_thread(self.check_repository)

    def check_repository(self):
        """Check the Git executable and count repositories without reading commit content."""
        path = self.query.path
        errors = []
        count = sum(1 for _ in repository.discover(path, errors)) if path.is_dir() else 0
        if not which("git") or not count or errors:
            return HealthStatus(False, f"Check Git installation and projects directory {path}")
        label = "repository" if count == 1 else "repositories"
        return HealthStatus(True, f"{count} {label} in {path}")
