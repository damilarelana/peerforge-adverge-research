"""Simulation tasks refuse explicitly when no ready AutoSim broker is reachable."""
from __future__ import annotations

import adverge.task_plan as tp


def test_refusal_for_executor_requires_ready_broker():
    not_ready = {
        "available": False, "ready": False,
        "missing": ["broker token"],
        "reason": "No broker token is readable.",
    }
    refusal = tp.refusal_for_executor("simulation", not_ready)
    assert refusal["code"] == "AUTOSIM_UNAVAILABLE"
    assert refusal["executor"] == "simulation"
    assert refusal["missing"] == ["broker token"]
    assert "No broker token" in refusal["detail"]

    ready = {"available": True, "ready": True, "missing": []}
    assert tp.refusal_for_executor("simulation", ready) is None
    assert tp.refusal_for_executor("research", not_ready) is None
    assert tp.refusal_for_executor("code", not_ready) is None


def test_refusal_reads_delegated_plan_executor():
    plan = {"task": {"executor": "simulation"},
            "autosim": {"delegated": True, "step": "autosim"}}
    refusal = tp.refusal(plan, {"available": False, "ready": False,
                                "reason": "broker down"})
    assert refusal["code"] == "AUTOSIM_UNAVAILABLE"
    assert tp.refusal({"task": {"executor": "research"}},
                      {"available": False, "ready": False}) is None


def test_pipeline_entry_blocks_simulation_without_broker(tmp_path, monkeypatch):
    from adverge.pipeline import entry

    monkeypatch.chdir(tmp_path)
    config = {"retrieval": {"enabled": False},
              "agent_matrix": {"enabled": False},
              "part311": {"enabled": False},
              "references": {"dir": "references"}}
    monkeypatch.setattr(entry, "read_global_config",
                        lambda: (config, {"state": "ok", "path": "config.json",
                                          "error": ""}))

    plan = {
        "task": {"executor": "simulation"},
        "autosim": {"delegated": True, "step": "autosim"},
        "steps": [],
        "coverage": {"services": {"required": ["autosim"],
                                  "available": [],
                                  "missing": ["autosim"]}},
    }
    monkeypatch.setattr(tp, "build", lambda *a, **k: dict(plan))
    monkeypatch.setattr(tp, "write", lambda *a, **k: None)
    monkeypatch.setattr(tp, "refusal",
                        lambda record, availability=None: {
                            "code": "AUTOSIM_UNAVAILABLE",
                            "detail": "no ready broker",
                            "missing": ["broker token"],
                        })
    called = []
    monkeypatch.setattr(entry, "_dispatch",
                        lambda *a, **k: called.append(True) or {"status": "ok"})

    result = entry.run_pipeline("autosim-refused", "simulate a damped wave",
                                {"mode": "swarm_solo"})
    assert result["status"] == "blocked"
    assert result["blockers"][0]["code"] == "AUTOSIM_UNAVAILABLE"
    assert result["task_plan"]["task"]["executor"] == "simulation"
    assert not called


def test_research_hook_refuses_simulation_without_broker(tmp_path, monkeypatch):
    import adverge.retrieval.pipeline_hook as hook

    root = tmp_path / "tasks"
    (root / "task-1").mkdir(parents=True)
    monkeypatch.setattr(hook, "tasks_root", lambda: root)
    monkeypatch.setattr(hook, "understand_query", lambda *a, **k: {
        "source_types": [],
        "executor": "simulation",
        "prompt_brief": {"executor": "simulation", "coverage": "focused",
                         "ambiguous": False, "entities": [], "focus_terms": []},
    })
    monkeypatch.setattr(tp, "refusal_for_executor", lambda executor,
                        availability=None: {
                            "code": "AUTOSIM_UNAVAILABLE",
                            "detail": "no ready broker",
                            "missing": ["broker token"],
                        } if executor == "simulation" else None)
    summary = hook.pre_generate(
        "task-1", "simulate a damped wave", "general",
        {"retrieval": {"enabled": True}}, force=True)
    research = summary["research"]
    assert research["phase"] == "halted"
    assert research["halted_reason"] == "autosim_unavailable"
    assert research["error"] == "AUTOSIM_UNAVAILABLE"
    assert research["blockers"][0]["code"] == "AUTOSIM_UNAVAILABLE"
