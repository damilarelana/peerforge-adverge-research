#!/usr/bin/env python3
"""End-to-end mini pipeline across the five promoted modules."""

from __future__ import annotations

import tempfile
from pathlib import Path

from adverge.inference.benchmarks import AgentXBenchmark
from adverge.phases.agent_spawner import spawn_agent
from adverge.security.authorization import AuthorizationGate
from adverge.subsystems.session_log import SessionLog
from adverge.swarm.swarm_graph import SwarmGraphBuilder


def test_authorize_spawn_log_swarm_benchmark():
    with tempfile.TemporaryDirectory() as tmp:
        task = Path(tmp)

        # 1. Authorize a scoped task.
        gate = AuthorizationGate(task)
        gate.grant("example.org", "lab", ["no prod"], "ticket-1", "alice")
        scope = gate.require()
        assert scope.authorized and scope.scope == "lab"

        # 2. Spawn an agent that writes a draft.
        result = spawn_agent(
            ["python3", "-c", "from pathlib import Path; Path('draft.md').write_text('draft')"],
            cwd=str(task),
            timeout=10,
        )
        assert result.returncode == 0
        assert (task / "draft.md").read_text() == "draft"

        # 3. Record the run in the session log.
        log = SessionLog("e2e", task / "session.jsonl")
        log.append("message", {"role": "user", "content": "draft it"})
        log.append("tool_call", {"id": "c1", "name": "spawn", "arguments": {}})
        log.append("tool_result", {"tool_call_id": "c1", "content": "ok"})
        assert [m.role for m in log.derive_messages()] == ["user", "assistant", "tool"]

        # 4. Build the descriptive swarm graph.
        builder = SwarmGraphBuilder("e2e", {})
        a = builder.add_node("a1", "draft A", [scope.target], [], {})
        b = builder.add_node("a2", "draft B", [scope.target], [], {})
        graph = builder.finalize()
        assert graph.clusters[0]["members"] == sorted([a, b])
        assert builder.get_graph_json()["stats"]["cluster_count"] == 1

        # 5. Validate the benchmark contract without inventing metrics.
        bench = AgentXBenchmark({}).run(
            measurements={
                "kv_cache_hit_rate": 0.95,
                "tool_speculation_hit_rate": 0.5,
                "ttft_p90_ms": 2.5,
                "throughput_tok_s": 150.0,
            }
        )
        assert bench["available"] is True
        assert bench["metrics"]["ttft_p90_ms"] == 2.5
