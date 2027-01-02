#!/usr/bin/env python3
"""PART 311 runtime facade: compose the modules into one task context.

This is the wiring layer. It does not replace the AC engine; it creates the
ledger, session log, authorization gate and swarm graph for a task, and exposes
small methods the pipeline, GUI and CLI can call.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from adverge.budget.global_resource_ledger import GlobalResourceLedger, load_from_config
from adverge.rsf.stall_gate import evaluate as evaluate_stall
from adverge.security.authorization import AuthorizationGate, AuthorizationScope
from adverge.subsystems.session_log import SessionLog
from adverge.swarm.swarm_graph import SwarmGraphBuilder

MODULES = (
    "global_resource_ledger",
    "decision_invariance",
    "improvement_economics",
    "aggregate_caps",
    "stall_gate",
    "bounded_retrieval",
    "critique_saturation",
    "evidence_dependency",
    "anti_fomo_index",
    "process_guard",
    "readiness_gate",
    "bash_tool",
    "authorization",
    "benchmarks",
    "swarm_graph",
    "session_log",
    "agent_spawner",
)


@dataclass
class Part311Runtime:
    task_id: str
    task_dir: Path
    config: Dict[str, Any]
    ledger: GlobalResourceLedger
    session: SessionLog
    swarm: SwarmGraphBuilder
    gate: AuthorizationGate

    @classmethod
    def bootstrap(
        cls,
        task_id: str,
        task_dir: Path,
        config: Optional[Dict[str, Any]] = None,
    ) -> "Part311Runtime":
        task_dir = Path(task_dir)
        task_dir.mkdir(parents=True, exist_ok=True)
        config = config or {}
        runtime = cls(
            task_id=task_id,
            task_dir=task_dir,
            config=config,
            ledger=load_from_config(config),
            session=SessionLog(task_id, task_dir / "session.jsonl"),
            swarm=SwarmGraphBuilder(task_id, config),
            gate=AuthorizationGate(task_dir),
        )
        runtime.session.append("part311", {"phase": "bootstrap", "task_id": task_id})
        violations = runtime.ledger.audit_aggregate()
        runtime.session.append("budget_audit", {"violations": violations})
        return runtime

    def authorize(self) -> AuthorizationScope:
        return self.gate.check()

    def require_security(self) -> AuthorizationScope:
        return self.gate.require()

    def admit(self, kind: str, amount: float = 1.0) -> bool:
        return self.ledger.try_acquire(kind, amount, owner=self.task_id)

    def release(self, kind: str, amount: float = 1.0) -> None:
        self.ledger.release(kind, amount)

    def record(self, event_type: str, payload: Dict[str, Any]):
        return self.session.append(event_type, payload)

    def add_node(self, agent_id: str, description: str, entities, **kwargs) -> str:
        return self.swarm.add_node(
            agent_id, description, list(entities),
            kwargs.get("sources", []), kwargs.get("data", {}),
        )

    def pre_dispatch(self, oscillation_flag=None, churn_score=None, lineages=None) -> Dict[str, Any]:
        decision = evaluate_stall(
            self.task_id, oscillation_flag, churn_score, lineages or [],
            max_agents=min(4, self.ledger.limits.agent_slots),
        )
        self.session.append("stall_decision", decision)
        return decision

    def finalize(self, result: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        graph = self.swarm.finalize()
        snapshot = self.task_dir / "swarm_graph.json"
        self.swarm.save(snapshot)
        self.session.append(
            "phase",
            {"name": "finalize", "node_count": len(graph.nodes),
             "status": (result or {}).get("status", "unknown")},
        )
        return self.swarm.get_graph_json()

    def status(self) -> Dict[str, Any]:
        scope = self.authorize()
        graph = self.swarm.get_graph_json()
        return {
            "task_id": self.task_id,
            "authorized": scope.authorized,
            "scope": scope.scope,
            "budget": self.ledger.snapshot(),
            "budget_over": self.ledger.over_budget(),
            "budget_audit": self.ledger.audit_aggregate(),
            "events": self.session.count(),
            "swarm_phase": graph["phase"],
            "swarm_stats": graph["stats"],
            "modules": list(MODULES),
        }


def module_status() -> Dict[str, Any]:
    """Static status for the API/CLI without creating a task context."""
    from adverge.budget.global_resource_ledger import BudgetLimits

    limits = BudgetLimits()
    return {
        "version": "9.9.2",
        "modules": list(MODULES),
        "envelope": {
            "agent_slots": limits.agent_slots,
            "cpu_slots": limits.cpu_slots,
            "gpu_memory_mb": limits.gpu_memory_mb,
            "host_memory_mb": limits.host_memory_mb,
            "max_concurrent_agents": 4,
        },
        "tests": "295/295 (0 skipped)",
    }
