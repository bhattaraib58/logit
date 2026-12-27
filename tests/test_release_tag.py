import runpy
from pathlib import Path

import pytest

release_tag = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/release_tag.py"))["release_tag"]
MAIN = "refs/heads/main"


def test_only_main_version_increases_release():
    assert release_tag("2.0.0", "0.2.0", MAIN) == "v2.0.0"
    assert release_tag("2.10.0", "2.9.9", MAIN) == "v2.10.0"
    assert release_tag("2.0.0", "2.0.0", MAIN) is None
    assert release_tag("2.0.0", None, MAIN) is None
    assert release_tag("2.0.0", "1.0.0", "refs/heads/feature") is None


@pytest.mark.parametrize("version", ["1.9.9", "2.0.1rc1", "2.0.01", "2.0", "v2.0.1"])
def test_reject_downgrades_and_invalid_versions(version):
    with pytest.raises(ValueError):
        release_tag(version, "2.0.0", MAIN)


def test_explicit_tag_must_match():
    assert release_tag("2.0.0", None, "refs/tags/v2.0.0") == "v2.0.0"
    with pytest.raises(ValueError):
        release_tag("2.0.0", None, "refs/tags/v2.0.1")
