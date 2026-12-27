from typing import Callable

from logit.providers.base import ActivityProvider, Query
from logit.providers.git import GitProvider
from logit.providers.github import GitHubProvider
from logit.providers.gitlab import GitLabProvider
from logit.providers.google import GoogleProvider
from logit.providers.jira import JiraProvider
from logit.providers.local import LocalProvider
from logit.providers.outlook import OutlookProvider

REGISTRY: dict[str, Callable[[Query], ActivityProvider]] = {
    provider.name: provider
    for provider in (
        GitProvider,
        GoogleProvider,
        OutlookProvider,
        JiraProvider,
        GitHubProvider,
        GitLabProvider,
        LocalProvider,
    )
}
CONNECTED = tuple(name for name in REGISTRY if name not in ("git", "local"))


def names(value):
    """Validate comma-separated provider names and preserve the first occurrence of each."""
    selected = tuple(dict.fromkeys(s.strip() for s in value.split(",")))
    if any(s not in REGISTRY for s in selected):
        raise ValueError("Choose from " + ", ".join(REGISTRY))
    return selected
