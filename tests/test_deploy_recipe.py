"""GAP-UI-09 — the deploy/ recipe.

The recipe is documentation plus two example manifests. These tests assert the
two properties that make it safe: the files exist and name the shipped surface
(the real health route, the real state paths), and the product tree does not
import or otherwise depend on the directory. A deployment recipe that is loaded
by product code would have become a runtime dependency; this one is not.
"""
from __future__ import annotations

import re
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
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "development" / "code" / "gui" / "backend"))

DEPLOY = ROOT / "development" / "code" / "deploy"


def _read(name: str) -> str:
    return (DEPLOY / name).read_text(encoding="utf-8")


def test_the_recipe_files_exist():
    for name in ("README.md", "Dockerfile",
                 "peerforge-adverge-research.service"):
        assert (DEPLOY / name).is_file(), name


def test_the_health_route_the_recipe_names_is_the_shipped_route():
    import main

    doc = _read("README.md")
    assert "/api/v3/deployment/status" in doc
    assert ("GET", "/api/v3/deployment/status") in main._BY_PATH
    dockerfile = _read("Dockerfile")
    assert "/api/v3/deployment/status" in dockerfile
    assert "HEALTHCHECK" in dockerfile


def test_the_container_is_unprivileged_and_writes_one_state_directory():
    dockerfile = _read("Dockerfile")
    assert "FROM python:3.12-slim" in dockerfile
    assert re.search(r"^USER \d+:\d+$", dockerfile, re.M), dockerfile
    assert 'CMD ["python3", "-m", "gui.backend.main"]' in dockerfile
    assert "WORKDIR /state" in dockerfile
    assert "EXPOSE 8593" in dockerfile


def test_the_systemd_example_is_hardened_and_names_its_configuration():
    unit = _read("peerforge-adverge-research.service")
    for line in ("NoNewPrivileges=true", "ProtectSystem=strict",
                 "ProtectHome=read-only", "StateDirectory=peerforge",
                 "Restart=on-failure", "WantedBy=multi-user.target"):
        assert line in unit, line
    assert "ADVERGE_CONFIG=" in unit
    assert "ADVERGE_STATE_DIR=" in unit
    # The recipe must not claim a service the tree does not ship.
    assert "ExecStart=" in unit and "peerforge serve" in unit


def test_the_documentation_states_the_honest_boundaries():
    doc = _read("README.md")
    for phrase in ("not a runtime dependency", "loopback", "ADVERGE_CONFIG",
                   "ADVERGE_ALLOW_REMOTE_BIND", "reverse proxy"):
        assert phrase.lower() in doc.lower(), phrase
    # PART 425: the trust-plane gate is a deployment act, stated as one.
    assert "verify_trust_plane.py --require-read-only" in doc
    assert "fails to start" in doc
    assert "WRITABLE" in doc and "READ_ONLY" in doc
    # The three shipped surfaces it points at must be named, not implied.
    assert "python3 -m gui.backend.main" in doc
    assert "packaging/deb/peerforge-adverge-research.service" in doc


def test_the_product_tree_does_not_import_the_deployment_recipe():
    """A recipe that product code imported would be a runtime dependency."""
    offenders = []
    for base in ("adverge", "gui", "peerforge"):
        for path in (ROOT / base).rglob("*.py"):
            text = path.read_text(encoding="utf-8", errors="replace")
            if re.search(r"^\s*(from|import)\s+deploy\b", text, re.M):
                offenders.append(str(path.relative_to(ROOT)))
    assert not offenders, offenders
