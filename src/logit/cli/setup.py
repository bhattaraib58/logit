from dataclasses import replace
from pathlib import Path

from rich.console import Console
from rich.prompt import Confirm, Prompt

from logit import config, paths
from logit.auth import credentials
from logit.auth.credentials import manage
from logit.cli import interactive, runtime
from logit.config.settings import DAYS, add_repositories, location, save, timezone
from logit.providers import registry
from logit.providers.changes import repositories

ACCOUNTS = {
    "google": ("Google Calendar", "Have your Google Desktop app client ID and secret ready for browser sign-in."),
    "outlook": ("Outlook Calendar", "Use a published ICS link or sign in with Microsoft Graph."),
    "jira": ("Jira Cloud", "Have your site, account email, project keys and API token ready."),
    "github": ("GitHub", "Have your repository names and read-only token ready."),
    "gitlab": ("GitLab", "Have your project paths and a token with read_api access ready."),
}


def describe(settings):
    """Display the effective preferences without printing provider credentials."""
    console = Console(markup=False, highlight=False)
    console.print(f"Settings   {location()}")
    console.print(f"Database   {paths.database()}")
    console.print("Auth       plaintext in the settings file")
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
    return replace(settings, path=path.resolve(), zone=zone, workdays=days)


def _accounts(sources):
    """Ask only about providers enabled by the selected source list."""
    choices = {name: ACCOUNTS[name][0] for name in registry.CONNECTED if not sources or name in sources}
    if not choices or not Confirm.ask("Connect or update accounts now?", default=False):
        return ()
    print("Setup guide: https://github.com/bhattaraib58/logit#connect-accounts")
    print("You'll be asked before each sign-in. Press Enter to skip an account and keep its current settings.")
    if interactive.enabled():
        return interactive.checklist("Select accounts to connect or update (Enter skips)", choices, (), optional=True)
    prompt = f"Accounts to connect ({', '.join(choices)}, comma-separated, Enter skips)"
    while True:
        answer = Prompt.ask(prompt, default="").strip()
        if not answer:
            return ()
        selected = tuple(dict.fromkeys(value.strip().lower() for value in answer.split(",")))
        if all(name in choices for name in selected):
            return selected
        print("Choose only from " + ", ".join(choices))


def _outlook(options) -> None:
    """Choose which Outlook login should replace the previous one."""
    method = Prompt.ask("Outlook sign-in method", choices=["ics", "graph"], default="ics")
    if method == "ics":
        print("Paste your published calendar link at the next prompt. Your input will be hidden.")
        credentials.login_ics()
    else:
        manage("login", "outlook", options)


def _connect(source, settings) -> None:
    """Collect any provider-specific settings before starting account login."""
    options = settings.providers.get(source, {})
    if source in ("github", "gitlab") and not options.get("repositories"):
        raw = Prompt.ask("Repositories (owner/project, comma-separated)")
        projects = list(repositories({"repositories": [value.strip() for value in raw.split(",")]}))
        add_repositories(source, projects)
    if source == "outlook":
        _outlook(options)
    else:
        manage("login", source, options)


def wizard(settings) -> int:
    """Confirm preferences before offering optional per-account setup."""
    Console().rule("Welcome to Logit")
    new = _preferences(settings)
    describe(new)
    if not Confirm.ask("Save preferences?", default=True):
        print("No changes saved.")
        return 0
    save(new)
    print("Preferences saved. Existing logins are unchanged.")
    print("You can connect accounts later with logit auth login. See logit auth --help.")
    for source in _accounts(new.sources):
        label, hint = ACCOUNTS[source]
        print(f"\n{label}\n{hint}")
        if Confirm.ask(f"Connect or update {label} now?", default=False):
            _connect(source, new)
    print("Run logit doctor to check your connections.")
    return 0


def setup() -> int:
    """Start onboarding for the current profile."""
    settings = config.load()
    runtime.prune(settings)
    return wizard(settings)
