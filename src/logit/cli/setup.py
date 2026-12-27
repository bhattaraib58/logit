import os
from dataclasses import replace
from getpass import getpass
from pathlib import Path

from rich.console import Console
from rich.prompt import Confirm, Prompt

from logit import paths
from logit.auth import credentials
from logit.auth.credentials import manage, vault
from logit.cli import interactive, runtime
from logit.config.settings import DAYS, add_repositories, location, save, save_backend, timezone
from logit.network import SourceError
from logit.providers import registry
from logit.providers.changes import repositories
from logit.providers.outlook import ics
from logit.storage import snapshots


def describe(settings):
    """Display the effective preferences without printing provider credentials."""
    console = Console(markup=False, highlight=False)
    console.print(f"Settings   {location()}")
    console.print(f"Database   {paths.database()}")
    console.print(f"Auth       {credentials.backend()} · {credentials.storage_label()}")
    console.print(f"Projects   {settings.path.resolve()}")
    console.print(f"Git author {', '.join(settings.emails) or 'repository default'}")
    console.print(f"Time zone  {settings.zone}")
    console.print(f"Workdays   {', '.join(settings.workdays)}")
    console.print(f"Sources    {', '.join(settings.sources) or 'auto'}")
    console.print(f"Sync       {'enabled on request' if settings.persistence else 'disabled'}")
    console.print(f"Retention  {str(settings.retention_days) + ' days' if settings.retention_days else 'unlimited'}")
    console.print(f"Compact    {'yes' if settings.compact else 'no'}")


def choose(prompt, allowed, default):
    """Collect a validated list through a checklist or comma-separated input."""
    if interactive.enabled():
        return interactive.checklist(prompt, {v: v.title() for v in allowed}, default.split(","))
    while True:
        answer = Prompt.ask(prompt, default=default).lower()
        values = tuple(dict.fromkeys(v.strip() for v in answer.split(",")))
        if all(v in allowed for v in values):
            return values
        print("Choose comma-separated values from " + ", ".join(allowed))


def _preferences(settings):
    """Collect and validate report defaults without writing the configuration."""
    path = Path(Prompt.ask("Projects directory", default=str(settings.path.resolve()))).expanduser()
    if not path.is_dir():
        raise ValueError("Choose an existing directory")
    zone = Prompt.ask("Time zone (local or IANA name)", default=settings.zone)
    timezone(zone)
    days = choose("Workdays (mon through sun)", DAYS, ",".join(settings.workdays))
    automatic = Confirm.ask("Include Git and all connected accounts automatically?", default=not settings.sources)
    sources = (
        ()
        if automatic
        else choose(
            "Sources (git,google,outlook,jira,github,gitlab,local)",
            tuple(registry.REGISTRY),
            ",".join(settings.sources) or "git",
        )
    )
    compact = Confirm.ask("Compact terminal reports?", default=settings.compact)
    return replace(settings, path=path.resolve(), zone=zone, workdays=days, sources=sources, compact=compact)


def _choose_backend() -> str | None:
    """Request explicit consent before switching to a plaintext credential file."""
    backend = credentials.backend()
    if interactive.enabled() and not os.getenv("LOGIT_AUTH_BACKEND"):
        labels = {
            "auto": "Automatic (environment or system keyring)",
            "keyring": "System keyring",
            "file": "Local file (plaintext)",
            "env": "Environment variables only",
        }
        (backend,) = interactive.checklist("Credential storage", labels, (backend,), single=True)
        if backend == "file" and credentials.backend() != "file":
            if not Confirm.ask("Store tokens unencrypted in secrets.toml?", default=False):
                return None
        credentials.configure({"backend": backend})
    return backend


def _accounts(sources):
    """Ask only about providers enabled by the selected source list."""
    labels = {
        "google": "Google Calendar",
        "outlook": "Outlook Calendar",
        "jira": "Jira",
        "github": "GitHub",
        "gitlab": "GitLab",
    }
    choices = {name: labels.get(name, name) for name in registry.CONNECTED if not sources or name in sources}
    if interactive.enabled():
        if not choices:
            return ()
        return interactive.checklist("Connect or update accounts (optional)", choices, (), optional=True)
    if not Confirm.ask("Connect or update accounts now?", default=False):
        return ()
    return (source for source in choices if Confirm.ask(f"Connect {source}?", default=False))


def _outlook() -> None:
    """Connect one Outlook method without silently overriding an existing subscription."""
    if interactive.enabled():
        methods = {"ics": "Calendar subscription (ICS)", "graph": "Microsoft OAuth"}
        use_feed = interactive.checklist("Connect Outlook", methods, ("ics",), single=True) == ("ics",)
    else:
        use_feed = Confirm.ask("Use a published ICS feed?", default=True)
    if not use_feed:
        if ics.subscription():
            raise SourceError("Disable the existing Outlook subscription before selecting Microsoft OAuth")
        manage("login", "outlook")
        return
    if ics.subscription(include_saved=False):
        print("Using the existing Outlook feed from .env or the environment.")
        return
    url = getpass("Outlook ICS URL (hidden): ").strip()
    if not ics.download(url).strip().startswith("BEGIN:VCALENDAR"):
        raise SourceError("Expected an ICS feed")
    snapshots.clear("outlook")
    vault("set", "outlook_ics", url)
    print(f"Saved Outlook subscription in {credentials.storage_label()}.")


def _connect(source, settings) -> None:
    """Collect any provider-specific settings before starting account login."""
    if source in ("github", "gitlab") and source not in settings.providers:
        raw = Prompt.ask("Repositories (owner/project, comma-separated)")
        projects = list(repositories({"repositories": [value.strip() for value in raw.split(",")]}))
        add_repositories(source, projects)
    if source == "outlook":
        _outlook()
    else:
        manage("login", source)


def wizard(settings) -> int:
    """Confirm preferences before offering optional per-account setup."""
    Console().rule("Welcome to Logit")
    new = _preferences(settings)
    backend = _choose_backend()
    if backend is None:
        print("No changes saved.")
        return 0
    describe(new)
    if not Confirm.ask("Save preferences?", default=True):
        print("No changes saved.")
        return 0
    save(new)
    if not os.getenv("LOGIT_AUTH_BACKEND") and backend != settings.providers.get("auth", {}).get("backend", "auto"):
        save_backend(backend)
    if backend == "env":
        print("Preferences saved. Set LOGIT_<SOURCE>_TOKEN or OUTLOOK_ICS_URL in your environment.")
        print("Use logit doctor to check your connections.")
        return 0
    print("Preferences saved. Existing logins are unchanged.")
    for source in _accounts(new.sources):
        _connect(source, new)
    print("Run logit doctor to check your connections.")
    return 0


def setup() -> int:
    """Start onboarding for the current profile."""
    settings = runtime.load()
    runtime.prune(settings)
    return wizard(settings)
