"""CHK-105..108: CDR classification (PART 280 §280.13)."""

from __future__ import annotations

from pathlib import Path

from adverge.integrity.cdr import classify

BASE_PASS = {"pytest": 0, "coverage_line": 0.9, "coverage_branch": 0.8,
             "canary_all_failed": True, "mypy_exit": 0, "ruff_exit": 0}


def test_chk105_clean_pass():
    out = classify(dict(BASE_PASS))
    assert (out.cdr, out.runnable_invalid) == (0.0, False)


def test_chk106_probe_fail_marks_invalid():
    out = classify(dict(BASE_PASS, pipeline_probe_passed=False))
    assert (out.cdr, out.runnable_invalid, out.cdr_reasons) == (1.0, True, ["pipeline_wiring"])


def test_chk107_base_fail_is_plain_fail():
    out = classify(dict(BASE_PASS, pytest=1))
    assert (out.cdr, out.runnable_invalid) == (0.0, False)


def test_chk108_refusal_predicate():
    # W6 materialised the RSI layer; the refusal predicate still skips a
    # probe-invalid run, and the layer now declares itself.
    from adverge.orchestration import rsi

    assert Path("adverge/orchestration/rsi.py").exists()
    assert rsi.INTEGRAL is True
    out = classify(dict(BASE_PASS, pipeline_probe_passed=False))
    assert out.runnable_invalid is True  # scorer must skip when True
