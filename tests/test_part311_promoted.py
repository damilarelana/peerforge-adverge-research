#!/usr/bin/env python3
"""Requirement-matrix tests for the four promoted contracts."""

from __future__ import annotations

import json
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from adverge.inference.benchmarks import AgentXBenchmark
from adverge.security.authorization import AuthorizationError, AuthorizationGate
from adverge.subsystems.session_log import SessionLog
from adverge.swarm.swarm_graph import SwarmGraphBuilder


def _scope(tmp: str, evidence: bool = True) -> Path:
    path = Path(tmp) / "security" / "scope.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "AUTHORIZED\nTARGET: example.org\nSCOPE: lab\nRESTRICTIONS:\n- no prod\n"
    if evidence:
        body += "EVIDENCE: ticket-1\nGRANTED_BY: alice\n"
    path.write_text(body, encoding="utf-8")
    return path


def test_authorization_requires_all_three_fields():
    with tempfile.TemporaryDirectory() as tmp:
        _scope(tmp, evidence=False)
        scope = AuthorizationGate(Path(tmp)).check()
        assert scope.authorized is False
        assert "EVIDENCE" in scope.missing_fields
        with pytest.raises(AuthorizationError, match="blocked"):
            AuthorizationGate(Path(tmp)).require()


def test_authorization_revoke_and_audit():
    with tempfile.TemporaryDirectory() as tmp:
        gate = AuthorizationGate(Path(tmp))
        gate.grant("example.org", "lab", ["no prod"], "ticket-1", "alice")
        assert gate.check().authorized is True
        assert gate.revoke("ops") is True
        assert gate.check().authorized is False
        audit = (Path(tmp) / "security" / "scope_audit.jsonl").read_text().splitlines()
        assert any('"grant"' in line for line in audit)
        assert any('"revoke"' in line for line in audit)


def test_authorization_rejects_multiline_or_unknown_scope():
    with tempfile.TemporaryDirectory() as tmp:
        gate = AuthorizationGate(Path(tmp))
        with pytest.raises(ValueError):
            gate.grant("x\ny", "lab", [], "e")
        with pytest.raises(ValueError):
            gate.grant("x", "not-a-scope", [], "e")


def _serve(handler_cls):
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def _handler(status=200, fail_first=0, metrics=None):
    payload = json.dumps(
        metrics
        or {
            "kv_cache_hit_rate": 0.95,
            "tool_speculation_hit_rate": 0.5,
            "ttft_p90_ms": 2.5,
            "throughput_tok_s": 150.0,
        }
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        calls = 0
        remaining_failures = fail_first

        def do_GET(self):  # noqa: N802
            type(self).calls += 1
            if type(self).remaining_failures > 0:
                type(self).remaining_failures -= 1
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"server error")
                return
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            return

    return Handler


def test_benchmark_http_success_and_range_validation():
    handler = _handler()
    server = _serve(handler)
    try:
        url = f"http://127.0.0.1:{server.server_port}/metrics"
        result = AgentXBenchmark(
            {"agentic": {"agentx": {"api_url": url, "retries": 1, "backoff_s": 0.01}}}
        ).run()
        assert result["available"] is True
        assert result["metrics"]["kv_cache_hit_rate"] == 0.95
        assert result["attempts"] == 1
    finally:
        server.shutdown()

    bad = AgentXBenchmark({}).run(
        measurements={
            "kv_cache_hit_rate": 1.2,
            "tool_speculation_hit_rate": 0.5,
            "ttft_p90_ms": 2.5,
            "throughput_tok_s": 150.0,
        }
    )
    assert bad["available"] is False and "range" in bad["reason"]


def test_benchmark_retries_5xx_but_not_4xx():
    handler = _handler(fail_first=1)
    server = _serve(handler)
    try:
        url = f"http://127.0.0.1:{server.server_port}/metrics"
        result = AgentXBenchmark(
            {"agentic": {"agentx": {"api_url": url, "retries": 2, "backoff_s": 0.01}}}
        ).run()
        assert result["available"] is True
        assert result["attempts"] == 2
    finally:
        server.shutdown()

    handler400 = _handler(status=400)
    server400 = _serve(handler400)
    try:
        url = f"http://127.0.0.1:{server400.server_port}/metrics"
        result = AgentXBenchmark(
            {"agentic": {"agentx": {"api_url": url, "retries": 3, "backoff_s": 0.01}}}
        ).run()
        assert result["available"] is False
        assert result["attempts"] == 1
    finally:
        server400.shutdown()


def test_swarm_query_stats_and_persistence():
    with tempfile.TemporaryDirectory() as tmp:
        builder = SwarmGraphBuilder("t", {})
        a = builder.add_node("a1", "draft A", ["shared"], [], {})
        b = builder.add_node("a2", "draft B", ["shared"], [], {})
        builder.finalize()
        assert builder.get_node_by_agent("a1") == a
        assert len(builder.get_edges_for_node(a)) == 1
        payload = builder.get_graph_json()
        assert payload["stats"] == {
            "node_count": 2, "edge_count": 1, "cluster_count": 1, "hub_count": 0
        }
        path = Path(tmp) / "swarm.json"
        builder.save(path)
        loaded = SwarmGraphBuilder.load(path, {})
        assert set(loaded.graph.nodes) == {a, b}
        assert loaded.graph.clusters[0]["members"] == sorted([a, b])
        assert len(loaded.graph.edges) == 1


def test_session_compaction_preserves_sequence():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "session.jsonl"
        log = SessionLog("s", path)
        for i in range(5):
            log.append("message", {"role": "user", "content": f"m{i}"})
        assert log.compact(keep_last=2) == 2
        reloaded = SessionLog("s", path)
        assert len(reloaded.derive_messages()) == 2
        event = reloaded.append("message", {"role": "user", "content": "after"})
        assert event.sequence == 5
        assert len(SessionLog("s", path).derive_messages()) == 3


def test_session_concurrent_append_is_unique():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "session.jsonl"
        log = SessionLog("s", path)

        def worker(worker_id):
            for i in range(25):
                log.append("message", {"role": "user", "content": f"{worker_id}:{i}"})

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        events = log.events_since(0)
        assert log.count() == 100
        assert len(events) == 100
        assert len({event.sequence for event in events}) == 100
        assert len(SessionLog("s", path).derive_messages()) == 100


def test_session_phase_and_verification_are_not_messages():
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionLog("s", Path(tmp) / "session.jsonl")
        log.append("phase", {"name": "generate"})
        log.append("verification", {"passed": True})
        log.append("message", {"role": "assistant", "content": "done"})
        assert [m.role for m in log.derive_messages()] == ["assistant"]
