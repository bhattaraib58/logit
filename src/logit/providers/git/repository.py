import subprocess
from datetime import UTC, datetime

from logit.domain import Activity, ActivityType, Result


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
            raw = git(repo, "log", "--exclude=refs/stash", "--all", "--topo-order", "--decorate=full",
                      f"--since-as-filter=@{int(window.start.timestamp())}",
                      "-z", "--format=%H%x00%ct%x00%an%x00%ae%x00%P%x00%D%x00%s")
            # Propagate branch labels toward older commits. At shared ancestry
            # multiple labels are ambiguous and must not imply ticket ownership.
            labels = {}
            for sha, timestamp, name, email, parents, refs, subject in zip(*[iter(raw.split("\0"))] * 7):
                heads = labels.pop(sha, set())
                for ref in refs.split(", "):
                    ref = ref.removeprefix("HEAD -> ")
                    if ref.startswith("refs/heads/"):
                        heads.add(ref.removeprefix("refs/heads/"))
                    elif ref.startswith("refs/remotes/"):
                        heads.add(ref.split("/", 3)[-1])
                for parent in parents.split():
                    labels.setdefault(parent, set()).update(heads)
                if " " in parents:
                    continue
                branch = next(iter(heads)) if len(heads) == 1 else ""
                at = datetime.fromtimestamp(int(timestamp), UTC)
                mine = email.casefold() in aliases if aliases else name == author
                if mine and window.start <= at < window.end:
                    result.items.append(Activity("git", sha, at, subject, repo.name,
                                                 kind=ActivityType.COMMIT, branch=branch))
        except (OSError, subprocess.CalledProcessError):
            result.errors.append(f"Cannot read Git history in {repo}")
    return result
