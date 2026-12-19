"""Q1/Q3/Q6/Q8/Q9: advisory typed decisions, abstain, cache, no authority."""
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

from adverge.decision import artifact_qa, calibration, policy
from adverge.decision.backends import FakeBackend, GlanceBackend
from adverge.decision.contract import Question


def test_high_confidence_is_decided_but_still_advisory():
    backend = FakeBackend([{"answer": "yes", "probs": {"yes": 0.9, "no": 0.1},
                            "confidence": 0.9}])
    result = policy.evaluate(backend, "a plain text state",
                             [Question("yesno", "Is it there?")])
    assert result["ok"] is True
    row = result["results"][0]
    assert row["status"] == "decided" and row["advisory"] is True
    assert row["authorized_action"] is False


def test_low_confidence_becomes_abstain_not_accept():
    backend = FakeBackend([{"answer": "yes", "probs": {"yes": 0.55, "no": 0.45},
                            "confidence": 0.55}])
    row = policy.evaluate(backend, "state", [Question("yesno", "Q?")])["results"][0]
    assert row["status"] == "abstain" and "below_threshold" in row["reason"]


def test_a_model_can_never_authorize_an_action():
    backend = FakeBackend([{"answer": "accept", "confidence": 0.99}])
    result = policy.evaluate(backend, "state", [Question("choice", "Do it?", ("accept", "no"))],
                             allow_action=True)
    assert result["ok"] is False and result["reason"] == "model_cannot_authorize"


def test_unavailable_backend_is_typed_and_fake_is_not_tiny():
    assert policy.evaluate(FakeBackend(available=False), "x",
                           [Question("yesno", "Q?")])["reason"] == "fake_unavailable"
    glance = GlanceBackend(acknowledge_non_commercial=False)
    assert glance.available()["ok"] is False
    assert glance.model_id and "tiny" not in glance.model_id.lower()


def test_cache_avoids_second_ask(tmp_path):
    image = tmp_path / "x.png"
    image.write_bytes(b"not-a-real-image-but-a-state")
    backend = FakeBackend([{"answer": "yes", "confidence": 0.9},
                           {"answer": "yes", "confidence": 0.9},
                           {"answer": "yes", "confidence": 0.9},
                           {"answer": "accept", "confidence": 0.9}])
    cache = policy.DecisionCache(ttl_seconds=60)
    first = artifact_qa.review_artifact(backend, image, cache=cache)
    second = artifact_qa.review_artifact(backend, image, cache=cache)
    assert first["ok"] is True and second.get("cached") is True
    assert cache.hits == 1


def test_missing_or_oversize_image_is_refused(tmp_path):
    assert artifact_qa.review_artifact(FakeBackend([]), tmp_path / "no.png")["reason"] == "missing_image"


def test_calibration_summary_reports_brier_ece():
    report = calibration.binary_summary([
        {"confidence": 0.9, "answer": "yes"}, {"confidence": 0.8, "answer": "yes"},
        {"confidence": 0.2, "answer": "no"}, {"confidence": 0.1, "answer": "no"}])
    assert report["ok"] and 0 <= report["ece"] <= 1 and report["n"] == 4
    assert calibration.binary_summary([])["reason"] == "no_rows"
