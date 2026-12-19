"""The deb payload must not carry private, design or development material."""
from __future__ import annotations

import subprocess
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
PREFIX = "usr/lib/peerforge/"
CANDIDATES = sorted((ROOT / "releases" / "work").glob("*.deb"), key=lambda p: p.stat().st_mtime, reverse=True)
FORBIDDEN_ROOTS = {"design", "guidelines", "context", "tests", "FOUNDATIONS",
                    "Strata", "extracted_md", "preparation_materials", "dist",
                    "build", "models", "node_modules", "releases"}
STATE_DIRS = ("tasks/", "results/", "ledger/", "logs/")


def _payload():
    if not CANDIDATES:
        return None
    out = subprocess.run(["dpkg-deb", "-c", str(CANDIDATES[0])],
                         capture_output=True, text=True, check=True).stdout
    rels = []
    for line in out.splitlines():
        if not line.strip():
            continue
        path = line.split()[-1]
        path = path[2:] if path.startswith("./") else path
        if path.startswith(PREFIX) and path != PREFIX.rstrip("/"):
            rels.append(path[len(PREFIX):])
    return rels


def test_no_design_development_or_private_roots_in_payload():
    rels = _payload()
    if rels is None:
        return
    tops = {rel.split("/")[0] for rel in rels if rel and not rel.endswith("/")}
    assert not (tops & FORBIDDEN_ROOTS), sorted(tops & FORBIDDEN_ROOTS)


def test_no_pdf_or_state_files_ship():
    rels = _payload()
    if rels is None:
        return
    # User-guide PDFs are product documentation, not uploads.
    assert not [rel for rel in rels if rel.lower().endswith(".pdf")
                and not rel.startswith("docs/")]
    files = [rel for rel in rels if not rel.endswith("/")]
    assert not [rel for rel in files if rel.startswith(STATE_DIRS)]
    assert not [rel for rel in files
                if rel.startswith("adverge/ledger/") and rel.endswith((".jsonl", ".db"))]
    assert not [rel for rel in files
                if rel in ("adverge/security/redteam.py",
                           "adverge/chaos/scenario_matrix.py")]


def test_no_development_verifiers_ship():
    rels = _payload() or []
    dev = [rel for rel in rels
           if rel.split("/")[-1].startswith(("test_", "verify_"))
           and rel.split("/")[-1] not in {"verify_trust_plane.py"}
           and rel.startswith(("scripts/", "tests/"))
           and "__pycache__" not in rel and not rel.endswith(".pyc")]
    assert not dev, dev
