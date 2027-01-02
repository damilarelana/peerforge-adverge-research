"""v9.2 conformance: progressive filter, paper gate, CLM, memory, wikiskill, purge, STE, RCH."""

from __future__ import annotations

import pytest

from adverge.filters.progressive_filter import run_filter
from adverge.paper.slop_measures import evaluate
from adverge.clm.lifecycle import edit_hash, transition, ledger_line
from adverge.memory.memory_manager import MemoryBudget, RetentionPolicy, run_maintenance
from adverge.wikiskill.three_layer import compose
from adverge.repl_runner.wiring import propose
from adverge.subsystems.critique_validator import ste_compliance_score, validate_critique
from adverge.agent_pool.validator import validate_pool
from adverge.integrity import harness_trust
from adverge.config.validator import validate_config
from adverge.rch.verify_bridge import route


def test_filter_disabled_restores_v91():
    out = run_filter("anything", mode="generate", enabled=False)
    assert out == {"layers": [], "rejected": False, "intensity": 1, "cache_hit": False}


def test_filter_deterministic_and_cached():
    cache: dict = {}
    a = run_filter("hello world content here yes indeed", mode="verify", cache=cache)
    b = run_filter("hello world content here yes indeed", mode="verify", cache=cache)
    assert b["cache_hit"] is True
    assert a["rejected"] == b["rejected"]


def test_filter_rejects_empty():
    assert run_filter("   ", mode="generate")["rejected"] is True


def test_gate_skips_non_paper():
    assert evaluate("x", "code") == {"ran": False, "status": "skipped", "measures": {}, "revision_kept": False}


def test_gate_scores_paper():
    out = evaluate("Method and result with data [1].", "scientific_paper")
    assert out["ran"] is True and "M1" in out["measures"]


def test_clm_hash_and_transition():
    assert len(edit_hash(b"abc")) == 64
    assert transition("queued", "running")["ok"] is True
    assert transition("kept", "running")["ok"] is False
    line = ledger_line("t1", "queued", "d" * 64)
    assert '"task_id":"t1"' in line


def test_memory_maintenance():
    policy = RetentionPolicy({"research": 30})
    assert policy.days_for("unknown") == 30
    budget = MemoryBudget(100)
    assert budget.consume(200)["ok"] is False
    out = run_maintenance({"retention_days": {"research": 30}}, 100, [{"id": "a", "kind": "research", "created_day": 0}])
    assert out["expired"] == ["a"]


def test_wikiskill_unknown_last():
    out = compose([{"claim_class": "unknown", "t": 1}, {"claim_class": "evidence", "t": 2}])
    assert out["layer2"][0]["claim_class"] == "evidence"


def test_react_wiring():
    assert propose("lookup", "orchestrator")["ok"] is True
    assert propose("nope", "orchestrator")["ok"] is False


def test_ste_never_blocks():
    assert ste_compliance_score("") == {"ok": True, "score": 0.0, "error": "measurement_failed"}
    assert validate_critique("Do this now.")["ok"] is True


def test_purge_gates():
    assert validate_pool(["prime-agent"])["ok"] is True
    retired = harness_trust.RETIRED_NAMES
    assert validate_pool([retired[1]])["ok"] is False
    assert validate_config({"agent_pool": {"names": [retired[2]]}})["ok"] is False


def test_rch_bridge():
    assert route("/nope", {})["ok"] is False
    assert route("/tirx/history", {"history": [1]}) == {"ok": True, "history": [1]}
