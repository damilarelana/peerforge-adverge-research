"""CHK-1058..CHK-1067 — PART 330: the usage seam and the run budget.

Two questions, kept apart:

* what did a run measure? (`adverge/budget/usage.py`) — a record says
  `accounted` or `unaccounted`, and never a zero for "not measured";
* what could a run enforce? (`adverge/budget/limits.py`) — wall clock and call
  count, armed per session, refused when invalid, never defaulted.

The engine tests use the same stub workspace shape as the PART 318 suite, so a
halt is exercised through the real `run_plan`, not a reimplementation of it.

Run: python3 -m pytest -q tests/test_part330_budget.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from adverge.budget.limits import (
    EXHAUSTED,
    EXPIRED,
    REASON_CALLS,
    REASON_WALL,
    UNARMED,
    RunBudget,
)
from adverge.budget.usage import (
    ACCOUNTED,
    UNACCOUNTED,
    UsageRecord,
    from_ollama_response,
    summarise,
    unaccounted,
)
from adverge.subsystems.cost_tracker import CostTracker

STUB = """#!/bin/sh
prompt=$(cat)
printf '%s' "$prompt" > "$STUB_LOG"
case "$prompt" in
  *"PHASE: CRITIQUE"*) echo "NO_OBJECTIONS"
     echo "CHECKED: # draft from $PEERFORGE_HARNESS using $PEERFORGE_MODEL"
     exit 0 ;;
esac
echo "# draft from $PEERFORGE_HARNESS using $PEERFORGE_MODEL"
"""


def _workspace(tmp: Path, harnesses=("hermes", "pi", "opencode")) -> Path:
    script = tmp / "stub.sh"
    script.write_text(STUB, encoding="utf-8")
    script.chmod(0o755)
    rows = []
    for index, harness in enumerate(harnesses, 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n"
                    % (index, harness, script))
    (tmp / "agents.yaml").write_text("agents:\n" + "".join(rows), encoding="utf-8")
    return tmp


def _config(harnesses, max_rounds=3) -> dict:
    cells = {h: {"llm": "llm-a", "enabled": True, "notes": "", "updated_at": 0.0}
             for h in harnesses}
    return {
        "agent_matrix": {"enabled": True, "revision": 1, "cells": cells, "workflows": {}},
        "agent_membership": {
            "enabled": True,
            "max_rounds": max_rounds,
            "verify_command": "sh -c 'exit 0'",
            "loss_policy": {"on_degrade": "ask",
                            "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": "mode_minimum",
                            "quorum_floor": 2, "allow_last_agent_standing": True},
        },
        "routing_overrides": {"providers": [
            {"id": "llm-a", "provider": "deepseek", "model": "deepseek-v4-flash",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"}]},
    }


class FakeProc:
    returncode = 0
    stdout = "# a draft"


# ── T-330-01..06 — the usage seam ───────────────────────────────────────────


def test_t330_01_ollama_counts_are_read():
    """CHK-1058. The two fields the old client dropped become a record."""
    record = from_ollama_response({"prompt_eval_count": 12, "eval_count": 34,
                                   "model": "llama3"}, agent_id="a1")
    assert record.state == ACCOUNTED
    assert (record.tokens_in, record.tokens_out) == (12, 34)
    assert record.agent_id == "a1"
    assert record.extra["model"] == "llama3"
    assert record.as_dict()["state"] == "accounted"


def test_t330_02_a_missing_count_is_partial_not_zero():
    """CHK-1058. One count present is accounted and says which is absent."""
    record = from_ollama_response({"prompt_eval_count": 7})
    assert record.state == ACCOUNTED
    assert record.tokens_out == 0
    assert "eval_count absent" in record.detail


def test_t330_03_no_counts_is_unaccounted():
    """CHK-1058. A reply without counts is unknown, not free."""
    record = from_ollama_response({"response": "hello"})
    assert record.state == UNACCOUNTED
    assert record.tokens_in is None and record.tokens_out is None
    assert "no token counts" in record.detail


def test_t330_04_counts_must_be_real_counts():
    """CHK-1059. Booleans, floats, negatives and strings are absent, not zero."""
    for bad in ({"prompt_eval_count": True, "eval_count": 1},
                {"prompt_eval_count": 1.5, "eval_count": 1},
                {"prompt_eval_count": -3, "eval_count": 1},
                {"prompt_eval_count": "12", "eval_count": 1}):
        record = from_ollama_response(bad)
        # The good count survives; the bad one is named as absent.
        assert record.state == ACCOUNTED, bad
        assert record.tokens_in == 0, bad
        assert "prompt_eval_count absent" in record.detail, bad
    # With no valid count at all, nothing is accounted.
    both_bad = from_ollama_response({"prompt_eval_count": True, "eval_count": "x"})
    assert both_bad.state == UNACCOUNTED


def test_t330_05_summary_distinguishes_accounted_from_unaccounted():
    """CHK-1059. Aggregation keeps the distinction and names its sources."""
    empty = summarise([])
    assert empty == {"state": UNACCOUNTED, "records": 0, "accounted_records": 0,
                     "partial": False, "sources": [], "tokens_in": 0, "tokens_out": 0,
                     # PART 332 added the cost fields; an unpriced run is None, not 0.
                     "cost_state": "unaccounted", "cost_usd": None, "priced_records": 0}
    mixed = summarise([from_ollama_response({"prompt_eval_count": 5, "eval_count": 5}),
                       unaccounted("harness", "no usage block")])
    assert mixed["state"] == ACCOUNTED
    assert mixed["records"] == 2 and mixed["accounted_records"] == 1
    assert mixed["partial"] is True
    assert mixed["sources"] == ["ollama"]
    assert (mixed["tokens_in"], mixed["tokens_out"]) == (5, 5)


def test_t330_06_cost_tracker_records_usage_without_faking_it():
    """CHK-1060. A tracker with no record says unaccounted; one record counts."""
    tracker = CostTracker("t330")
    assert tracker.summary()["usage"]["state"] == UNACCOUNTED
    tracker.record_usage(from_ollama_response({"prompt_eval_count": 3, "eval_count": 4}))
    summary = tracker.summary()
    assert summary["usage"]["state"] == ACCOUNTED
    assert summary["usage"]["tokens_in"] == 3
    assert summary["tokens"] == 7  # the seam feeds the legacy counter too
    tracker.record_usage(unaccounted("harness", "no usage block"))
    assert tracker.summary()["usage"]["partial"] is True


# ── T-330-07..12 — the budget object ───────────────────────────────────────


def test_t330_07_no_session_limits_means_no_budget():
    """CHK-1061. Unarmed is a state, not an unlimited budget."""
    assert RunBudget.from_session({}) is None
    assert RunBudget.from_session(None) is None
    unarmed = RunBudget()
    assert unarmed.armed is False
    assert unarmed.state() == UNARMED
    assert unarmed.check() == ""


def test_t330_08_invalid_limits_are_refused_not_clamped():
    """CHK-1061. A negative ceiling that becomes no ceiling is the bug."""
    for bad in (-1, 0, True, "10", float("nan"), float("inf")):
        with pytest.raises(ValueError):
            RunBudget(max_wall_seconds=bad)
    for bad in (0, -2, True, 1.5, "3"):
        with pytest.raises(ValueError):
            RunBudget(max_agent_calls=bad)
    with pytest.raises(ValueError):
        RunBudget.from_session({"max_agent_calls": 0})


def test_t330_09_call_ceiling_trips_at_the_limit():
    """CHK-1062. The Nth call is allowed; the N+1th is not."""
    budget = RunBudget(max_agent_calls=2)
    assert budget.check() == ""
    budget.charge()
    assert budget.check() == ""
    budget.charge()
    assert budget.check() == REASON_CALLS
    assert budget.state() == EXHAUSTED
    assert budget.to_dict()["calls"] == 2
    # The reason is sticky: the run cannot resume by not asking again.
    assert budget.check() == REASON_CALLS


def test_t330_10_wall_clock_trips_on_a_monotonic_clock():
    """CHK-1062. Time is read from one clock, so a test can drive it."""
    now = [100.0]
    budget = RunBudget(max_wall_seconds=10, clock=lambda: now[0])
    assert budget.check() == ""
    now[0] += 9.5
    assert budget.check() == ""
    now[0] += 0.6
    assert budget.check() == REASON_WALL
    assert budget.state() == EXPIRED
    assert budget.to_dict()["elapsed_s"] == 10.1


def test_t330_11_both_limits_report_which_one_tripped():
    """CHK-1062. Calls win when both are exceeded, and the reason says so."""
    now = [0.0]
    budget = RunBudget(max_wall_seconds=1, max_agent_calls=1, clock=lambda: now[0])
    budget.charge()
    now[0] = 5.0
    assert budget.check() == REASON_CALLS


# ── T-330-12..15 — through the engine ──────────────────────────────────────


def _run(tmp: Path, session: dict, spawn, harnesses=("hermes", "pi", "opencode")):
    from adverge.runner.engine import plan_for, run_plan

    tmp.mkdir(parents=True, exist_ok=True)
    _workspace(tmp, harnesses)
    return run_plan("t330", "Write a short note.", config=_config(harnesses),
                    session_config=dict(session, mode="swarm_convergence"),
                    plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp)


def test_t330_12_call_ceiling_halts_the_run(monkeypatch):
    """CHK-1063. One call allowed, three cells queued: the run stops at one."""
    calls = []

    def spawn(*args, **kwargs):
        calls.append(args[0].harness)
        return FakeProc()

    with tempfile.TemporaryDirectory() as tmp:
        result = _run(Path(tmp), {"max_agent_calls": 1}, spawn)
    assert result["status"] == "failed"
    assert result["run_class"] == "halted"
    assert result["error"] == "budget_halted"
    assert result["halted_reason"] == REASON_CALLS
    assert result["budget"]["state"] == EXHAUSTED
    assert len(calls) == 1


def test_t330_13_wall_clock_halts_the_run():
    """CHK-1063. A slow spawn past the ceiling stops the next one."""
    import time

    calls = []

    def spawn(*args, **kwargs):
        calls.append(args[0].harness)
        # Long enough that the first cell is certain to start: a 10 ms ceiling
        # raced the interpreter's own start-up on a loaded machine, so the run
        # halted before spawning anything and the check failed for a reason that
        # had nothing to do with the invariant it tests.
        time.sleep(0.5)
        return FakeProc()

    with tempfile.TemporaryDirectory() as tmp:
        result = _run(Path(tmp), {"max_wall_seconds": 0.3}, spawn)
    assert result["status"] == "failed"
    assert result["halted_reason"] == REASON_WALL
    assert result["budget"]["state"] == EXPIRED
    assert len(calls) == 1


def test_t330_14_invalid_session_limit_is_a_refusal(monkeypatch):
    """CHK-1064. A bad ceiling fails the run before any spawn."""
    calls = []

    def spawn(*args, **kwargs):
        calls.append(1)
        return FakeProc()

    with tempfile.TemporaryDirectory() as tmp:
        result = _run(Path(tmp), {"max_agent_calls": 0}, spawn)
    assert result["status"] == "failed"
    assert result["error"] == "budget_invalid"
    assert "max_agent_calls" in result["detail"]
    assert calls == []


def test_t330_15_no_budget_runs_exactly_as_before():
    """CHK-1065. Without a limit the engine's behaviour is unchanged."""
    calls = []

    def spawn(*args, **kwargs):
        calls.append(1)
        return FakeProc()

    with tempfile.TemporaryDirectory() as tmp:
        result = _run(Path(tmp), {}, spawn)
    assert result["status"] == "completed"
    assert "budget" not in result
    assert len(calls) >= 3
