"""Absolute path: /opt/peerforge

Budget ledger suite: 7 real tests covering allocation defaults, the
4-agent envelope, fail-closed overdraw with named budgets, release
semantics and serialisation round-trips.
"""

from __future__ import annotations

import pytest

from adverge.config.budgets import (
    DEFAULT_TOKEN_CAP,
    DEFAULT_VRAM_MB,
    GLOBAL_AGENT_CAP,
    SUBSYSTEMS,
    BudgetLedger,
    BudgetOverdrawError,
)


def test_budgets_twelve_subsystems_with_envelope_defaults():
    ledger = BudgetLedger()
    assert len(SUBSYSTEMS) == 12
    assert ledger.agent_cap == 4
    assert GLOBAL_AGENT_CAP == 4
    assert ledger.token_cap == DEFAULT_TOKEN_CAP
    assert ledger.vram_mb_cap == DEFAULT_VRAM_MB == 8192
    state = ledger.to_dict()
    assert sum(state["tokens_per_subsystem"].values()) <= ledger.token_cap
    assert sum(state["vram_mb_per_subsystem"].values()) <= ledger.vram_mb_cap


def test_budgets_consume_tracks_balances():
    ledger = BudgetLedger()
    receipt = ledger.consume("research", tokens=100, agents=1, vram_mb=64, time_ms=500)
    assert ledger.total_used_tokens() == 100
    assert ledger.total_used_agents() == 1
    assert ledger.total_used_vram_mb() == 64
    assert receipt["subsystem_tokens"] == ledger.to_dict()["tokens_per_subsystem"]["research"] - 100


def test_budgets_agent_overdraw_names_envelope_and_keeps_state():
    ledger = BudgetLedger()
    ledger.consume("dx", agents=4)
    with pytest.raises(BudgetOverdrawError, match="agents"):
        ledger.consume("research", agents=1)
    assert ledger.total_used_agents() == 4


def test_budgets_token_overdraw_names_subsystem_budget():
    ledger = BudgetLedger()
    state = ledger.to_dict()
    quota = state["tokens_per_subsystem"]["docs"]
    with pytest.raises(BudgetOverdrawError, match=r"tokens\[docs\]"):
        ledger.consume("docs", tokens=quota + 1)
    assert ledger.total_used_tokens() == 0


def test_budgets_vram_and_time_overdraw_are_fail_closed():
    ledger = BudgetLedger()
    state = ledger.to_dict()
    with pytest.raises(BudgetOverdrawError, match=r"vram\[chaos\]"):
        ledger.consume("chaos", vram_mb=state["vram_mb_per_subsystem"]["chaos"] + 1)
    with pytest.raises(BudgetOverdrawError, match=r"time\[chaos\]"):
        ledger.consume("chaos", time_ms=state["time_ms_per_subsystem"]["chaos"] + 1)
    assert ledger.total_used_vram_mb() == 0
    assert ledger.total_used_time_ms() == 0


def test_budgets_release_and_over_release():
    ledger = BudgetLedger()
    ledger.consume("collab", agents=2, vram_mb=100)
    ledger.release("collab", agents=1, vram_mb=40)
    assert ledger.total_used_agents() == 1
    assert ledger.total_used_vram_mb() == 60
    with pytest.raises(ValueError):
        ledger.release("collab", agents=5)


def test_budgets_serialisation_round_trip_with_validation():
    ledger = BudgetLedger()
    ledger.consume("security", tokens=50, agents=1)
    clone = BudgetLedger.from_dict(ledger.to_dict())
    assert clone.to_dict() == ledger.to_dict()
    with pytest.raises(ValueError):
        BudgetLedger.from_dict({"token_cap": 10})
    tampered = ledger.to_dict()
    tampered["agent_cap"] = 8
    with pytest.raises(ValueError):
        BudgetLedger.from_dict(tampered)
    with pytest.raises(ValueError):
        BudgetLedger().consume("not-a-subsystem", tokens=1)
