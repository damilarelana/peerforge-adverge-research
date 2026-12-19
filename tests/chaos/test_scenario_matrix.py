#!/usr/bin/env python3
"""tests/chaos/test_scenario_matrix.py — regression tests for the chaos matrix.

Absolute path: tests/chaos/test_scenario_matrix.py.
"""

import json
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


ROOT = _repo_root(2)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.chaos.scenario_matrix import SCENARIOS, run_all


def test_registry_size():
    assert len(SCENARIOS) >= 40, "matrix shrank: %d" % len(SCENARIOS)


def test_ids_unique():
    ids = [s[0] for s in SCENARIOS]
    assert len(ids) == len(set(ids)), "duplicate scenario ids"


def test_oracles_callable():
    for sid, target, fault, oracle in SCENARIOS:
        assert callable(oracle), sid
        assert sid and target and fault, sid


def test_run_all_zero_fail(tmp_path):
    log = str(tmp_path / "chaos.jsonl")
    summary = run_all(log_path=log)
    assert summary["failed"] == 0, summary
    assert summary["passed"] == summary["total"] == len(SCENARIOS)


def test_log_replays_zero_fail():
    log = ROOT / "development" / "code" / "workspace" / "chaos_execution_log.jsonl"
    assert log.exists(), "execution log missing; run scenario_matrix.py"
    fails = [json.loads(line) for line in log.read_text(
        encoding="utf-8").splitlines() if json.loads(line)["result"] == "FAIL"]
    assert fails == [], fails
