import subprocess
from datetime import UTC, datetime

from ..domain import Activity, Result


def git(path, *args):
    return subprocess.run(
        ["git", "-C", str(path), *args], check=True, capture_output=True,
        encoding="utf-8", errors="replace",
    ).stdout


def repositories(path, errors, depth=3):
    if (path / ".git").exists():
        yield path
        return
    if depth:
        try:
            for child in sorted(path.iterdir()):
                if child.is_dir() and not child.is_symlink() and not child.name.startswith("."):
                    yield from repositories(child, errors, depth - 1)
        except OSError:
            errors.append(f"Cannot scan {path}")


def discover(path, errors):
    root = next((p for p in (path, *path.parents) if (p / ".git").exists()), path)
    return repositories(root, errors)


def collect(window, path, aliases):
    result = Result()
    for repo in discover(path, result.errors):
        try:
            try:
                author = git(repo, "config", "user.name").strip()
            except subprocess.CalledProcessError:
                author = ""
            if not author and not aliases:
                result.errors.append(f"{repo}: configure git user.name or pass --email")
                continue
            raw = git(repo, "log", "--exclude=refs/stash", "--all", "--no-merges",
                      f"--since-as-filter=@{int(window.start.timestamp())}",
                      f"--until=@{int(window.end.timestamp())}",
                      "-z", "--format=%H%x00%ct%x00%an%x00%ae%x00%s")
            for sha, timestamp, name, email, subject in zip(*[iter(raw.split("\0"))] * 5):
                at = datetime.fromtimestamp(int(timestamp), UTC)
                mine = email.casefold() in aliases if aliases else name == author
                if mine and window.start <= at < window.end:
                    result.items.append(Activity("git", sha, at, subject, repo.name))
        except (OSError, subprocess.CalledProcessError):
            result.errors.append(f"Cannot read Git history in {repo}")
    return result
