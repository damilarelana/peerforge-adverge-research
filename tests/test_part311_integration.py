#!/usr/bin/env python3
"""Wiring tests: pipeline, GUI/API, CLI and the R-06 aggregate audit."""

from __future__ import annotations

import tempfile
from pathlib import Path

from adverge.budget.global_resource_ledger import GlobalResourceLedger
from adverge.integration.part311_runtime import Part311Runtime
from adverge.paths import checkout_root


def test_runtime_facade_end_to_end():
    with tempfile.TemporaryDirectory() as tmp:
        task = Path(tmp)
        rt = Part311Runtime.bootstrap("t1", task, {})
        rt.gate.grant("example.org", "lab", ["no prod"], "ticket-1", "alice")
        assert rt.authorize().authorized is True
        assert rt.admit("agent_slots", 4) is True
        assert rt.admit("agent_slots", 1) is False
        rt.record("message", {"role": "user", "content": "hi"})
        a = rt.add_node("a1", "draft A", ["shared"])
        b = rt.add_node("a2", "draft B", ["shared"])
        decision = rt.pre_dispatch(False, 0.005)
        assert decision["triggered"] is True
        rt.finalize({"status": "ok"})
        state = rt.status()
        assert state["authorized"] is True
        assert state["swarm_stats"]["cluster_count"] == 1
        assert state["budget_audit"] == []
        assert state["events"] >= 4
        assert (task / "swarm_graph.json").is_file()


def test_pipeline_bootstraps_part311_context(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    import adverge.pipeline.entry as entry
    import adverge.v96_wiring as wiring

    monkeypatch.setattr(entry, "_dispatch",
                        lambda *a, **k: {"status": "ok", "task_id": a[1]})
    monkeypatch.setattr(wiring, "pre_dispatch_gate", lambda *a, **k: None)
    monkeypatch.setattr(wiring, "post_task_observe", lambda *a, **k: None)

    result = entry.run_pipeline("t2", "desc", {"mode": "swarm_solo"})
    assert result["status"] == "ok"
    assert (tmp_path / "tasks" / "t2" / "session.jsonl").is_file()
    assert (tmp_path / "tasks" / "t2" / "swarm_graph.json").is_file()


def test_gui_part311_routes():
    from gui.backend.main import dispatch

    status, payload = dispatch("GET", "/api/v3/part311/status", {})
    assert status == 200
    assert payload["payload"]["version"] == "9.9.2"
    assert payload["payload"]["envelope"]["max_concurrent_agents"] == 4

    status, payload = dispatch("GET", "/api/v3/part311/budget", {})
    assert status == 200
    assert payload["payload"]["budget"]["agent_slots"]["limit"] == 4.0
    assert payload["payload"]["over_budget"] is None


def test_cli_part311_status(capsys):
    from peerforge.cli import main

    assert main(["part311", "status"]) == 0
    out = capsys.readouterr().out
    assert '"version": "9.9.2"' in out
    assert '"max_concurrent_agents": 4' in out


def test_r06_ledger_aggregate_audit():
    assert GlobalResourceLedger().audit_aggregate() == []


def test_reclassify_flat_fences_helper():
    import importlib.util
    import sys

    path = (checkout_root() / "design/specs/audits/apply_corrigenda_v992.py").resolve()
    spec = importlib.util.spec_from_file_location("apply_corrigenda_v992", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["apply_corrigenda_v992"] = module
    spec.loader.exec_module(module)

    sample = (
        "```python\n def flat():\n return 1\n```\n\n"
        "```python\ndef proper():\n    return 2\n```\n"
    )
    new_text, count = module.reclassify_flat_fences(sample)
    assert count == 1
    assert "```text" in new_text
    assert "```python" in new_text
