import os
from dataclasses import replace
from getpass import getpass
from pathlib import Path

from rich.console import Console
from rich.prompt import Confirm, Prompt

from logit import paths
from logit.cli import interactive
from logit.auth import credentials
from logit.auth.credentials import manage, vault
from logit.config.settings import DAYS, add_repositories, location, save, save_backend, timezone
from logit.network import SourceError
from logit.providers import registry
from logit.providers.outlook import ics
from logit.providers.changes import repositories
from logit.storage import snapshots


def describe(settings):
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
    if interactive.enabled():
        return interactive.checklist(prompt, {v: v.title() for v in allowed}, default.split(","))
    while True:
        answer = Prompt.ask(prompt, default=default).lower()
        values = tuple(dict.fromkeys(v.strip() for v in answer.split(",")))
        if all(v in allowed for v in values):
            return values
        print("Choose comma-separated values from " + ", ".join(allowed))


def wizard(settings):
    console = Console()
    console.rule("Welcome to Logit")
    path = Path(Prompt.ask("Projects directory", default=str(settings.path.resolve()))).expanduser()
    if not path.is_dir():
        raise ValueError("Choose an existing directory")
    zone = Prompt.ask("Time zone (local or IANA name)", default=settings.zone)
    timezone(zone)
    days = choose("Workdays (mon through sun)", DAYS, ",".join(settings.workdays))
    automatic = Confirm.ask("Include Git and all connected accounts automatically?", default=not settings.sources)
    sources = () if automatic else choose("Sources (git,google,outlook,jira,github,gitlab,local)", tuple(registry.REGISTRY),
                                          ",".join(settings.sources) or "git")
    compact = Confirm.ask("Compact terminal reports?", default=settings.compact)
    backend = credentials.backend()
    if interactive.enabled() and not os.getenv("LOGIT_AUTH_BACKEND"):
        labels = {"auto": "Automatic (environment or system keyring)", "keyring": "System keyring",
                  "file": "Local file (plaintext)", "env": "Environment variables only"}
        backend, = interactive.checklist("Credential storage", labels, (backend,), single=True)
        if backend == "file" and credentials.backend() != "file":
            if not Confirm.ask("Store tokens unencrypted in secrets.toml?", default=False):
                print("No changes saved.")
                return 0
        credentials.configure({"backend": backend})
    new = replace(settings, path=path.resolve(), zone=zone, workdays=days, sources=sources, compact=compact)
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
    if interactive.enabled():
        labels = {"google": "Google Calendar", "outlook": "Outlook Calendar", "jira": "Jira",
                  "github": "GitHub", "gitlab": "GitLab"}
        choices = {k: v for k, v in labels.items() if not sources or k in sources}
        accounts = interactive.checklist("Connect or update accounts (optional)", choices, (), optional=True) if choices else ()
    else:
        accounts = None
    if accounts or (accounts is None and Confirm.ask("Connect or update accounts now?", default=False)):
        for source in registry.CONNECTED:
            if sources and source not in sources:
                continue
            if accounts is not None and source not in accounts:
                continue
            if accounts is None and not Confirm.ask(f"Connect {source}?", default=False):
                continue
            if source in ("github", "gitlab") and source not in settings.providers:
                raw = Prompt.ask("Repositories (owner/project, comma-separated)")
                projects = list(repositories({"repositories": [v.strip() for v in raw.split(",")]}))
                add_repositories(source, projects)
            use_feed = False
            if source == "outlook":
                if interactive.enabled():
                    methods = {"ics": "Calendar subscription (ICS)", "graph": "Microsoft OAuth"}
                    use_feed = interactive.checklist("Connect Outlook", methods, ("ics",), single=True) == ("ics",)
                else:
                    use_feed = Confirm.ask("Use a published ICS feed?", default=True)
                if not use_feed and ics.subscription():
                    raise SourceError("Disable the existing Outlook subscription before selecting Microsoft OAuth")
            if use_feed:
                if ics.subscription(include_saved=False):
                    print("Using the existing Outlook feed from .env or the environment.")
                else:
                    url = getpass("Outlook ICS URL (hidden): ").strip()
                    if not ics.download(url).strip().startswith("BEGIN:VCALENDAR"):
                        raise SourceError("Expected an ICS feed")
                    snapshots.clear("outlook")
                    vault("set", "outlook_ics", url)
                    print(f"Saved Outlook subscription in {credentials.storage_label()}.")
            else:
                manage("login", source)
    print("Run logit doctor to check your connections.")
    return 0
