#!/usr/bin/env python3
"""Tests for the five reconstructed spec modules (PART 156/139/149/9.x/16)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from adverge.inference.benchmarks import AgentXBenchmark
from adverge.phases.agent_spawner import spawn_agent
from adverge.security.authorization import AuthorizationGate
from adverge.subsystems.session_log import SessionLog
from adverge.swarm.swarm_graph import SwarmGraphBuilder


def test_authorization_parses_real_scope_file():
    with tempfile.TemporaryDirectory() as tmp:
        gate = AuthorizationGate(Path(tmp))
        gate.grant("example.org", "lab", ["no prod"], "ticket-1", "alice")
        scope = gate.check()
        assert scope.authorized is True
        assert scope.scope == "lab"
        assert scope.target == "example.org"
        assert scope.restrictions == ["no prod"]
        assert scope.granted_by == "alice"


def test_authorization_missing_file_is_denied():
    with tempfile.TemporaryDirectory() as tmp:
        scope = AuthorizationGate(Path(tmp)).check()
        assert scope.authorized is False
        assert scope.scope == "unknown"


def test_authorization_does_not_match_lab_inside_a_word():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "security" / "scope.md"
        path.parent.mkdir()
        path.write_text("AUTHORIZED\nSCOPE: collaboration\nTARGET: x\n", encoding="utf-8")
        # "collaboration" is not a known scope token; it must not be read as "lab".
        assert AuthorizationGate(Path(tmp)).check().scope == "authorized_target"


def test_benchmark_without_backend_is_unavailable_not_faked():
    result = AgentXBenchmark({}).run()
    assert result["available"] is False
    assert "backend" in result["reason"]


def test_benchmark_accepts_injected_measurements():
    result = AgentXBenchmark({}).run(
        measurements={
            "kv_cache_hit_rate": 0.8,
            "tool_speculation_hit_rate": 0.5,
            "ttft_p90_ms": 2.5,
            "throughput_tok_s": 150.0,
        }
    )
    assert result["available"] is True
    assert result["metrics"]["throughput_tok_s"] == 150.0


def test_benchmark_rejects_missing_or_negative_metrics():
    assert AgentXBenchmark({}).run(measurements={"kv_cache_hit_rate": 0.8})["available"] is False
    assert AgentXBenchmark({}).run(
        measurements={
            "kv_cache_hit_rate": -1,
            "tool_speculation_hit_rate": 0.5,
            "ttft_p90_ms": 2.5,
            "throughput_tok_s": 150.0,
        }
    )["available"] is False


def test_swarm_clusters_are_dicts_with_members():
    builder = SwarmGraphBuilder("t1", {})
    a = builder.add_node("a1", "draft A", ["shared", "a"], [], {})
    b = builder.add_node("a2", "draft B", ["shared", "b"], [], {})
    graph = builder.finalize()
    assert len(graph.edges) == 1
    assert len(graph.clusters) == 1
    assert graph.clusters[0]["members"] == sorted([a, b])
    assert graph.clusters[0]["size"] == 2
    payload = builder.get_graph_json()
    assert payload["clusters"][0]["members"] == sorted([a, b])


def test_swarm_single_node_has_no_cluster():
    builder = SwarmGraphBuilder("t2", {})
    builder.add_node("a1", "draft", ["x"], [], {})
    graph = builder.finalize()
    assert graph.clusters == []
    assert graph.hubs == []


def test_session_log_round_trip_and_projection():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "session.jsonl"
        log = SessionLog("s1", path)
        log.append("message", {"role": "user", "content": "hi"})
        log.append("tool_call", {"id": "c1", "name": "read", "arguments": {"p": "x"}})
        log.append("tool_result", {"tool_call_id": "c1", "content": "ok"})
        messages = log.derive_messages()
        assert [m.role for m in messages] == ["user", "assistant", "tool"]
        reloaded = SessionLog("s1", path)
        assert len(reloaded.derive_messages()) == 3


def test_session_log_corrupt_line_fails_closed():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "session.jsonl"
        path.write_text("{not json}\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="E-LOG-CORRUPT"):
            SessionLog("s1", path)


def test_spawn_agent_echo_and_timeout():
    ok = spawn_agent(["python3", "-c", "print('spawned')"], timeout=10)
    assert ok.returncode == 0
    assert "spawned" in ok.stdout
    slow = spawn_agent(["python3", "-c", "import time; time.sleep(5)"], timeout=0.2)
    assert slow.timed_out is True


def test_v32_process_registry_and_tree_kill():
    from adverge.phases.agent_spawner import (
        get_active_agent_count,
        kill_agent_tree,
        spawn_agent_process,
    )

    tracked = spawn_agent_process(
        "a-tree", ["python3", "-c", "import time; time.sleep(5)"]
    )
    assert tracked.is_alive() is True
    assert get_active_agent_count() >= 1
    assert kill_agent_tree("a-tree") is True
    assert get_active_agent_count() == 0
    tracked.proc.wait(timeout=5)
    assert tracked.is_alive() is False
