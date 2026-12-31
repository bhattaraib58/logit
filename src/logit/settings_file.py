"""Explicit plaintext credential storage with serialized, atomic updates."""

import os
import stat
import tomllib
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

import tomlkit
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import Table

from logit import paths
from logit.network import SourceError


@contextmanager
def _lock(directory):
    """Serialize writers using a separate file that survives replacement of config.toml."""
    with (directory / ".config.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX)
        yield  # Closing the handle releases the lock.


def _check(path, directory=False):
    """Reject redirected paths and files with unsafe Unix ownership or permissions."""
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode) or path.is_junction():
        raise SourceError("Expected a private config directory and regular config.toml file")
    if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & (0o022 if directory else 0o077)):
        raise SourceError(
            "Check credentials ownership and permissions. Use 0700 for directories and 0600 for config.toml."
        )


SECTIONS = {
    "defaults": "Report preferences. Empty sources include Git and connected accounts.",
    "google": "Google Calendar • client_id, client_secret and refresh_token from desktop sign-in.",
    "outlook": "Outlook Calendar • ics_url for a subscription, or client_id, tenant_id and refresh_token for Graph.",
    "jira": 'Jira Cloud • site, email, projects (e.g. ["APP", "OPS"]), scoped (true or false) and token.',
    "github": 'GitHub • read-only token and repositories, e.g. ["owner/repo"].',
    "gitlab": 'GitLab • read_api token and repositories, e.g. ["group/project"].',
}


def read():
    """Read a profile without disclosing malformed credentials in errors."""
    path = paths.config()
    if not path.exists() and not path.is_symlink():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        if any(
            isinstance(table, dict) and any(k in table for k in ("token", "refresh_token", "ics_url", "client_secret"))
            for table in data.values()
        ):
            _check(path)
        return data
    except (OSError, ValueError):
        raise SourceError("Cannot read config.toml. Check permissions and TOML syntax.") from None


def section(name):
    """Return one provider's current settings, including recent token rotations."""
    table = read().get(name, {})
    if not isinstance(table, dict):
        raise SourceError(f"Expected a [{name}] table in config.toml")
    return table


def update(name, values):
    """Merge only the requested fields under lock, preserving manual edits and comments."""
    path = paths.config()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _check(path.parent, directory=True)
    with _lock(path.parent):
        if path.is_symlink():
            raise SourceError("Expected a regular config.toml file")
        try:
            original = path.read_text(encoding="utf-8") if path.exists() else ""
            doc = tomlkit.parse(original)
            if isinstance(doc.get("auth"), dict):
                doc["auth"].pop("backend", None)
                if not doc["auth"]:
                    del doc["auth"]
            for key, description in SECTIONS.items():
                if key not in doc:
                    table = tomlkit.table()
                    table.add(tomlkit.comment(description))
                    doc.add(key, table)
                elif isinstance(doc[key], Table) and description not in original:
                    doc[key].add(tomlkit.comment(description))
            table = doc[name]
            if not isinstance(table, dict):
                raise SourceError(f"Expected a [{name}] table in config.toml")
            for key, value in values.items():
                if value is None:
                    table.pop(key, None)
                else:
                    table[key] = value
            content = tomlkit.dumps(doc)
            warning = "# Private Logit settings. Credentials are stored in plaintext. Do not share this file."
            if warning not in content:
                content = warning + "\n\n" + content
            tomllib.loads(content)
        except (TOMLKitError, ValueError, TypeError):
            raise SourceError("Cannot update config.toml. Check its TOML syntax.") from None
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete_on_close=False) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            Path(handle.name).replace(path)
