#!/usr/bin/env python3
"""AG1/AG2/AG3/AG5 — the AC agent plan: resolver, route and dispatch.

These tests are deliberately narrow: the resolver is a pure function, the route
is called with a fake roster, and the engine runs against the existing stub
workspace. They prove the four facts the contract names:

* the saved plan's ``selected`` list is exact and in roster order;
* a malformed plan (unknown, duplicate, disabled, min/max, role outside) is
  refused before a write or a dispatch;
* a chain's saved sequence is the plan's sequence;
* solo tries the preferred agent, records the failed attempt, and names the
  fallback that actually produced the draft.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from adverge.config.loader import clear_config_cache
from adverge.integrity import harness_trust
from adverge.matrix.cells import ROSTER
from adverge.membership.agent_plan import (
    PlanError,
    resolve_plan,
    validate_plan_payload,
)
from adverge.runner.engine import plan_for, run_plan
from tests.test_part330_budget import _config, _workspace
from tests.test_swarm_verifier_mode import _spawn

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)


@pytest.fixture
def roster_rows():
    return [{"id": h, "harness": h, "schedulable": h != "dsh",
             "status": "available" if h != "dsh" else "cell_disabled"}
            for h in ROSTER]


def _eligible():
    return [h for h in ROSTER if h != "dsh"]


def test_a_saved_plan_selects_exactly_min_agents_in_roster_order():
    plan = resolve_plan("swarm_convergence", {"modes": {"swarm_convergence": {
        "pool": ["hermes", "pi", "opencode", "omp"],
        "min_agents": 2,
        "preferred_agent": "pi",
        "fallback": ["omp", "hermes"],
    }}}, roster=ROSTER, eligible=_eligible())

    assert plan["selected"] == ["opencode", "pi"], "roster order is the order"
    assert plan["pool"] == ["opencode", "pi", "omp", "hermes"]
    assert plan["max_agents"] == 7
    assert plan["source"] == "mode-default"
    assert plan["selected"] == plan["selected"][:plan["min_agents"]]


def test_a_per_run_list_is_exact_and_not_expanded_to_the_pool():
    config = {"modes": {"swarm_convergence": {
        "pool": ["opencode", "pi", "omp", "hermes"], "min_agents": 2}}}
    plan = resolve_plan("swarm_convergence", config,
                        session={"agents": ["pi"]},
                        roster=ROSTER, eligible=_eligible())

    assert plan["selected"] == ["pi"]
    assert plan["source"] == "session"
    assert "opencode" not in plan["selected"]


def test_absent_config_keeps_the_engine_default_but_never_expands_a_session():
    default = resolve_plan("swarm_convergence", {}, roster=ROSTER,
                           eligible=_eligible())
    assert default["source"] == "engine-default"
    assert default["selected"] == _eligible()

    chosen = resolve_plan("swarm_convergence", {}, session={"agents": ["pi"]},
                          roster=ROSTER, eligible=_eligible())
    assert chosen["selected"] == ["pi"]


def test_a_chain_uses_its_saved_sequence_as_the_exact_selection():
    plan = resolve_plan("swarm_sequential", {"modes": {"swarm_sequential": {
        "pool": ["opencode", "pi", "omp", "hermes"],
        "min_agents": 2,
        "sequence": ["hermes", "pi"],
    }}}, roster=ROSTER, eligible=_eligible())

    assert plan["selected"] == ["hermes", "pi"]
    assert plan["sequence"] == ["hermes", "pi"]


def test_unknown_duplicate_and_disabled_agents_are_refused():
    with pytest.raises(PlanError) as unknown:
        validate_plan_payload("swarm_convergence", {
            "pool": ["opencode", "ghost"], "min_agents": 2},
            roster=ROSTER, eligible=_eligible())
    assert "ghost" in unknown.value.fields["pool"]

    with pytest.raises(PlanError) as duplicate:
        validate_plan_payload("swarm_convergence", {
            "pool": ["opencode", "opencode"], "min_agents": 2},
            roster=ROSTER, eligible=_eligible())
    assert "duplicate" in duplicate.value.fields["pool"]

    with pytest.raises(PlanError) as disabled:
        validate_plan_payload("swarm_convergence", {
            "pool": ["opencode", "dsh"], "min_agents": 2},
            roster=ROSTER, eligible=_eligible())
    assert "disabled" in disabled.value.fields["pool"]


def test_min_max_preferred_and_role_membership_are_validated():
    with pytest.raises(PlanError) as too_many:
        validate_plan_payload("swarm_solo", {
            "pool": ["opencode", "pi"], "min_agents": 3},
            roster=ROSTER, eligible=_eligible())
    assert "min_agents" in too_many.value.fields

    with pytest.raises(PlanError) as preferred:
        validate_plan_payload("swarm_convergence", {
            "pool": ["opencode", "pi"], "min_agents": 2,
            "preferred_agent": "hermes"},
            roster=ROSTER, eligible=_eligible())
    assert "preferred_agent" in preferred.value.fields

    with pytest.raises(PlanError) as role:
        validate_plan_payload("swarm_sidekick", {
            "pool": ["opencode", "pi"], "min_agents": 2,
            "roles": {"sidekick": "hermes"}},
            roster=ROSTER, eligible=_eligible())
    assert "roles" in role.value.fields


def test_the_route_is_registered_for_get_and_post():
    import gui.backend.main as main

    paths = {(row["method"], row["path"]) for row in main.registered()}
    assert ("GET", "/api/v3/agent-plan") in paths
    assert ("POST", "/api/v3/agent-plan") in paths


def test_get_and_post_validate_and_write_one_mode_atomically(tmp_path, monkeypatch,
                                                            roster_rows):
    from gui.backend import agent_plan_routes

    config_path = tmp_path / "adverge" / "config.json"
    config_path.parent.mkdir()
    config_path.write_text(json.dumps({
        "agent_matrix": {"enabled": True, "revision": 1, "cells": {}},
        "modes": {"swarm_sidekick": {"min_agents": 2}},
        "unrelated": {"kept": True},
    }), encoding="utf-8")
    monkeypatch.setenv("ADVERGE_CONFIG", str(config_path))
    clear_config_cache()
    monkeypatch.setattr(agent_plan_routes, "_snapshot",
                        lambda config: (roster_rows, _eligible()))

    status, payload = agent_plan_routes.h_agent_plan_get({})
    assert status == 200
    assert len(payload["payload"]["roster"]) == len(ROSTER)
    assert {row["mode"] for row in payload["payload"]["modes"]} >= {
        "swarm_convergence", "swarm_solo", "swarm_sequential"}

    status, payload = agent_plan_routes.h_agent_plan_post({
        "mode": "swarm_convergence",
        "pool": ["opencode", "pi", "omp", "hermes"],
        "min_agents": 2,
        "preferred_agent": "pi",
        "fallback": ["omp", "hermes"],
    })
    assert status == 200, payload
    assert payload["payload"]["plan"]["selected"] == ["opencode", "pi"]
    document = json.loads(config_path.read_text(encoding="utf-8"))
    assert document["unrelated"] == {"kept": True}
    assert document["modes"]["swarm_sidekick"] == {"min_agents": 2}
    assert document["modes"]["swarm_convergence"]["pool"] == [
        "opencode", "pi", "omp", "hermes"]
    assert document["modes"]["swarm_convergence"]["fallback"] == ["omp", "hermes"]

    status, payload = agent_plan_routes.h_agent_plan_post({
        "mode": "swarm_convergence", "pool": ["ghost"], "min_agents": 1})
    assert status == 400
    assert payload["error"] == "invalid_agent_plan"
    assert "ghost" in payload["fields"]["pool"]


def test_reset_removes_the_saved_mode_block(tmp_path, monkeypatch, roster_rows):
    from gui.backend import agent_plan_routes

    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "modes": {"swarm_solo": {"pool": ["opencode"], "min_agents": 1}},
        "kept": True,
    }), encoding="utf-8")
    monkeypatch.setenv("ADVERGE_CONFIG", str(config_path))
    clear_config_cache()
    monkeypatch.setattr(agent_plan_routes, "_snapshot",
                        lambda config: (roster_rows, _eligible()))

    status, payload = agent_plan_routes.h_agent_plan_post({
        "mode": "swarm_solo", "reset": True})
    assert status == 200, payload
    assert payload["payload"]["plan"]["source"] == "engine-default"
    document = json.loads(config_path.read_text(encoding="utf-8"))
    assert "swarm_solo" not in document.get("modes", {})
    assert document["kept"] is True


@pytest.fixture
def bypass_control_plane(monkeypatch):
    monkeypatch.setattr(harness_trust, "verify_control_plane",
                        lambda *args, **kwargs: {"ok": True, "reason": "test"})


def test_the_engine_runs_exactly_the_selected_agents(tmp_path, bypass_control_plane):
    texts = {"opencode": "# opencode", "pi": "# pi", "omp": "# omp",
             "hermes": "# hermes"}
    _workspace(tmp_path, tuple(texts))
    config = _config(tuple(texts), max_rounds=1)
    config["modes"] = {"swarm_convergence": {
        "pool": ["opencode", "pi", "omp", "hermes"], "min_agents": 2}}
    spawn, seen = _spawn(texts)
    result = run_plan("exact", "Answer.", config=config,
                      session_config={"mode": "swarm_convergence"},
                      plan=plan_for("swarm_convergence"),
                      spawn=spawn, root=tmp_path)

    assert {row["harness"] for row in seen} == {"opencode", "pi"}
    assert result["agent_plan"]["selected"] == ["opencode", "pi"]
    assert result["agent_plan"]["source"] == "mode-default"


def test_an_unknown_per_run_agent_is_refused_before_any_spawn(
        tmp_path, bypass_control_plane):
    texts = {"hermes": "# hermes", "pi": "# pi"}
    _workspace(tmp_path, tuple(texts))
    config = _config(tuple(texts), max_rounds=1)
    spawn, seen = _spawn(texts)
    result = run_plan("refused", "Answer.", config=config,
                      session_config={"mode": "swarm_convergence",
                                      "agents": ["pi", "ghost"]},
                      plan=plan_for("swarm_convergence"),
                      spawn=spawn, root=tmp_path)

    assert result["status"] == "failed"
    assert result["error"] == "invalid_agent_plan"
    assert "ghost" in result["fields"]["agents"]
    assert seen == []


@dataclass
class _Proc:
    stdout: str
    returncode: int = 0


def test_solo_records_the_failed_preferred_attempt_and_the_actual_producer(
        tmp_path, bypass_control_plane):
    texts = {"hermes": "# hermes", "pi": "# pi", "opencode": "# opencode"}
    _workspace(tmp_path, tuple(texts))
    config = _config(tuple(texts), max_rounds=1)
    config["modes"] = {"swarm_solo": {
        "pool": ["opencode", "pi", "hermes"], "min_agents": 1,
        "preferred_agent": "hermes", "fallback": ["pi", "opencode"]}}
    seen = []

    def spawn(spec, invocation, prompt, task_dir):
        seen.append(spec.harness)
        if spec.harness == "hermes":
            return _Proc("", 1)  # a hard failure
        return _Proc("# produced by %s" % spec.harness)

    result = run_plan("fallback", "Answer.", config=config,
                      session_config={"mode": "swarm_solo"},
                      plan=plan_for("swarm_solo"),
                      spawn=spawn, root=tmp_path)

    assert seen == ["hermes", "pi"]
    assert result["agent_plan"]["preferred_agent"] == "hermes"
    assert result["winner"] == "pi"
    attempts = result["agent_attempts"]
    assert attempts[0]["agent"] == "hermes" and attempts[0]["ok"] is False
    assert attempts[1]["agent"] == "pi" and attempts[1]["ok"] is True
    assert attempts[1]["preferred"] == "hermes"
    final = tmp_path / "tasks" / "fallback" / "final" / "stage_output.md"
    assert "produced by pi" in final.read_text(encoding="utf-8")


def test_ui_wiring_names_the_one_editor_and_the_three_api_surfaces():
    index = (ROOT / "development" / "code" / "gui" / "frontend" / "index.html").read_text(encoding="utf-8")
    composer = (ROOT / "development" / "code" / "gui" / "frontend" / "ask-composer.js").read_text(encoding="utf-8")
    settings = (ROOT / "development" / "code" / "gui" / "frontend" / "settings-page.js").read_text(encoding="utf-8")
    panel = (ROOT / "development" / "code" / "gui" / "frontend" / "agent-plan-panel.js").read_text(encoding="utf-8")

    assert "agent-plan-panel.js" in index
    assert "/api/v3/agent-plan" in panel
    assert "/settings#agents" in index
    assert "ask-agent-plan-summary" in composer
    assert "ask-agent-plan-summary" in index
    assert "AdvergeAgentPlanPanel" in settings
    assert "Save as mode default" in panel
    assert "Last run" in panel and "state.data.last_run" in panel
    for label in ('"Move " + name + " earlier"',
                  '"Move " + name + " later"',
                  '"Remove " + name + " from this list"',
                  '"Agent to add to " + title',
                  '"Add agent to " + title'):
        assert f'aria-label", {label}' in panel


def test_last_run_reports_the_frozen_plan_against_actual_attempts(tmp_path, monkeypatch):
    from gui.backend import agent_plan_routes

    task = tmp_path / "tasks" / "t-1"
    task.mkdir(parents=True)
    (task / "result.json").write_text(json.dumps({
        "task_id": "t-1", "mode": "swarm_solo", "status": "completed",
        "agent_plan": {"selected": ["pi"], "preferred_agent": "pi",
                       "fallback_agents": ["hermes"], "min_agents": 1,
                       "max_agents": 1, "source": "mode-default"},
        "agent_attempts": [
            {"agent": "pi", "ok": False, "reason": "timeout"},
            {"agent": "hermes", "ok": True},
        ],
    }), encoding="utf-8")
    monkeypatch.setattr(agent_plan_routes, "find_tasks_root", lambda: tmp_path / "tasks")
    run = agent_plan_routes._last_run()
    assert run["plan_available"] is True
    assert run["planned"]["selected"] == ["pi"]
    assert run["planned"]["fallback"] == ["hermes"]
    assert [row["agent"] for row in run["actual"]["attempts"]] == ["pi", "hermes"]
    assert run["match"]["missing"] == []
    assert run["match"]["extra"] == ["hermes"]
    assert run["match"]["identical"] is False


def test_last_run_is_null_when_no_run_record_exists(tmp_path, monkeypatch):
    from gui.backend import agent_plan_routes

    (tmp_path / "tasks").mkdir()
    monkeypatch.setattr(agent_plan_routes, "find_tasks_root", lambda: tmp_path / "tasks")
    assert agent_plan_routes._last_run() is None
