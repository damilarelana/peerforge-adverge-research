"""W5: the integral BatchRunner — per-item scope, retries, aggregation.

The runner is the layer the capability contract reports as ``integral``. These
tests use a fake item call so the contract is exercised without a model call:
independent items, one scope per attempt, retry then quarantine, accepted
artifacts aggregated, partial success named.
"""
from __future__ import annotations

import json

from adverge.orchestration import capabilities
from adverge.orchestration.batch import (INTEGRAL, BatchItem, BatchRunner,
                                         plan)


def _runner(tmp_path, outcomes, *, attempts=2):
    calls = []

    def run_one(item, attempt, scope):
        calls.append((item.index, attempt))
        outcome = outcomes[item.index]
        if isinstance(outcome, list):
            outcome = outcome[min(attempt - 1, len(outcome) - 1)]
        if outcome is True:
            return True, str(tmp_path / "items" / ("%03d" % item.index) / "artifact.md"), ""
        return False, "", "item %d failed" % item.index

    runner = BatchRunner(task_id="t1", task_dir=tmp_path, mode="swarm_batch",
                         run_one=run_one, max_attempts=attempts)
    return runner, calls


def test_plan_is_unchanged(tmp_path):
    assert plan([1, 2, 3], size=2) == {"batches": [[1, 2], [3]], "count": 2,
                                       "items": 3}


def test_every_item_gets_a_scope_and_an_accepted_artifact(tmp_path):
    runner, _calls = _runner(tmp_path, {0: True, 1: True})
    summary = runner.run([BatchItem(0, "one"), BatchItem(1, "two")])

    assert summary["accepted"] == 2 and summary["partial"] is False
    assert summary["artifacts"] == [
        str(tmp_path / "items" / "000" / "artifact.md"),
        str(tmp_path / "items" / "001" / "artifact.md")]
    assert (tmp_path / "batch" / "summary.json").exists()
    for index in (0, 1):
        scope = next((tmp_path / "items" / ("%03d" % index) / "invocations").iterdir())
        assert (scope / "summary.json").exists()
        assert json.loads((scope / "summary.json").read_text(
            encoding="utf-8"))["ok"] is True


def test_a_failed_item_is_retried_then_accepted(tmp_path):
    runner, calls = _runner(tmp_path, {0: [False, True]})
    summary = runner.run([BatchItem(0, "one")])

    assert calls == [(0, 1), (0, 2)]
    assert summary["items"][0]["status"] == "accepted"
    assert summary["items"][0]["attempts"] == 2


def test_an_exhausted_item_is_quarantined_not_dropped(tmp_path):
    runner, calls = _runner(tmp_path, {0: False})
    summary = runner.run([BatchItem(0, "one")])

    assert calls == [(0, 1), (0, 2)]
    assert summary["quarantined"] == 1 and summary["accepted"] == 0
    assert summary["items"][0]["status"] == "quarantined"
    # Both attempts keep a handoff.
    scopes = sorted((tmp_path / "items" / "000" / "invocations").iterdir())
    assert len(scopes) == 2
    assert all((scope / "handoff.json").exists() for scope in scopes)


def test_partial_success_is_named(tmp_path):
    runner, _calls = _runner(tmp_path, {0: True, 1: False})
    summary = runner.run([BatchItem(0, "one"), BatchItem(1, "two")])

    assert summary["accepted"] == 1 and summary["quarantined"] == 1
    assert summary["partial"] is True
    assert [row["status"] for row in summary["items"]] == ["accepted", "quarantined"]


def test_the_capability_reports_the_layer_as_integral(tmp_path):
    assert INTEGRAL is True
    row = capabilities.row("batch")
    assert row["available"] is True
    assert row["integral"] is True
    assert "BatchRunner" in row["reason"]
