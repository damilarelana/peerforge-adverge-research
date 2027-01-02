"""The winner's-curse gate: an accepted edit must survive re-evaluation."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adverge.orchestration import rsi


def _trial_files(tmp_path, scores, *, accept_scores=None):
    """A run_trial that writes one artifact per trial; measure reads the score."""
    state = {"measure_plan": list(scores), "artifact": {}}

    def run_trial(trial, scope):
        path = tmp_path / ("trial-%03d.md" % trial.index)
        path.write_text("artifact %d" % trial.index, encoding="utf-8")
        state["artifact"][trial.index] = str(path)
        return {"artifact": str(path), "knowledge": "trial %d" % trial.index}

    def measure(payload, trial):
        return state["measure_plan"][trial.index - 1]

    return run_trial, measure, state


def test_without_revalidation_the_runner_keeps_its_old_behaviour(tmp_path):
    run_trial, measure, _ = _trial_files(tmp_path, [1.0, 1.5, 1.2])
    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial, measure=measure,
        max_trials=3, accept_at=0.1).run(
        [rsi.Trial(index=i, description="d") for i in (1, 2, 3)])
    assert summary["revalidation"]["enabled"] is False
    assert [row["status"] for row in summary["results"]] == [
        "baseline", "accepted", "rejected"]
    assert summary["accepted"] == 1 and summary["best"] == 1.5


def test_a_stable_candidate_is_retained(tmp_path):
    run_trial, measure, _ = _trial_files(tmp_path, [1.0, 1.5])

    def revalidate(artifact, payload):
        return ([1.0, 1.02] if "trial-001" in artifact
                else [1.52, 1.54, 1.50])

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial, measure=measure,
        max_trials=2, accept_at=0.1, revalidate=revalidate).run(
        [rsi.Trial(index=i, description="d") for i in (1, 2)])
    accepted = summary["results"][1]
    assert accepted["status"] == "accepted"
    assert accepted["revalidation"]["status"] == "retained"
    assert summary["revalidation"]["retained"] == 1
    assert summary["revalidation"]["noisy"] == 0


def test_a_noisy_candidate_is_not_retained(tmp_path):
    run_trial, measure, _ = _trial_files(tmp_path, [1.0, 1.15])

    def revalidate(artifact, payload):
        return ([1.00, 1.02] if "trial-001" in artifact
                else [1.01, 1.03])

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial, measure=measure,
        max_trials=2, accept_at=0.1, revalidate=revalidate).run(
        [rsi.Trial(index=i, description="d") for i in (1, 2)])
    row = summary["results"][1]
    assert row["status"] == "noisy"
    assert row["accepted"] is False
    assert summary["accepted"] == 0
    assert summary["best"] == 1.0, "a noisy candidate must not move the best"
    assert summary["revalidation"]["noisy"] == 1


def test_a_candidate_that_loses_on_re_evaluation_is_worse_not_better(tmp_path):
    run_trial, measure, _ = _trial_files(tmp_path, [1.0, 1.15])

    def revalidate(artifact, payload):
        return ([1.0, 1.02] if "trial-001" in artifact else [0.90, 0.92])

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial, measure=measure,
        max_trials=2, accept_at=0.1, revalidate=revalidate).run(
        [rsi.Trial(index=i, description="d") for i in (1, 2)])
    assert summary["results"][1]["status"] == "worse"
    assert summary["best"] == 1.0


def test_a_broken_reference_fails_closed(tmp_path):
    run_trial, measure, _ = _trial_files(tmp_path, [1.0, 1.5])

    def revalidate(artifact, payload):
        raise RuntimeError("provider unavailable")

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial, measure=measure,
        max_trials=2, accept_at=0.1, revalidate=revalidate).run(
        [rsi.Trial(index=i, description="d") for i in (1, 2)])
    assert summary["results"][0]["revalidation"]["status"] == "unavailable"
    assert summary["results"][1]["status"] == "unverified"
    assert summary["accepted"] == 0
    assert summary["revalidation"]["unverified"] == 1


def test_a_short_revalidation_sample_is_refused_not_averaged(tmp_path):
    run_trial, measure, _ = _trial_files(tmp_path, [1.0, 1.5])

    def revalidate(artifact, payload):
        return [1.5]  # one measurement carries no standard error

    summary = rsi.RSIRunner(
        task_id="t", task_dir=tmp_path, run_trial=run_trial, measure=measure,
        max_trials=2, accept_at=0.1, revalidate=revalidate).run(
        [rsi.Trial(index=i, description="d") for i in (1, 2)])
    assert summary["accepted"] == 0
    assert summary["results"][1]["status"] == "unverified"


def test_measurement_summary_reports_absence_not_zero():
    empty = rsi.measurement_summary([])
    assert empty == {"n": 0, "mean": None, "se": None, "stdev": None}
    one = rsi.measurement_summary([2.0])
    assert one["n"] == 1 and one["se"] is None
    two = rsi.measurement_summary([1.0, 3.0])
    assert two["n"] == 2 and two["mean"] == 2.0
    assert abs(two["se"] - 1.0) < 1e-6, "stdev(1,3)=sqrt(2); se=sqrt(2)/sqrt(2)=1"


def test_compare_revalidation_is_explicit_about_the_noise_band():
    retained = rsi.compare_revalidation([2.0, 2.1], [1.0, 1.1])
    assert retained["accept"] is True and retained["status"] == "retained"
    noisy = rsi.compare_revalidation([1.05, 1.06], [1.00, 1.06])
    assert noisy["accept"] is False and noisy["status"] == "noisy"
    worse = rsi.compare_revalidation([0.8, 0.82], [1.0, 1.02])
    assert worse["status"] == "worse"
    unverified = rsi.compare_revalidation([1.5], [1.0, 1.1])
    assert unverified["status"] == "unverified" and unverified["accept"] is False


def test_research_adapter_publishes_the_baseline_when_nothing_is_accepted(tmp_path, monkeypatch):
    from adverge.modes import swarm_rsi

    def fake_pre_generate(sub_id, description, category, config, force=False, options=None):
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# report", encoding="utf-8")
        # identical metrics: trial 2 can never clear the margin
        return {"research": {"phase": "completed",
                              "report": {"path": str(report), "claims": 1,
                                          "sources_cited": 1, "gaps": 0}}}

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_rsi.run_swarm_rsi(
        "rsi-baseline", "investigate",
        {"modes": {"swarm_rsi": {"max_trials": 2}}},
        {"category": "general"}, pre_generate_fn=fake_pre_generate)
    assert result["rsi"]["accepted"] == 0
    assert result["published_status"] == "baseline"
    assert (tmp_path / "rsi-baseline" / "final" / "stage_output.md").is_file()


def test_research_adapter_opt_in_revalidation_runs_repeats(tmp_path, monkeypatch):
    from adverge.modes import swarm_rsi

    calls = []

    def fake_pre_generate(sub_id, description, category, config, force=False, options=None):
        calls.append(sub_id)
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# report", encoding="utf-8")
        deep = (options or {}).get("depth") == "deep"
        return {"research": {"phase": "completed",
                              "report": {"path": str(report),
                                          "claims": 3 if deep else 1,
                                          "sources_cited": 3 if deep else 1,
                                          "gaps": 0}}}

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_rsi.run_swarm_rsi(
        "rsi-reval", "investigate",
        {"modes": {"swarm_rsi": {"max_trials": 2}}},
        {"category": "general", "revalidate_runs": 2},
        pre_generate_fn=fake_pre_generate)
    repeats = [call for call in calls if "_reval_" in call]
    assert len(repeats) >= 4, "reference and candidate must each be re-measured"
    assert result["rsi"]["revalidation"]["enabled"] is True
    assert result["rsi"]["revalidation"]["retained"] >= 1
