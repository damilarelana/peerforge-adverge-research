"""C4/C5: absent proof tools are unavailable; the canvas never overclaims."""
from __future__ import annotations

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge import conjecture_artifacts, proof_adapters


def test_absent_tools_are_unavailable_not_proofs():
    if any(proof_adapters.discover().values()):
        return
    result = proof_adapters.run_checker("lean", "theorem p : True := trivial")
    assert result["status"] == "unavailable"


def test_unknown_tool_is_refused():
    assert proof_adapters.run_checker("nope", "")["status"] == "error"


def test_a_conjecture_figure_is_self_contained_and_valid():
    row = conjecture_artifacts.build({
        "statement": "Every positive integer is even",
        "status": "counterexample_verified",
        "searched_domain": "1..3",
        "evidence": {"witness": 1, "verified_by": "recompute.py"},
    }, "task-1")
    assert row["valid"] is True
    assert row["mime"] == "image/svg+xml"
    assert "counterexample_verified" in row["svg"]
    assert "Every positive integer is even" in row["svg"]
    assert "http://" not in row["svg"].replace("http://www.w3.org/2000/svg", "")
    assert "not a proof" in row["svg"]
