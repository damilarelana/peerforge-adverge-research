"""C2/C3 slice: bounded falsification and independent witness verification."""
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

from adverge.conjecture import validate
from adverge.conjecture_runner import (bounded_search, report_from_search,
                                       verify_witness)


def test_a_counterexample_is_verified_only_after_recompute():
    report = report_from_search(
        "Every positive integer is even", lambda n: n % 2 == 0,
        [1, 2, 3], "1..3")
    assert report["status"] == "counterexample_verified"
    assert report["evidence"]["witness"] == 1
    assert report["valid"] is True
    assert validate(report)["ok"] is True


def test_a_bounded_search_without_a_witness_is_not_true():
    report = report_from_search(
        "Every n in 1..3 is at most 10", lambda n: n <= 10,
        [1, 2, 3], "1..3")
    assert report["status"] == "bounded_check"
    assert report["evidence"]["conclusion"] == "not_found"
    assert report["valid"] is True


def test_an_assumption_failure_does_not_become_a_verified_counterexample():
    report = report_from_search(
        "Every n is even", lambda n: n % 2 == 0, [1], "1..1",
        assumptions=[lambda n: n > 10])
    assert report["status"] == "bounded_check"
    assert report["evidence"]["reason"] == "assumption_violated"


def test_an_exhausted_search_says_exhausted():
    result = bounded_search(lambda n: n < 5, [1, 2, 3], "1..3")
    assert result.found is False and result.exhausted is True


def test_verify_witness_is_independent_and_returns_a_reason():
    assert verify_witness(lambda n: n % 2 == 0, [], 2)["verified"] is False
    assert verify_witness(lambda n: n % 2 == 0, [], 3)["verified"] is True
