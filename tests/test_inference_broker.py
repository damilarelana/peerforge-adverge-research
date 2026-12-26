"""Q20: one-card serialization and queue telemetry without a new engine."""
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

from adverge.decision.backends import FakeBackend
from adverge.decision.broker import InferenceBroker
from adverge.decision.contract import Question


def test_broker_runs_and_reports_queue_telemetry(tmp_path):
    broker = InferenceBroker(lock_path=tmp_path / "lock")
    backend = FakeBackend([{"answer": "yes", "confidence": 0.9}])
    result = broker.run(backend, "state", [Question("yesno", "Q?")])
    assert result["ok"] is True
    assert result["broker"] == "shared_file_lock"
    assert result["queue_wait_seconds"] >= 0
    assert result["total_seconds"] >= result["queue_wait_seconds"]


def test_an_already_held_lock_is_a_typed_timeout(tmp_path):
    broker = InferenceBroker(lock_path=tmp_path / "lock", timeout=0.05)
    backend = FakeBackend([{"answer": "yes", "confidence": 0.9}])
    with broker.lease(timeout=1):
        result = broker.run(backend, "state", [Question("yesno", "Q?")],
                            timeout=0.05)
    assert result["ok"] is False
    assert result["reason"] == "inference_broker_lock_timeout"


def test_broker_does_not_add_authority(tmp_path):
    broker = InferenceBroker(lock_path=tmp_path / "lock")
    backend = FakeBackend([{"answer": "accept", "confidence": 0.99}])
    result = broker.run(backend, "state", [Question("yesno", "Q?")])
    assert all(row["advisory"] and not row["authorized_action"]
               for row in result["results"])
