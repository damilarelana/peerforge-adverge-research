#!/usr/bin/env python3
"""Integration tests for the PART 311 modules materialized into the runtime tree.

These import the `adverge.*` paths, not the `design.spec.audits` mirrors, so a
failure here means the materialized copy diverged from the tested reference.
"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from adverge.budget.aggregate_caps import AggregateCaps, audit_aggregate_caps
from adverge.budget.decision_invariance import canonical_bytes
from adverge.budget.global_resource_ledger import (
    BudgetLimits,
    ConfigError,
    GlobalResourceLedger,
)
from adverge.budget.improvement_economics import evaluate as evaluate_economics
from adverge.critique.saturation import is_saturated
from adverge.governance.bounded_retrieval import bounded_top_k
from adverge.knowledge.evidence_dependency import DependencyGraph
from adverge.rsf.stall_gate import build_directives, should_trigger
from adverge.subsystems.bash_tool import bash
from adverge.subsystems.process_guard import spawn_with_process_guard
from adverge.subsystems.readiness_gate import parse_input_files, validate_input_files
from adverge.tools.doctor.anti_fomo_index import generate_index


def test_ledger_enforces_envelope():
    ledger = GlobalResourceLedger()
    assert ledger.try_acquire("agent_slots", 4)
    assert not ledger.try_acquire("agent_slots", 1)
    try:
        GlobalResourceLedger(BudgetLimits(agent_slots=4), config_max_concurrent_agents=5)
    except ConfigError:
        pass
    else:
        raise AssertionError("5 agents must raise ConfigError")


def test_decision_invariance_order():
    assert canonical_bytes({"b": 2, "a": 1}) == canonical_bytes({"a": 1, "b": 2})


def test_bounded_retrieval_k():
    rows = [{"lineage_id": str(i), "relevance_score": i} for i in range(20)]
    assert len(bounded_top_k(rows, k=3)) == 3


def test_anti_fomo_index_deterministic():
    text = "| Idea | Disposition | Reason |\n|---|---|---|\n| Big cluster | REJECTED | 4-agent envelope |\n"
    a, _ = generate_index(text)
    b, _ = generate_index(text)
    assert a == b and len(a) == 1


def test_stall_gate_caps_at_four():
    lineages = [{"lineage_id": f"L{i}", "score_delta": 0.1} for i in range(10)]
    assert len(build_directives(lineages, max_agents=99)) == 4
    assert should_trigger(False, 0.005) is True
    assert should_trigger(None, None) is False


def test_economics_requires_both_deltas():
    assert evaluate_economics(0.01, 0.10, 1.0)["admitted"] is False
    assert evaluate_economics(0.03, 0.06, 1.0)["admitted"] is True


def test_saturation_requires_two_rounds():
    assert is_saturated([0.5, 0.2, 0.1, 0.05]) is True
    assert is_saturated([0.5, 0.2, 0.1]) is False


def test_dependency_transitive_invalidation():
    graph = DependencyGraph()
    graph.add("table", [])
    graph.add("metric", ["table"])
    graph.add("claim", ["metric"])
    assert graph.invalidate("table") == {"table", "metric", "claim"}


def test_aggregate_caps_default():
    assert audit_aggregate_caps(AggregateCaps()) == []


def test_process_guard_timeout_has_flag():
    result = spawn_with_process_guard(
        ["python3", "-c", "import time; time.sleep(5)"], timeout=0.2
    )
    assert result.timed_out is True
    assert result.signal in (15, 9)


def test_bash_tool_echo():
    async def run():
        handle = await bash("printf part311")
        return await handle.wait()

    out = asyncio.run(run())
    assert out["returncode"] == 0
    assert "part311" in out["stdout"]


def test_readiness_input_files():
    with tempfile.TemporaryDirectory() as tmp:
        task = Path(tmp)
        (task / "inputs").mkdir()
        (task / "inputs" / "a.txt").write_text("x")
        (task / "task.md").write_text("GOAL: x\nINPUT_FILES: a.txt, missing.txt\n")
        assert parse_input_files(task / "task.md") == ["a.txt", "missing.txt"]
        assert validate_input_files(task, task / "task.md") == [
            "INPUT_FILES missing from inputs/: missing.txt"
        ]
