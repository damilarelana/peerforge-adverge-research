"""CHK-109..112: eval discipline (PART 280 §280.13)."""

from __future__ import annotations

from adverge.integrity.eval_discipline import (
    canonical_metric_for_scoring,
    freeze_hypothesis,
    is_independent_sample,
    verify_hypothesis_frozen,
)


def test_chk109_missing_canonical_refuses():
    assert canonical_metric_for_scoring({}) is None
    assert canonical_metric_for_scoring({"canonical_metric": 0.5}) == 0.5


def test_chk110_best_checkpoint_excluded():
    assert is_independent_sample({"from_best_checkpoint": True}) is False
    assert is_independent_sample({}) is True


def test_chk111_freeze_verify_true(tmp_path):
    freeze_hypothesis(tmp_path, "h1", "text")
    assert verify_hypothesis_frozen(tmp_path, "h1", "text") is True


def test_chk112_mutation_detected(tmp_path):
    freeze_hypothesis(tmp_path, "h1", "text")
    assert verify_hypothesis_frozen(tmp_path, "h1", "changed") is False
