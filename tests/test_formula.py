import hashlib
import runpy
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_release_formula(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    script = runpy.run_path(str(ROOT / "scripts/update_formula.py"))
    update = script["update"]
    formula = Path("Formula/logit.rb")
    formula.parent.mkdir()
    original = (ROOT / formula).read_text()
    formula.write_text(original)
    version = "9999.0.0"
    root = f"logit-{version}"
    archive = Path(root + ".tar.gz")
    Path("pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
    assert script["pending_tag"]() == "v" + version
    with tarfile.open(archive, "w:gz") as source:
        source.add("pyproject.toml", arcname=root + "/pyproject.toml")
        source.add(ROOT / "uv.lock", arcname=root + "/uv.lock")
    checksum = Path(f"{archive}.sha256")
    checksum.write_text("invalid")
    with pytest.raises(ValueError, match="checksum"):
        update("v" + version, tmp_path)
    assert formula.read_text() == original

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum.write_text(f"{digest}  {archive.name}\n")
    update("v" + version, tmp_path)
    result = formula.read_text()
    assert script["pending_tag"]() == ""
    assert "revision:" not in result
    assert f'  version "{version}"' in result
    assert f'/releases/download/v{version}/{archive.name}"' in result
    assert f'sha256 "{digest}"' in result
    assert result.split("  license ")[1] == original.split("  license ")[1]
    with pytest.raises(ValueError, match="downgrade"):
        update("v1.0.0", tmp_path)
    assert formula.read_text() == result
