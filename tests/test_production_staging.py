"""Phase C pilot: the production staging tree is runnable and clean."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)


def test_staging_assembles_a_clean_runnable_tree(tmp_path: Path) -> None:
    stage = tmp_path / "production"
    result = subprocess.run(
        [sys.executable, str(ROOT / "development" / "code" / "scripts" / "stage_production.py"),
         "--stage", str(stage), "--check"],
        capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr
    code = stage / "code"
    assert (code / "adverge" / "config.json").is_file()
    assert (code / "docs" / "UPLOAD_GUIDE.md").is_file()
    assert (code / "assets" / "eval").is_dir()
    assert not (code / "design").exists()
    assert not (code / "tests").exists()
    assert not (code / "build").exists()
    assert not any((code / "references").iterdir()), "the operator shelf must not ship"
    data_files = [p for p in (stage / "data").rglob("*") if p.is_file()]
    assert data_files == [], "production data must start empty"


def test_staging_scripts_are_not_packaged() -> None:
    build = (ROOT / "development" / "code" / "scripts" / "build_deb.sh").read_text(encoding="utf-8")
    for helper in ("stage_production.py", "release_deb.sh"):
        assert helper in build, "%s must be pruned from the deb payload" % helper


def test_production_tree_is_gitignored() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "/production/code/" in ignored


def test_release_publishes_a_versioned_artifact_with_checksum(tmp_path: Path) -> None:
    fake = tmp_path / "peerforge-adverge_9.9.9_amd64.deb"
    fake.write_bytes(b"fake-deb")
    releases = tmp_path / "releases"
    result = subprocess.run(
        ["bash", str(ROOT / "development" / "code" / "scripts" / "release_deb.sh"),
         "--from", str(fake), "--releases-dir", str(releases)],
        capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    dest = releases / "v9.9.9"
    assert (dest / fake.name).read_bytes() == b"fake-deb"
    assert (dest / (fake.name + ".sha256")).is_file()
    assert '"version": "9.9.9"' in (dest / "RELEASE.json").read_text()
