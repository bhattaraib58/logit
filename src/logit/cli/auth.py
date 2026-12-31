"""Account commands for the active profile."""

from typing import Annotated

import typer

from logit import config
from logit.auth import credentials
from logit.cli.arguments import choice
from logit.providers import registry


def auth(
    action: Annotated[str, typer.Argument(callback=choice(["login", "logout", "status"]))],
    source: Annotated[str, typer.Argument(callback=choice(registry.CONNECTED))],
    ics: Annotated[bool, typer.Option("--ics", help="Use logit auth login outlook --ics.")] = False,
) -> int:
    """Manage saved credentials for one connected service."""
    if ics and (action, source) != ("login", "outlook"):
        raise typer.BadParameter("Use --ics only with logit auth login outlook")
    settings = config.load()
    if ics:
        credentials.login_ics()
    else:
        credentials.manage(action, source, settings.providers.get(source, {}))
    return 0
