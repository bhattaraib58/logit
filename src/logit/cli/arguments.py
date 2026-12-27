"""Shared Typer annotations for options used by multiple commands."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated

import click
import typer


def choice(values: Iterable[str]) -> Callable[[str | None], str | None]:
    """Validate dynamic choices without passing external Click types into Typer."""
    allowed = click.Choice(tuple(values))

    def validate(value: str | None) -> str | None:
        if value is None:
            return None
        return allowed.convert(value, None, None)

    return validate


Sources = Annotated[str | None, typer.Option("-s", "--sources", "--source", help="Sources, e.g. git,jira")]
Projects = Annotated[Path | None, typer.Option("-p", "--path", help="Repository or projects directory")]
Zone = Annotated[str | None, typer.Option("--tz", help="IANA time zone")]
Emails = Annotated[list[str] | None, typer.Option("--email", help="Exact Git author email (repeatable)")]
Days = Annotated[int | None, typer.Option("-d", "--days", help="Calendar days ending today")]
Day = Annotated[
    date | None, typer.Option("--date", parser=date.fromisoformat, metavar="YYYY-MM-DD", help="Select a single day")
]
Offline = Annotated[bool, typer.Option("--offline", help="Skip remote requests")]


@dataclass(kw_only=True)
class Collection:
    """Common input for reports and sync. Typer calls the generated constructor."""

    ctx: typer.Context
    verbose: Annotated[bool, typer.Option("-v", "--verbose", help="Show source timing and cache details on stderr")] = (
        False
    )
    sources: Sources = None
    path: Projects = None
    tz: Zone = None
    email: Emails = None

    @property
    def command(self) -> str:
        """Return the selected shortcut when several commands share one signature."""
        return self.ctx.info_name or "today"
