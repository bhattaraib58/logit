"""Explicit plaintext credential storage with serialized, atomic updates."""

import json
import os
import stat
import tomllib
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from logit import paths
from logit.network import SourceError


@contextmanager
def _lock(directory):
    """Serialize writers using a separate file that survives replacement of secrets.toml."""
    with (directory / ".secrets.lock").open("a+b") as handle:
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
        raise SourceError("Expected a private credentials directory and regular secrets.toml file")
    if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & (0o022 if directory else 0o077)):
        raise SourceError(
            "Check credentials ownership and permissions. Use 0700 for directories and 0600 for secrets.toml."
        )


def _read(path):
    """Load a flat credential table, treating a missing file as an empty store."""
    if not path.exists() and not path.is_symlink():
        return {}
    _check(path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    if not all(isinstance(v, str) for v in data.values()):
        raise SourceError("Expected a flat table of credentials in secrets.toml")
    return data


def _write(path, data):
    """Flush a temporary credential file before replacing the previous version atomically."""
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            for key, value in sorted(data.items()):
                handle.write(f"{json.dumps(key)} = {json.dumps(value, ensure_ascii=False)}\n")
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(path)
        finally:
            handle.close()
            temp.unlink(missing_ok=True)


def access(action, source, value=None):
    """Perform one file-store operation without exposing malformed input in error messages."""
    path = paths.secrets()
    try:
        if action == "get" and not path.parent.exists():
            return None
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _check(path.parent, directory=True)
        if action == "get":
            return _read(path).get(source)
        with _lock(path.parent):
            data = _read(path)
            if action == "set":
                data[source] = value
            elif action == "delete":
                data.pop(source, None)
            else:
                raise ValueError
            _write(path, data)
    except (OSError, ValueError):
        raise SourceError("Cannot access secrets.toml. Check permissions and TOML syntax.") from None
