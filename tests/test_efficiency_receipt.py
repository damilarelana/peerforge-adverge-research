"""Quality-gated efficiency receipt (contract ``adverge-efficiency-receipt/1``)."""
from __future__ import annotations

import json
from pathlib import Path

from adverge import efficiency_receipt as efficiency


def _task(tmp_path: Path, *, rows=None, result=None, output="answer " * 20,
          verification=None) -> Path:
    task = tmp_path / "task"
    (task / "final").mkdir(parents=True)
    (task / "final" / "stage_output.md").write_text(output, encoding="utf-8")
    if rows is not None:
        ledger = task / "calls.jsonl"
        with ledger.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row) + "\n")
    payload = {"task_id": "task", "mode": "swarm_solo", "status": "completed",
               "final_output": "final/stage_output.md"}
    if result:
        payload.update(result)
    (task / "result.json").write_text(json.dumps(payload), encoding="utf-8")
    if verification is not None:
        (task / "verification_result.json").write_text(
            json.dumps(verification), encoding="utf-8")
    return task


def _rows():
    return [
        {"calls": 1, "tokens": {"input": 10, "output": 5}, "cost": 0.01,
         "latency_ms": 100, "status": "ok"},
        {"calls": 2, "tokens": {"input": 20, "output": 10}, "cost": 0.02,
         "latency_ms": 200, "status": "ok"},
    ]


def test_provider_measured_accepted_receipt(tmp_path):
    task = _task(tmp_path, rows=_rows(), verification={"accepted": True, "quality_score": 0.9})
    receipt = efficiency.summarize(task)
    assert receipt["accepted"] is True
    assert receipt["delivered"] is True
    assert receipt["quality"]["state"] == "verified"
    assert receipt["quality"]["score"] == 0.9
    assert receipt["resources"]["calls"] == 3
    assert receipt["resources"]["tokens"] == {"input": 30, "output": 15, "total": 45}
    assert receipt["resources"]["usage_state"] == "provider"
    assert receipt["resources"]["cost_usd"] == 0.03
    assert receipt["resources"]["cost_state"] == "accounted"
    assert receipt["efficiency"]["tokens_per_accepted"] == 45
    assert receipt["efficiency"]["cost_per_accepted"] == 0.03
    assert receipt["output"]["chars"] == len("answer " * 20)


def test_unverified_is_not_accepted_and_has_no_accepted_ratio(tmp_path):
    task = _task(tmp_path, rows=_rows())
    receipt = efficiency.summarize(task)
    assert receipt["accepted"] is None
    assert receipt["delivered"] is True
    assert receipt["quality"]["state"] == "unverified"
    assert receipt["efficiency"]["tokens_per_accepted"] is None
    assert receipt["efficiency"]["tokens_per_delivered"] == 45
    assert receipt["efficiency"]["basis"] == "unverified"


def test_failed_status_is_not_accepted(tmp_path):
    task = _task(tmp_path, rows=_rows(), result={"status": "failed"})
    receipt = efficiency.summarize(task)
    assert receipt["accepted"] is False
    assert receipt["delivered"] is False
    assert receipt["quality"]["state"] == "failed"
    assert receipt["efficiency"]["tokens_per_delivered"] is None
    assert receipt["efficiency"]["tokens_per_accepted"] is None


def test_unreported_tokens_are_null_not_zero(tmp_path):
    task = _task(tmp_path, rows=[
        {"calls": 1, "tokens": None, "cost": None, "status": "ok"},
    ], verification={"accepted": True})
    receipt = efficiency.summarize(task)
    assert receipt["accepted"] is True
    assert receipt["resources"]["tokens"] is None
    assert receipt["resources"]["usage_state"] == "unreported"
    assert receipt["resources"]["cost_usd"] is None
    assert receipt["resources"]["cost_state"] == "unaccounted"
    assert receipt["efficiency"]["tokens_per_accepted"] is None


def test_malformed_ledger_line_is_counted_not_fatal(tmp_path):
    task = _task(tmp_path, rows=_rows(), verification={"accepted": True})
    with (task / "calls.jsonl").open("a", encoding="utf-8") as handle:
        handle.write("not json\n")
    receipt = efficiency.summarize(task)
    assert receipt["resources"]["ledger_unreadable_rows"] == 1
    assert receipt["resources"]["tokens"]["total"] == 45


def test_quality_regression_is_rejected(tmp_path):
    base = _task(tmp_path / "base", rows=_rows(), verification={"accepted": True})
    cand = _task(tmp_path / "cand", rows=_rows(), verification={"accepted": False})
    comparison = efficiency.compare(efficiency.summarize(cand), efficiency.summarize(base))
    assert comparison["quality"] == "worse"
    assert comparison["verdict"] == "quality_regression"


def test_lower_tokens_at_same_quality_is_an_improvement(tmp_path):
    base = _task(tmp_path / "base", rows=_rows(), verification={"accepted": True})
    cand = _task(tmp_path / "cand", rows=_rows()[:1], verification={"accepted": True})
    comparison = efficiency.compare(efficiency.summarize(cand), efficiency.summarize(base))
    assert comparison["quality"] == "same"
    assert comparison["resource"] == "lower"
    assert comparison["verdict"] == "improvement"


def test_write_and_cli_gates(tmp_path, capsys):
    task = _task(tmp_path, rows=_rows(), verification={"accepted": True})
    path = efficiency.write(task)
    assert path == task / "efficiency.json"
    assert json.loads(path.read_text(encoding="utf-8"))["accepted"] is True
    assert efficiency.main([str(task)]) == 0
    assert efficiency.main([str(task), "--require-accepted"]) == 0
    other = _task(tmp_path / "other", rows=_rows(), verification={"accepted": True})
    assert efficiency.main([str(other), "--baseline", str(task),
                            "--require-non-inferior"]) == 2
    capsys.readouterr()
