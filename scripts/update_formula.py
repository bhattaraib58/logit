"""Validate a stable Logit release before switching the formula to its source archive."""

import hashlib
import re
import sys
import tarfile
import tomllib
from pathlib import Path

FORMULA = Path("Formula/logit.rb")
RELEASES = "https://github.com/bhattaraib58/logit/releases/download"


def pending_tag() -> str:
    """Retry a missing archive pin for the current stable project version."""
    with Path("pyproject.toml").open("rb") as project:
        version = tomllib.load(project)["project"]["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        return ""
    tag = f"v{version}"
    url = f"{RELEASES}/{tag}/logit-{version}.tar.gz"
    formula = FORMULA.read_text().splitlines()
    if f'  url "{url}"' in formula and f'  version "{version}"' in formula:
        return ""
    return tag


def update(tag: str, directory: Path) -> None:
    """Reject downgrades, checksum mismatches and incorrectly versioned archives."""
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Expected a stable vX.Y.Z release")
    version = tag[1:]
    formula = FORMULA.read_text()
    current = re.search(r'^  version "([0-9.]+)"$', formula, re.MULTILINE)
    if not current:
        raise ValueError("Formula version missing")
    if tuple(map(int, version.split("."))) < tuple(map(int, current[1].split("."))):
        raise ValueError("Refusing a downgrade")

    archive = directory / f"logit-{version}.tar.gz"
    with archive.open("rb") as data:
        digest = hashlib.file_digest(data, "sha256").hexdigest()
    if Path(f"{archive}.sha256").read_text().split() != [digest, archive.name]:
        raise ValueError("Unexpected release checksum")
    with tarfile.open(archive) as source:
        root = f"logit-{version}/"
        source.getmember(root + "uv.lock")
        metadata = source.extractfile(root + "pyproject.toml")
        if metadata is None or tomllib.load(metadata)["project"]["version"] != version:
            raise ValueError("Archive version differs from the release tag")

    replacement = f'  url "{RELEASES}/{tag}/{archive.name}"\n  sha256 "{digest}"\n'
    start = formula.index("  url ")
    FORMULA.write_text(
        formula[:start] + replacement + f'  version "{version}"\n' + formula[formula.index("  license ") :]
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--pending"]:
        print(pending_tag())
    else:
        update(sys.argv[1], Path(sys.argv[2]))
