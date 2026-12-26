"""CHK-1078..CHK-1086 — PART 332: a declared rate, a measured cost, a cap.

A cost is computed only from tokens a source reported and a rate the operator
declared. No rate, no cost: `None`, not `0.00`. A ceiling is armed only when
every scheduled harness can be priced, and a ceiling that cannot be priced is a
refusal rather than a guard that never fires.

Run: python3 -m pytest -q tests/test_part332_cost_cap.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from adverge.budget.extract import parse, validate_spec
from adverge.budget.limits import (
    OVER_BUDGET,
    REASON_COST,
    RunBudget,
)
from adverge.budget.usage import ACCOUNTED, UNACCOUNTED, summarise
from adverge.subsystems.cost_tracker import CostTracker

PRICED = {"format": "json",
          "tokens_in": "/u/i", "tokens_out": "/u/o",
          "cost_per_mtok_in": 3.0, "cost_per_mtok_out": 15.0}
UNPRICED = {"format": "json", "tokens_in": "/u/i", "tokens_out": "/u/o"}


# ── T-332-01..04 — the rate and the arithmetic ─────────────────────────────


def test_t332_01_cost_is_tokens_times_the_declared_rate():
    """CHK-1078. 1M in at $3/M and 2M out at $15/M is $33."""
    record = parse('{"u": {"i": 1000000, "o": 2000000}}', validate_spec(PRICED))
    assert record.state == ACCOUNTED
    assert record.cost_usd == 33.0


def test_t332_02_no_rate_means_no_cost_not_zero():
    """CHK-1078. Tokens without a rate are unpriced, and unpriced is not free."""
    record = parse('{"u": {"i": 1000000, "o": 2000000}}', validate_spec(UNPRICED))
    assert record.state == ACCOUNTED
    assert record.cost_usd is None
    summary = summarise([record])
    assert summary["cost_state"] == UNACCOUNTED
    assert summary["cost_usd"] is None
    assert summary["priced_records"] == 0


def test_t332_03_partial_pricing_is_reported_as_partial():
    """CHK-1078. One priced record and one unpriced record is not a total."""
    priced = parse('{"u": {"i": 1000000, "o": 0}}', validate_spec(PRICED))
    unpriced = parse('{"u": {"i": 5, "o": 5}}', validate_spec(UNPRICED))
    summary = summarise([priced, unpriced])
    assert summary["cost_state"] == "partial"
    assert summary["cost_usd"] == 3.0
    assert summary["priced_records"] == 1


def test_t332_04_rates_are_validated():
    """CHK-1079. A rate is a finite, non-negative number of dollars."""
    for bad in (-1, True, float("nan"), float("inf"), "3.0"):
        with pytest.raises(ValueError):
            validate_spec(dict(PRICED, cost_per_mtok_in=bad))
    zero = validate_spec(dict(PRICED, cost_per_mtok_out=0))
    assert zero["cost_per_mtok_out"] == 0.0


# ── T-332-05..07 — the ceiling ─────────────────────────────────────────────


def test_t332_05_cost_ceiling_trips_on_measured_spend():
    """CHK-1080. Below the line is allowed; at the line is not."""
    budget = RunBudget(max_cost_usd=2.0)
    assert budget.check(1.999) == ""
    assert budget.check(2.0) == REASON_COST
    assert budget.state() == OVER_BUDGET
    assert budget.to_dict()["max_cost_usd"] == 2.0
    assert budget.to_dict()["state"] == OVER_BUDGET


def test_t332_06_a_cost_ceiling_alone_arms_the_budget():
    """CHK-1080. The third limit behaves like the other two."""
    budget = RunBudget.from_session({"max_cost_usd": 0.5})
    assert budget is not None and budget.armed
    assert budget.state() != "unarmed"
    assert RunBudget.from_session({}) is None


def test_t332_07_invalid_cost_ceiling_is_refused():
    """CHK-1080. Zero, negative, bool and NaN are not ceilings."""
    for bad in (0, -1, True, float("nan"), "1.0"):
        with pytest.raises(ValueError):
            RunBudget(max_cost_usd=bad)


# ── T-332-08..11 — through the engine ──────────────────────────────────────

STUB_PRICED = """#!/bin/sh
prompt=$(cat)
case "$prompt" in
  *"PHASE: CRITIQUE"*) printf '%s' '{"text": "NO_OBJECTIONS\\nCHECKED: draft from harness for the rate limiter", "u": {"i": 1000000, "o": 0}}'; exit 0 ;;
esac
printf '%s' '{"text": "# draft", "u": {"i": 1000000, "o": 0}}'
"""

STUB_PLAIN = """#!/bin/sh
prompt=$(cat)
case "$prompt" in
  *"PHASE: CRITIQUE"*) echo "NO_OBJECTIONS"
     echo "CHECKED: # draft from $PEERFORGE_HARNESS for the rate limiter"; exit 0 ;;
esac
echo "# draft from $PEERFORGE_HARNESS for the rate limiter"
"""


def _run(tmp: Path, stub_text: str, usage_block: str, session: dict):
    from adverge.runner.engine import plan_for, run_plan

    script = tmp / "stub.sh"
    script.write_text(stub_text, encoding="utf-8")
    script.chmod(0o755)
    rows = []
    for index, harness in enumerate(("hermes", "pi", "opencode"), 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n%s"
                    % (index, harness, script, usage_block))
    (tmp / "agents.yaml").write_text("agents:\n" + "".join(rows), encoding="utf-8")
    cells = {h: {"llm": "llm-a", "enabled": True, "notes": "", "updated_at": 0.0}
             for h in ("hermes", "pi", "opencode")}
    cfg = {"agent_matrix": {"enabled": True, "revision": 1, "cells": cells, "workflows": {}},
           "agent_membership": {"enabled": True, "max_rounds": 1,
                                "verify_command": "sh -c 'exit 0'",
                                "loss_policy": {"on_degrade": "ask",
                                                "auto_continue_when": "last_agent_standing",
                                                "quorum_floor_source": "mode_minimum",
                                                "quorum_floor": 2,
                                                "allow_last_agent_standing": True}},
           "routing_overrides": {"providers": []}}
    tracker = CostTracker("t332")
    result = run_plan("t332", "Write a short note.", config=cfg,
                      session_config=dict({"mode": "swarm_convergence"}, **session),
                      plan=plan_for("swarm_convergence"), root=tmp, cost_tracker=tracker)
    return result, tracker


BLOCK = ("    usage:\n      format: json\n      tokens_in: /u/i\n      tokens_out: /u/o\n"
         "      cost_per_mtok_in: 1.0\n      cost_per_mtok_out: 1.0\n")


def test_t332_08_a_cost_ceiling_stops_the_run_at_the_line():
    """CHK-1081. $1 a call against a $2 ceiling: two calls, then a halt."""
    with tempfile.TemporaryDirectory() as tmp:
        result, tracker = _run(Path(tmp), STUB_PRICED, BLOCK, {"max_cost_usd": 2.0})
    assert result["status"] == "failed"
    assert result["error"] == "budget_halted"
    assert result["halted_reason"] == REASON_COST
    assert result["budget"]["state"] == OVER_BUDGET
    assert tracker.cost == 2.0
    assert tracker.usage_state()["cost_usd"] == 2.0
    assert tracker.usage_state()["cost_state"] == ACCOUNTED


def test_t332_09_no_cost_ceiling_measures_without_stopping():
    """CHK-1082. Pricing without a ceiling reports the cost and runs on."""
    with tempfile.TemporaryDirectory() as tmp:
        result, tracker = _run(Path(tmp), STUB_PRICED, BLOCK, {})
    assert result["status"] == "completed"
    assert "budget" not in result
    assert tracker.cost == 6.0  # 3 generate + 3 critique, $1 each


def test_t332_10_an_unpriceable_ceiling_is_a_refusal_not_a_guard():
    """CHK-1083. A ceiling over a harness with no rates cannot fire, so it refuses."""
    with tempfile.TemporaryDirectory() as tmp:
        result, tracker = _run(Path(tmp), STUB_PLAIN, "", {"max_cost_usd": 2.0})
    assert result["status"] == "failed"
    assert result["error"] == "cost_rate_missing"
    assert sorted(result["harnesses"]) == ["hermes", "opencode", "pi"]
    assert "both rates" in result["detail"]
    assert tracker.cost == 0.0


def test_t332_11_tokens_without_rates_also_refuse_a_ceiling():
    """CHK-1083. A usage block with pointers but no rates is still unpriceable."""
    with tempfile.TemporaryDirectory() as tmp:
        result, _ = _run(Path(tmp), STUB_PRICED,
                         "    usage:\n      format: json\n      tokens_in: /u/i\n"
                         "      tokens_out: /u/o\n", {"max_cost_usd": 2.0})
    assert result["error"] == "cost_rate_missing"
