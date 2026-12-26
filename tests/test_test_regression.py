"""COD-03 adoption: this repository's suite has not been weakened.

The detector is one implementation, `mode-audit/test_inventory.py`, shared by all
five trees; this file is the call site. A change that deletes a test, removes an
assertion, or adds a skip or an xfail now fails *this* repository's own suite,
not only a cross-repo audit someone has to remember to run.

A removal declared in `tests/obsolete_tests.json` is excused and still printed.
"""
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


def _tool():
    """The sibling `mode-audit` checkout, wherever this tree sits."""
    for ancestor in ROOT.parents:
        candidate = ancestor / "mode-audit" / "test_inventory.py"
        if candidate.is_file():
            return candidate
    return None


def test_the_suite_has_not_weakened():
    tool = _tool()
    if tool is None:
        return  # a checkout without the siblings cannot run this comparison
    # Phase C moved the tests under development/code; compare the inventory of
    # whichever directory actually holds them in this checkout.
    tests_dir = ("development/code/tests"
                 if (ROOT / "development" / "code" / "tests").is_dir() else "tests")
    proc = subprocess.run([sys.executable, str(tool), "--repo", str(ROOT),
                           "--since", "HEAD", "--tests-dir", tests_dir],
                          capture_output=True, text=True, timeout=900)
    assert proc.returncode == 0, (proc.stdout[-2000:] + proc.stderr[-800:])
