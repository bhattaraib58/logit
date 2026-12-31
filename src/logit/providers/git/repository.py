import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path

from logit.domain import Activity, ActivityType, DateRange, SyncResult


def git(path, *args):
    """Run Git in the selected repository and decode output without changing directories."""
    return subprocess.run(
        ["git", "-C", str(path), *args],
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    ).stdout


def repositories(path, errors, depth=3):
    """Walk visible project directories to a bounded depth, stopping at repository roots."""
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
    """Prefer the enclosing repository when invoked inside a working tree."""
    root = next((p for p in (path, *path.parents) if (p / ".git").exists()), path)
    return repositories(root, errors)


def _branch_heads(refs: str) -> set[str]:
    """Normalize local and remote branch decorations, ignoring tags and other refs."""
    heads = set()
    for ref in refs.split(", "):
        ref = ref.removeprefix("HEAD -> ")
        if ref.startswith("refs/heads/"):
            heads.add(ref.removeprefix("refs/heads/"))
        elif ref.startswith("refs/remotes/"):
            heads.add(ref.split("/", 3)[-1])
    return heads


def _commits(raw: str, repository: str, window: DateRange, author: str, aliases: frozenset[str]) -> Iterator[Activity]:
    """Decode seven NUL-delimited log fields per commit, tracking reachable branches."""
    if not raw:
        return
    labels: dict[str, set[str]] = {}
    records = batched(raw.removesuffix("\0").split("\0"), 7, strict=True)
    for sha, timestamp, name, email, parents, refs, subject in records:
        # Topological order visits children first. Propagate even through merges and
        # other authors' commits so a shared ancestor never inherits a single ticket.
        heads = labels.pop(sha, set()) | _branch_heads(refs)
        for parent in parents.split():
            labels.setdefault(parent, set()).update(heads)
        if " " in parents:
            continue
        at = datetime.fromtimestamp(int(timestamp), UTC)
        mine = email.casefold() in aliases if aliases else name == author
        if mine and window.start <= at < window.end:
            branch = next(iter(heads)) if len(heads) == 1 else ""
            yield Activity("git", sha, at, subject, repository, kind=ActivityType.COMMIT, branch=branch)


def collect(window: DateRange, path: Path, aliases: frozenset[str]) -> SyncResult:
    """Read each repository once, preserving successes if another repository fails."""
    result = SyncResult()
    for repo in discover(path, result.errors):
        try:
            try:
                author = git(repo, "config", "user.name").strip()
            except subprocess.CalledProcessError:
                author = ""
            if not author and not aliases:
                result.errors.append(f"{repo}: configure git user.name or pass --email")
                continue
            raw = git(
                repo,
                "log",
                "--exclude=refs/stash",
                "--all",
                "--topo-order",
                "--decorate=full",
                f"--since-as-filter=@{int(window.start.timestamp())}",
                "-z",
                "--format=%H%x00%ct%x00%an%x00%ae%x00%P%x00%D%x00%s",
            )
            result.items.extend(_commits(raw, repo.name, window, author, aliases))
        except (OSError, ValueError, subprocess.CalledProcessError):
            result.errors.append(f"Cannot read Git history in {repo}")
    return result
