"""The research .deb must ship the app; no build-host path may survive."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


REPO = _repo_root(1)


def _deb() -> Path:
    debs = sorted((REPO / "releases" / "work").glob("peerforge-adverge_*_amd64.deb"))
    if not debs:
        pytest.skip("no built deb in releases/work/")
    return max(debs, key=lambda path: path.stat().st_mtime)


@pytest.fixture()
def payload(tmp_path):
    if not shutil.which("dpkg-deb"):
        pytest.skip("dpkg-deb unavailable")
    root = tmp_path / "root"
    subprocess.run(["dpkg-deb", "-x", str(_deb()), str(root)], check=True)
    return root


def test_payload_ships_the_application(payload):
    app = payload / "usr/lib/peerforge"
    assert (app / "gui/backend/main.py").is_file()
    assert (app / "adverge/pipeline/entry.py").is_file()
    assert len(list(app.rglob("*.py"))) > 200
    assert (payload / "usr/bin/peerforge").is_file()
    # Existing end-user content and workflows.
    assert (app / "references").is_dir()
    assert (app / "tasks").is_dir()
    # PART 478: the directory must exist for a fresh install's first write, and
    # must be empty — its contents are the operator's runs, not package payload.
    assert list((app / "tasks").iterdir()) == [], "run history travelled into the payload"
    # Clean-up: design is design-only and never ships; the operator's source shelf
    # ships as an empty runtime directory, and the observatory reads its report
    # data from the packaged runtime asset.
    assert not (app / "design").exists(), "design material travelled into the payload"
    assert list((app / "references").iterdir()) == [], "the curated shelf travelled into the payload"
    assert (app / "docs/UPLOAD_GUIDE.md").is_file()


def test_maintainer_scripts_never_install_dependencies():
    for name in ("postinst", "prerm", "postrm"):
        text = (REPO / "development" / "code" / "packaging" / "deb" / name).read_text(
            encoding="utf-8")
        for forbidden in ("pip install", "npm install", "apt-get install",
                          "apt install", "aptitude", "dpkg -i"):
            assert forbidden not in text, f"{name}: {forbidden}"


def test_installer_uses_apt_for_local_deb():
    text = (REPO / "development" / "code" / "install.sh").read_text(encoding="utf-8")
    assert 'apt-get install -y "$TMP/peerforge-adverge.deb"' in text
    assert "apt-get -f install" not in text


def test_launcher_and_unit_use_the_installed_prefix(payload):
    unit = (payload / "usr/lib/systemd/system/peerforge-adverge-research.service").read_text()
    assert "ExecStart=/usr/bin/peerforge serve --headless" in unit
    assert "/media/" not in unit and "/home/" not in unit


def test_no_build_host_paths_survive(payload):
    offenders = []
    for path in payload.rglob("*"):
        if not path.is_file() or path.stat().st_size > 8_000_000:
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw:
            continue  # compiled binaries carry debug paths; they are not runtime deps
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if str(Path.home()) in text or ("/media/" + Path.home().name + "/") in text:
            offenders.append(str(path.relative_to(payload)))
    assert offenders == [], f"build-host paths in payload: {offenders[:5]}"
