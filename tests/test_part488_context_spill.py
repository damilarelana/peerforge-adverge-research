"""PART 488 — the context spill fires before the window saturates, and counts it.

INV-5133 compacts at 85% of the window. The operator's observation is that quality
falls away around 70%, so a spill that waits for 85% fires after the damage. These
tests pin the thresholds, the block size, the counters, and the two things a spill
must never do: lose a ref/constraint carrier, or delete bytes it cannot produce
again.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _repo_root():
    here = Path(__file__).resolve()
    for candidate in here.parents:
        if (candidate / "design").is_dir() and (candidate / "development").is_dir():
            return candidate
    return here.parents[1]


CHECKOUT = _repo_root()
APP = Path(__file__).resolve().parents[1]      # development/code
sys.path.insert(0, str(APP))

from adverge.core import context_offload  # noqa: E402
from adverge.runner import context_spill  # noqa: E402


def _turns(count: int, words: int = 5) -> list:
    text = " ".join(["evidence objection receipt ledger plan"] * words)
    return [{"role": "user" if i % 2 == 0 else "assistant",
             "content": "turn %d %s" % (i, text)} for i in range(count)]


def test_the_default_threshold_is_the_quality_knee_not_the_hard_limit():
    assert context_spill.DEFAULT_THRESHOLD == 0.70
    assert context_spill.DEFAULT_THRESHOLD < 0.85, (
        "INV-5133's 85% fires after the observed quality knee")
    assert context_spill.MIN_THRESHOLD <= context_spill.DEFAULT_THRESHOLD <= context_spill.MAX_THRESHOLD


def test_a_threshold_outside_the_band_is_clamped_not_obeyed(tmp_path):
    low = context_spill.ContextSpill(1024, threshold=0.01, spill_dir=tmp_path)
    high = context_spill.ContextSpill(1024, threshold=5.0, spill_dir=tmp_path)
    assert low.counters.threshold == context_spill.MIN_THRESHOLD
    assert high.counters.threshold == context_spill.MAX_THRESHOLD


def test_nothing_spills_while_the_window_fits(tmp_path):
    spill = context_spill.ContextSpill(8192, spill_dir=tmp_path)
    for message in _turns(3, words=5):
        report = spill.add(message)
    assert report["blocks_spilled"] == 0
    assert report["first_spill_ratio"] is None
    assert report["tokens_held"] == report["tokens_offered"]


def test_the_first_spill_fires_at_the_threshold_not_after_it(tmp_path):
    spill = context_spill.ContextSpill(2048, threshold=0.70, spill_dir=tmp_path)
    first = None
    for message in _turns(400):
        report = spill.add(message)
        if first is None and report["blocks_spilled"]:
            first = report["first_spill_ratio"]
    assert first is not None
    assert 0.70 <= first < 0.80, "the spill must land just over the threshold, not far past it"


def test_the_peak_never_reaches_the_hard_limit(tmp_path):
    spill = context_spill.ContextSpill(2048, threshold=0.70, spill_dir=tmp_path)
    for message in _turns(400):
        spill.add(message)
    report = spill.report()
    assert report["peak_ratio"] < 0.80
    assert report["tokens_held"] < 2048


def test_every_block_is_written_and_can_be_read_back(tmp_path):
    spill = context_spill.ContextSpill(2048, spill_dir=tmp_path)
    for message in _turns(60):
        spill.add(message)
    files = sorted(tmp_path.glob("*.json"))
    assert files, "a spill that writes nothing is a deletion with a counter"
    assert len(files) == spill.counters.blocks_spilled
    total = 0
    for path in files:
        block = json.loads(path.read_text(encoding="utf-8"))
        assert block["session"] and block["window"] == 2048
        assert block["messages"], "an empty block would be a no-op spill"
        total += len(block["messages"])
    assert total > 0


def test_a_carrier_is_never_spilled(tmp_path):
    """Refs and constraints survive; the spill reports being blocked instead."""
    constraint = "never recommend an unfunded programme"
    spill = context_spill.ContextSpill(2048, spill_dir=tmp_path,
                                       constraints=[constraint])
    messages = [
        {"role": "system", "content": "planner"},
        {"role": "user", "content": "tool_result_ref:%s size=9000 summary=raw" % ("a" * 64)},
        {"role": "user", "content": constraint},
    ]
    # Fill the window with carrier-only turns: every candidate is protected.
    filler = " raw output that would spill if it were not a carrier" * 20
    messages += [{"role": "assistant",
                  "content": ("tool_result_ref:%s size=9000 summary=raw" % ("b" * 64)) + filler}
                 for _ in range(20)]
    for message in messages:
        spill.add(message)
    report = spill.report()
    assert report["blocks_spilled"] == 0
    assert report["blocked_by_carriers"] >= 1
    assert any(constraint in str(m.get("content")) for m in spill.messages)


def test_a_constraint_in_a_normal_turn_is_kept(tmp_path):
    constraint = "the deadline is the first of the month"
    spill = context_spill.ContextSpill(2048, spill_dir=tmp_path,
                                       constraints=[constraint])
    spill.add({"role": "system", "content": "planner"})
    spill.add({"role": "user", "content": "note: " + constraint})
    for message in _turns(60):
        spill.add(message)
    assert any(constraint in str(m.get("content")) for m in spill.messages), (
        "CONST-3: a spill may lose prose, never a constraint")


def test_the_report_carries_the_three_counters(tmp_path):
    spill = context_spill.ContextSpill(2048, spill_dir=tmp_path)
    for message in _turns(60):
        spill.add(message)
    report = spill.report()
    for key in ("blocks_spilled", "tokens_spilled", "first_spill_ratio"):
        assert key in report, key
    assert report["blocks_spilled"] >= 1
    assert report["tokens_spilled"] > 0
    assert report["spilled_bytes"] > 0


def test_the_measurement_script_runs_and_compares():
    proc = subprocess.run(
        [sys.executable, str(APP / "scripts" / "context_measurement.py"),
         "--compare", "--turns", "120", "--window", "4096", "--json"],
        capture_output=True, text=True, timeout=300, cwd=str(APP))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout)
    late = payload["reports"]["0.85"]
    early = payload["reports"]["0.7"]
    assert early["first_spill_ratio"] < late["first_spill_ratio"]
    assert early["first_spill_ratio"] < 0.80
    assert late["first_spill_ratio"] >= 0.85
