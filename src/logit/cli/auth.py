"""Account commands for the active profile."""

from typing import Annotated

import typer

from logit.auth import credentials
from logit.cli import runtime
from logit.cli.arguments import choice
from logit.providers import registry


def auth(
    action: Annotated[str, typer.Argument(callback=choice(["login", "logout", "status"]))],
    source: Annotated[str, typer.Argument(callback=choice(registry.CONNECTED))],
) -> int:
    """Manage saved credentials for one connected service."""
    runtime.load()
    credentials.manage(action, source)
    return 0
