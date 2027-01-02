"""The integral RSI layer: trial handoff, measurement, bounded knowledge."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adverge.orchestration import rsi


def _trial(index: int) -> rsi.Trial:
    return rsi.Trial(index=index, description="improve quality", strategy="s%d" % index)


def test_a_trial_without_an_artifact_is_failed_not_accepted(tmp_path):
    def run_trial(trial, scope):
        return {"knowledge": "claim only"}

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial,
        measure=lambda payload, trial: 1.0, max_trials=1).run([_trial(1)])
    assert summary["status"] == "failed"
    assert summary["accepted"] == 0
    row = summary["results"][0]
    assert row["status"] == "failed" and "no artifact" in row["error"]
    assert list((tmp_path / "rsi" / "trials" / "001").rglob("handoff.json"))


def test_improvement_needs_a_higher_measured_score(tmp_path):
    scores = {1: 0.10, 2: 0.20, 3: 0.15}

    def run_trial(trial, scope):
        path = tmp_path / "rsi" / ("%03d.md" % trial.index)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("artifact %d" % trial.index, encoding="utf-8")
        return {"artifact": str(path), "knowledge": "score moved",
                "score": scores[trial.index]}

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial,
        measure=lambda payload, trial: payload["score"], max_trials=3,
        accept_at=0.02).run([_trial(1), _trial(2), _trial(3)])
    assert [row["status"] for row in summary["results"]] == [
        "baseline", "accepted", "rejected"]
    assert summary["baseline"] == 0.10
    assert summary["best"] == 0.20
    assert summary["accepted"] == 1
    assert summary["improved"] is True
    for index in (1, 2, 3):
        trial_dir = tmp_path / "rsi" / "trials" / ("%03d" % index)
        assert (trial_dir / "result.json").is_file()
        assert list(trial_dir.rglob("handoff.json"))
        assert (trial_dir / "invocations").is_dir()


def test_a_non_finite_measurement_is_a_failure(tmp_path):
    def run_trial(trial, scope):
        path = tmp_path / "a.md"
        path.write_text("x", encoding="utf-8")
        return {"artifact": str(path), "knowledge": "bad measure"}

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial,
        measure=lambda payload, trial: float("nan"), max_trials=1).run([_trial(1)])
    assert summary["status"] == "failed"
    assert summary["results"][0]["status"] == "failed"
    assert "not finite" in summary["results"][0]["error"]


def test_knowledge_is_bounded_and_the_summary_is_written(tmp_path):
    def run_trial(trial, scope):
        path = tmp_path / "b.md"
        path.write_text("x", encoding="utf-8")
        return {"artifact": str(path), "knowledge": "y" * 5000}

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial,
        measure=lambda payload, trial: 1.0, max_trials=1).run([_trial(1)])
    knowledge = Path(summary["knowledge_path"]).read_text(encoding="utf-8")
    assert len(knowledge) < 2000
    assert "No transcript" in knowledge
    stored = json.loads((tmp_path / "rsi" / "summary.json").read_text())
    assert stored["trials"] == 1


def test_the_layer_declares_integral():
    assert rsi.INTEGRAL is True


def test_the_capability_row_measures_the_layer():
    from adverge.orchestration import capabilities

    row = capabilities.row("rsi")
    assert row["available"] is True
    assert row["integral"] is True
    assert row["entry"] in ("adverge.modes.swarm_rsi:run",
                             "adverge.modes.swarm_rsi:run_swarm_rsi")


def test_a_deterministic_quality_score_is_a_measurement(tmp_path):
    from adverge.orchestration.rsi import score_verification

    artifact = tmp_path / "draft.md"
    artifact.write_text("artifact", encoding="utf-8")
    assert score_verification({"quality_score": 80}, str(artifact)) >= 80
