"""Conjecture reports cannot claim truth from a finite search (handoff C1)."""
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

from adverge import conjecture


def test_a_verified_counterexample_requires_a_witness_and_recheck():
    bad = conjecture.ConjectureReport(
        statement="All primes are odd", status="counterexample_verified",
        evidence={"conclusion": "false"})
    assert conjecture.validate(bad)["ok"] is False
    good = conjecture.ConjectureReport(
        statement="All primes are odd", status="counterexample_verified",
        evidence={"witness": "2", "verified_by": "recompute.py",
                  "conclusion": "false"})
    assert conjecture.validate(good)["ok"] is True


def test_a_bounded_search_cannot_be_reported_as_true():
    report = conjecture.ConjectureReport(
        statement="All n satisfy P(n)", status="bounded_check",
        searched_domain="1 <= n <= 1000",
        evidence={"conclusion": "true"}, reproducible_command="python check.py")
    check = conjecture.validate(report)
    assert check["ok"] is False
    assert any("cannot conclude" in error for error in check["errors"])


def test_formal_proof_requires_a_named_checker():
    bad = conjecture.ConjectureReport(
        statement="P", status="formally_verified", evidence={"proof": "lean proof"})
    assert conjecture.validate(bad)["ok"] is False
    good = conjecture.ConjectureReport(
        statement="P", status="formally_verified",
        evidence={"proof": "theorem p : P", "checker": "lean4"})
    assert conjecture.validate(good)["ok"] is True


def test_open_status_is_allowed_but_cannot_say_true():
    report = conjecture.ConjectureReport(
        statement="P", status="open_or_inconclusive",
        evidence={"conclusion": "true"})
    assert conjecture.validate(report)["ok"] is False
    clean = conjecture.ConjectureReport(statement="P")
    assert conjecture.validate(clean)["ok"] is True


def test_unknown_status_is_refused():
    assert conjecture.validate({"statement": "P", "status": "probably_true"})["ok"] is False
