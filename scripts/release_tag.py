"""Choose the release tag for a push without modifying Git or GitHub."""

import os
import re
import subprocess
import tomllib
from pathlib import Path


def project_version(content: str) -> str:
    """Read the explicit distribution version from a project file."""
    return tomllib.loads(content)["project"]["version"]


def release_tag(current: str, previous: str | None, ref: str) -> str | None:
    """Allow stable main-branch increases and matching explicit release tags."""
    if ref == "refs/heads/main" and current == previous:
        return None
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", current):
        raise ValueError("Expected a stable X.Y.Z project version")
    tag = f"v{current}"
    if ref.startswith("refs/tags/"):
        if ref != f"refs/tags/{tag}":
            raise ValueError("Release tag and project version differ")
        return tag
    if ref != "refs/heads/main" or previous is None:
        return None
    if tuple(map(int, current.split("."))) <= tuple(map(int, previous.split("."))):
        raise ValueError("Release versions must increase")
    return tag


def main() -> None:
    """Compare the push endpoints, including every commit in a multi-commit push."""
    ref = os.environ["GITHUB_REF"]
    before = os.environ["BEFORE"]
    previous = None
    if ref == "refs/heads/main" and before != "0" * 40:
        if not re.fullmatch("[0-9a-f]{40}", before):
            raise ValueError("Invalid pre-push commit")
        previous = project_version(subprocess.check_output(["git", "show", f"{before}:pyproject.toml"], text=True))
    current = project_version(Path("pyproject.toml").read_text(encoding="utf-8"))
    print(release_tag(current, previous, ref) or "")


if __name__ == "__main__":
    main()
