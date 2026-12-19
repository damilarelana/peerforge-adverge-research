"""CHK-1104..CHK-1111 — PART 335: a price for the harness that reports nothing.

A subscription CLI reports no tokens, so a per-million rate has nothing to
multiply. The operator can declare what one call costs instead. The record keeps
`tokens_*: None` — it never invents a count — and carries the declared amount so
a ceiling can use it.

Run: python3 -m pytest -q tests/test_part335_flat_cost.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from adverge.agents.registry import RegistryError, load_registry
from adverge.budget.limits import OVER_BUDGET, REASON_COST
from adverge.budget.usage import ACCOUNTED, UNACCOUNTED, flat_cost, summarise
from adverge.subsystems.cost_tracker import CostTracker

STUB = """#!/bin/sh
prompt=$(cat)
case "$prompt" in
  *"PHASE: CRITIQUE"*) echo "NO_OBJECTIONS"
     echo "CHECKED: # draft from $PEERFORGE_HARNESS for the rate limiter"; exit 0 ;;
esac
echo "# draft from $PEERFORGE_HARNESS for the rate limiter"
"""


# ── T-335-01..03 — the record and the summary ─────────────────────────────


def test_t335_01_flat_cost_has_a_price_and_no_tokens():
    """CHK-1104. A declared price is accounted; the token fields stay None."""
    record = flat_cost("harness", 0.5, agent_id="a1")
    assert record.state == ACCOUNTED
    assert record.cost_usd == 0.5
    assert record.tokens_in is None and record.tokens_out is None
    assert "flat cost declared" in record.detail


def test_t335_02_summary_counts_flat_records_as_priced():
    """CHK-1104. Three flat calls at $0.5 are $1.50 and zero tokens."""
    summary = summarise([flat_cost("harness", 0.5) for _ in range(3)])
    assert summary["state"] == ACCOUNTED
    assert summary["cost_state"] == ACCOUNTED
    assert summary["cost_usd"] == 1.5
    assert summary["tokens_in"] == 0 and summary["tokens_out"] == 0
    assert summary["priced_records"] == 3


def test_t335_03_flat_and_token_records_add_up_and_report_partial():
    """CHK-1104. A mixed run totals what was priced and says it is mixed."""
    from adverge.budget.usage import accounted as token_record

    summary = summarise([flat_cost("harness", 0.25), token_record("harness", 10, 10)])
    assert summary["cost_state"] == "partial"
    assert summary["cost_usd"] == 0.25
    assert summary["state"] == ACCOUNTED


# ── T-335-04..05 — the declaration is validated ───────────────────────────


def _registry(tmp: Path, extra: str) -> object:
    path = tmp / "agents.yaml"
    path.write_text("agents:\n  - id: a1\n    harness: hermes\n    command: \"true\"\n"
                    + extra, encoding="utf-8")
    return load_registry(None, path=path)


def test_t335_04_registry_reads_a_positive_price():
    """CHK-1105. A valid price lands on the spec and in the payload."""
    with tempfile.TemporaryDirectory() as tmp:
        registry = _registry(Path(tmp), "    cost_per_call_usd: 0.05\n")
    spec = registry.require("hermes")
    assert spec.cost_per_call_usd == 0.05
    assert spec.to_dict()["cost_per_call_usd"] == 0.05


def test_t335_05_registry_refuses_a_bad_price():
    """CHK-1105. Zero, negative, boolean, NaN, infinity and strings are refused."""
    for bad in ("0", "-1", "true", ".nan", ".inf", "abc"):
        with tempfile.TemporaryDirectory() as tmp:
            with pytest.raises(RegistryError) as caught:
                _registry(Path(tmp), "    cost_per_call_usd: %s\n" % bad)
        assert "cost_per_call_usd" in str(caught.value)


# ── T-335-06..09 — through the engine ─────────────────────────────────────

FLAT = "    cost_per_call_usd: 0.5\n"
PRICED = ("    usage:\n      format: json\n      tokens_in: /u/i\n"
          "      tokens_out: /u/o\n      cost_per_mtok_in: 1.0\n"
          "      cost_per_mtok_out: 1.0\n")
BOTH = ("    usage:\n      format: json\n      tokens_in: /u/i\n"
        "      tokens_out: /u/o\n      cost_per_mtok_in: 1.0\n"
        "      cost_per_mtok_out: 1.0\n    cost_per_call_usd: 0.5\n")

JSON_STUB = """#!/bin/sh
prompt=$(cat)
case "$prompt" in
  *"PHASE: CRITIQUE"*) printf '%s' '{"text": "NO_OBJECTIONS\\nCHECKED: draft from harness for the rate limiter", "u": {"i": 1000000, "o": 0}}'; exit 0 ;;
esac
printf '%s' '{"text": "# draft", "u": {"i": 1000000, "o": 0}}'
"""


def _run(tmp: Path, rows_extra, session: dict, stub: str = STUB):
    from adverge.runner.engine import plan_for, run_plan

    script = tmp / "stub.sh"
    script.write_text(stub, encoding="utf-8")
    script.chmod(0o755)
    extras = rows_extra if isinstance(rows_extra, list) else [rows_extra] * 3
    rows = []
    for index, harness in enumerate(("hermes", "pi", "opencode"), 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n%s"
                    % (index, harness, script, extras[index - 1]))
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
    tracker = CostTracker("t335")
    result = run_plan("t335", "Write a short note.", config=cfg,
                      session_config=dict({"mode": "swarm_convergence"}, **session),
                      plan=plan_for("swarm_convergence"), root=tmp, cost_tracker=tracker)
    return result, tracker


def test_t335_06_a_flat_price_can_be_capped():
    """CHK-1106. $0.50 a call against a $1.00 ceiling stops after two."""
    with tempfile.TemporaryDirectory() as tmp:
        result, tracker = _run(Path(tmp), FLAT, {"max_cost_usd": 1.0})
    assert result["status"] == "failed"
    assert result["halted_reason"] == REASON_COST
    assert result["budget"]["state"] == OVER_BUDGET
    assert round(tracker.cost, 6) == 1.0


def test_t335_07_a_flat_price_is_recorded_without_a_ceiling():
    """CHK-1107. Six calls at $0.50 is $3.00 and not one invented token."""
    with tempfile.TemporaryDirectory() as tmp:
        result, tracker = _run(Path(tmp), FLAT, {})
    assert result["status"] == "completed"
    summary = tracker.usage_state()
    assert round(summary["cost_usd"], 6) == 3.0
    assert summary["tokens_in"] == 0 and summary["tokens_out"] == 0
    assert summary["records"] == 6


def test_t335_08_a_mixed_registry_can_still_be_capped():
    """CHK-1108. One flat harness and two priced ones: the ceiling is allowed."""
    with tempfile.TemporaryDirectory() as tmp:
        result, _tracker = _run(Path(tmp), [FLAT, PRICED, PRICED],
                                {"max_cost_usd": 0.75}, stub=JSON_STUB)
    assert result.get("error") != "cost_rate_missing"
    assert result["status"] in ("failed", "completed")


def test_t335_09_neither_declaration_still_refuses():
    """CHK-1108. No rates and no per-call price is still unpriceable."""
    with tempfile.TemporaryDirectory() as tmp:
        result, tracker = _run(Path(tmp), "", {"max_cost_usd": 1.0})
    assert result["error"] == "cost_rate_missing"
    assert "cost per call" in result["detail"]
    assert tracker.cost == 0.0


def test_t335_10_a_usage_block_wins_over_a_flat_price():
    """CHK-1109. Measured tokens and a flat price never both charge."""
    with tempfile.TemporaryDirectory() as tmp:
        _result, tracker = _run(Path(tmp), BOTH, {}, stub=JSON_STUB)
    summary = tracker.usage_state()
    # 6 calls x 1M tokens x $1/M = $6.00 from tokens, not 6 x $0.50 = $3.00.
    assert round(summary["cost_usd"], 6) == 6.0
    assert summary["tokens_in"] == 6000000
