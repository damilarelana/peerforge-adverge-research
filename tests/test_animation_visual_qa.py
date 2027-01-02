"""G8: optional perceptual frame review via the decision contract."""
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

from adverge import animation_visual_qa
from adverge.decision.backends import FakeBackend


def _answers(conf=0.9):
    return [{"answer": "yes", "confidence": conf},
            {"answer": "yes", "confidence": conf},
            {"answer": "yes", "confidence": conf},
            {"answer": "accept", "confidence": conf}]


def test_frames_are_reviewed_and_advisory(tmp_path):
    frames = []
    for index in range(2):
        path = tmp_path / ("frame-%d.png" % index)
        path.write_bytes(b"png-state")
        frames.append(path)
    backend = FakeBackend(_answers() * 2)
    report = animation_visual_qa.review_frames(backend, frames, "the penguin")
    assert report["ok"] is True
    assert report["frames_reviewed"] == 2
    assert report["advisory"] is True and report["authorized_action"] is False
    assert "not a visual-quality guarantee" in report["caveat"]


def test_low_confidence_is_reported_as_abstain_not_pass(tmp_path):
    frame = tmp_path / "frame.png"
    frame.write_bytes(b"png-state")
    report = animation_visual_qa.review_frames(
        FakeBackend(_answers(0.4)), [frame], "the bicycle")
    assert report["status"] == "reviewed_with_abstain"
    assert report["abstained"] == 4


def test_missing_frame_is_unavailable_not_a_pass(tmp_path):
    report = animation_visual_qa.review_frames(
        FakeBackend(_answers()), [tmp_path / "missing.png"])
    assert report["ok"] is False and report["status"] == "unavailable"


def test_contradictory_answers_are_inconsistent_not_a_pass(tmp_path):
    frame = tmp_path / "frame.png"
    frame.write_bytes(b"png-state")
    answers = [{"answer": "yes", "confidence": 0.99},
               {"answer": "yes", "confidence": 0.99},
               {"answer": "yes", "confidence": 0.99},
               {"answer": "regenerate", "confidence": 0.99}]
    report = animation_visual_qa.review_frames(
        FakeBackend(answers), [frame], "the bicycle")
    assert report["status"] == "inconsistent"
    assert report["inconsistent"] is True
