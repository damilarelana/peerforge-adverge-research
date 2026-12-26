"""Task Tree harness roles, provider/model routes and Settings UI contracts."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from adverge.matrix.cells import ROSTER
from adverge.membership.agent_plan import (
    PlanError,
    resolve_plan,
    validate_plan_payload,
)
from adverge.paths import app_root

ROOT = app_root()
FRONTEND = ROOT / "gui" / "frontend"


def _eligible():
    return [name for name in ROSTER if name != "dsh"]


def test_tasktree_default_roles_are_lead_plus_helper_slots():
    plan = resolve_plan(
        "swarm_tasktree",
        {"modes": {"swarm_tasktree": {
            "pool": ["hermes", "opencode", "pi"], "min_agents": 3}}},
        roster=ROSTER, eligible=_eligible())
    assert plan["selected"] == ["opencode", "pi", "hermes"]
    assert plan["roles"] == {
        "lead": "opencode",
        "helper-1": "pi",
        "helper-2": "hermes",
    }
    # Absent mode config: every eligible harness gets a slot, lead first.
    default = resolve_plan("swarm_tasktree", {}, roster=ROSTER,
                           eligible=_eligible())
    assert list(default["roles"]) == [
        "lead", "helper-1", "helper-2", "helper-3", "helper-4", "helper-5"]
    assert sorted(default["roles"].values()) == sorted(_eligible())


def test_tasktree_roles_can_reassign_harnesses_and_are_validated():
    block, plan = validate_plan_payload(
        "swarm_tasktree",
        {"pool": ["opencode", "pi", "hermes"], "min_agents": 3,
         "roles": {"lead": "hermes", "helper-1": "opencode",
                   "helper-2": "pi"}},
        roster=ROSTER, eligible=_eligible())
    assert block["roles"] == {"lead": "hermes", "helper-1": "opencode",
                              "helper-2": "pi"}
    assert plan["roles"] == {"lead": "hermes", "helper-1": "opencode",
                             "helper-2": "pi"}

    # Duplicate harness across roles, unknown role and role outside selection.
    for body, field in [
        ({"pool": ["opencode", "pi"], "min_agents": 2,
          "roles": {"lead": "pi", "helper-1": "pi"}}, "roles"),
        ({"pool": ["opencode", "pi"], "min_agents": 2,
          "roles": {"captain": "pi"}}, "roles"),
        ({"pool": ["opencode", "pi"], "min_agents": 2,
          "roles": {"lead": "hermes"}}, "roles"),
        ({"pool": ["opencode", "pi"], "min_agents": 2,
          "roles": {"helper-2": "pi"}}, "roles"),
        ({"pool": ["opencode", "pi"], "min_agents": 1}, "min_agents"),
    ]:
        with pytest.raises(PlanError) as excinfo:
            validate_plan_payload("swarm_tasktree", body, roster=ROSTER,
                                  eligible=_eligible())
        assert field in excinfo.value.fields, (body, excinfo.value.fields)


def test_resolver_fills_missing_slots_and_warns_on_bad_saved_roles():
    plan = resolve_plan(
        "swarm_tasktree",
        {"modes": {"swarm_tasktree": {
            "pool": ["opencode", "pi", "hermes"], "min_agents": 3,
            "roles": {"lead": "hermes", "helper-1": "hermes"}}}},
        roster=ROSTER, eligible=_eligible())
    assert plan["roles"]["lead"] == "hermes"
    assert plan["roles"]["helper-1"] == "opencode"
    assert plan["roles"]["helper-2"] == "pi"
    assert any("more than one role" in warning for warning in plan["warnings"])


def test_route_rows_and_agent_plan_payload_show_tasktree_roles(tmp_path, monkeypatch):
    from adverge.config.loader import clear_config_cache
    from gui.backend import agent_plan_routes, providers_routes

    config_path = tmp_path / "config.json"
    config_doc = {
        "agent_matrix": {"enabled": True, "revision": 1,
                         "cells": {
                             "opencode": {"llm": "llm-a", "enabled": True},
                             "pi": {"llm": "llm-b", "enabled": True},
                             "hermes": {"llm": "llm-a", "enabled": True},
                         },
                         "workflows": {"default": {"members": {
                             "opencode": "active", "pi": "active",
                             "hermes": "active"}}}},
        "routing_overrides": {"providers": [
            {"id": "llm-a", "provider": "deepseek", "model": "m-a",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"},
            {"id": "llm-b", "provider": "deepseek", "model": "m-b",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"},
        ]},
        "modes": {"swarm_tasktree": {
            "pool": ["opencode", "pi", "hermes"], "min_agents": 3,
            "roles": {"lead": "pi", "helper-1": "opencode",
                      "helper-2": "hermes"},
        }},
    }
    config_path.write_text(json.dumps(config_doc), encoding="utf-8")
    monkeypatch.setenv("ADVERGE_CONFIG", str(config_path))
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    clear_config_cache()

    rows = providers_routes.route_rows(config=config_doc)
    assert rows["pi"]["task_tree_roles"] == ["lead"]
    assert rows["opencode"]["task_tree_roles"] == ["helper-1"]
    assert rows["hermes"]["task_tree_roles"] == ["helper-2"]
    payload = providers_routes.routes_payload(config=config_doc)
    assert payload["task_tree"]["roles"] == {
        "lead": "pi", "helper-1": "opencode", "helper-2": "hermes"}
    assert payload["task_tree"]["by_harness"]["pi"] == ["lead"]

    roster_rows = [{"id": h, "harness": h, "schedulable": h != "dsh",
                    "status": "available" if h != "dsh" else "cell_disabled"}
                   for h in ROSTER]
    monkeypatch.setattr(agent_plan_routes, "_snapshot",
                        lambda config: (roster_rows, _eligible()))
    status, response = agent_plan_routes.h_agent_plan_get({})
    assert status == 200
    body = response["payload"]
    plan = next(row for row in body["modes"] if row["mode"] == "swarm_tasktree")
    assert plan["roles"]["lead"] == "pi"
    assert "pi" in body["routes"]
    assert body["routes"]["pi"]["task_tree_roles"] == ["lead"]


def test_tasktree_mode_uses_plan_roles_and_harness_routes(tmp_path, monkeypatch):
    from adverge.config.loader import clear_config_cache
    from adverge.modes import swarm_tasktree

    config_path = tmp_path / "config.json"
    (tmp_path / "agents.yaml").write_text(
        "agents:\n" + "".join(
            "  - id: a%d\n    harness: %s\n    command: \"/bin/sh stub.sh\"\n"
            % (index, harness)
            for index, harness in enumerate(("opencode", "pi", "hermes"), 1)),
        encoding="utf-8")
    config = {
        "agent_matrix": {"enabled": True, "revision": 1,
                         "cells": {
                             "opencode": {"llm": "llm-a", "enabled": True},
                             "pi": {"llm": "llm-b", "enabled": True},
                             "hermes": {"llm": "llm-a", "enabled": True},
                         },
                         "workflows": {"default": {"members": {
                             "opencode": "active", "pi": "active",
                             "hermes": "active"}}}},
        "routing_overrides": {"providers": [
            {"id": "llm-a", "provider": "deepseek", "model": "m-a",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"},
            {"id": "llm-b", "provider": "deepseek", "model": "m-b",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"},
        ]},
        "modes": {"swarm_tasktree": {
            "pool": ["opencode", "pi", "hermes"], "min_agents": 3,
            "roles": {"lead": "pi", "helper-1": "opencode",
                      "helper-2": "hermes"},
            "lead_review_every": 0, "max_calls": 12}},
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setenv("ADVERGE_CONFIG", str(config_path))
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    clear_config_cache()
    old_cwd = Path.cwd()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("adverge.retrieval.session.tasks_root",
                        lambda: tmp_path / "tasks")

    seen = []

    def complete(agent, prompt, system, meta):
        seen.append((meta.get("kind"), agent["name"], agent.get("role_slot"),
                     agent.get("harness")))
        if meta.get("kind") == "helper":
            return "RESULT: proved by %s" % agent["name"]
        if meta.get("kind") == "lead_synthesis":
            return "FINAL: route-aware synthesis"
        return "STATEMENT: first\nSTATEMENT: second"

    result = swarm_tasktree.run_swarm_tasktree(
        "tt-plan-route", "Prove the claim.", config, {}, complete_fn=complete)
    assert result["status"] == "completed", result.get("detail")
    assert result["agent_source"] == "mode_plan"
    assert result["agent_plan"]["roles"] == {
        "lead": "pi", "helper-1": "opencode", "helper-2": "hermes"}
    assert result["lead"] == "pi"
    assert result["helpers"] == ["opencode", "hermes"]
    assert result["roles"] == {"lead": "pi", "helper-1": "opencode",
                               "helper-2": "hermes"}
    assert {row["role_slot"] for row in result["agents"]} == {
        "lead", "helper-1", "helper-2"}
    assert seen[0] == ("lead_plan", "pi", "lead", "pi")
    assert ("lead_synthesis", "pi", "lead", "pi") in seen
    assert {name for kind, name, _slot, _harness in seen
            if kind == "helper"} == {"opencode", "hermes"}

    # Reassigning roles in the saved plan changes who leads and who helps.
    config["modes"]["swarm_tasktree"]["roles"] = {
        "lead": "hermes", "helper-1": "pi", "helper-2": "opencode"}
    seen.clear()
    result2 = swarm_tasktree.run_swarm_tasktree(
        "tt-plan-route-2", "Prove the claim.", config, {},
        complete_fn=complete)
    assert result2["status"] == "completed"
    assert result2["lead"] == "hermes"
    assert result2["helpers"] == ["pi", "opencode"]
    assert seen[0] == ("lead_plan", "hermes", "lead", "hermes")
    assert {name for kind, name, _slot, _harness in seen
            if kind == "helper"} == {"pi", "opencode"}


def test_tasktree_mode_refuses_missing_harness_route_early(tmp_path, monkeypatch):
    from adverge.config.loader import clear_config_cache
    from adverge.modes import swarm_tasktree

    config_path = tmp_path / "config.json"
    (tmp_path / "agents.yaml").write_text(
        "agents:\n  - id: a1\n    harness: pi\n    command: \"/bin/sh stub.sh\"\n",
        encoding="utf-8")
    config = {
        "agent_matrix": {"enabled": True, "revision": 1,
                         "cells": {"pi": {"llm": "missing-llm", "enabled": True}},
                         "workflows": {"default": {"members": {"pi": "active"}}}},
        "modes": {"swarm_tasktree": {
            "pool": ["pi"], "min_agents": 2, "lead_review_every": 0}},
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setenv("ADVERGE_CONFIG", str(config_path))
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    clear_config_cache()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("adverge.retrieval.session.tasks_root",
                        lambda: tmp_path / "tasks")
    result = swarm_tasktree.run_swarm_tasktree(
        "tt-no-route", "Prove the claim.", config, {})
    assert result["status"] == "failed"
    assert result["error"] in ("tasktree_team_incomplete",
                               "tasktree_route_unavailable", "agent_plan_invalid")
    assert result["detail"]


def test_tasktree_mode_default_completion_uses_each_harness_route(tmp_path, monkeypatch):
    from adverge.config.loader import clear_config_cache
    from adverge.inference import chat
    from adverge.modes import swarm_tasktree

    config_path = tmp_path / "config.json"
    (tmp_path / "agents.yaml").write_text(
        "agents:\n" + "".join(
            "  - id: a%d\n    harness: %s\n    command: \"/bin/sh stub.sh\"\n"
            % (index, harness)
            for index, harness in enumerate(("opencode", "pi"), 1)),
        encoding="utf-8")
    config = {
        "agent_matrix": {"enabled": True, "revision": 1,
                         "cells": {
                             "opencode": {"llm": "llm-a", "enabled": True},
                             "pi": {"llm": "llm-b", "enabled": True},
                         },
                         "workflows": {"default": {"members": {
                             "opencode": "active", "pi": "active"}}}},
        "routing_overrides": {"providers": [
            {"id": "llm-a", "provider": "deepseek", "model": "m-a",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"},
            {"id": "llm-b", "provider": "deepseek", "model": "m-b",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"},
        ]},
        "modes": {"swarm_tasktree": {
            "pool": ["opencode", "pi"], "min_agents": 2,
            "lead_review_every": 0, "max_calls": 10}},
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setenv("ADVERGE_CONFIG", str(config_path))
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    clear_config_cache()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("adverge.retrieval.session.tasks_root",
                        lambda: tmp_path / "tasks")
    calls = []

    def fake_complete(record, prompt, **kwargs):
        calls.append((str(record.get("id") or ""), kwargs.get("model"), prompt))
        if "Every task in the tree has landed" in prompt:
            return {"text": "FINAL: routed synthesis"}
        if "STATEMENT:" in prompt:
            return {"text": "STATEMENT: first\nSTATEMENT: second"}
        return {"text": "RESULT: routed helper result"}

    monkeypatch.setattr(chat, "complete", fake_complete)
    monkeypatch.setattr("adverge.retrieval.synthesize.synthesis_key_for",
                        lambda record: "test-key")
    result = swarm_tasktree.run_swarm_tasktree(
        "tt-routed", "Prove the claim.", config, {})
    assert result["status"] == "completed", result.get("detail")
    # Lead is selected[0] = opencode (llm-a/m-a); helper pi uses llm-b/m-b.
    assert result["lead"] == "opencode"
    assert result["helpers"] == ["pi"]
    assert result["routes"]["opencode"]["model"] == "m-a"
    assert result["routes"]["pi"]["model"] == "m-b"
    record_models = {(record_id, model) for record_id, model, _prompt in calls}
    assert ("llm-a", "m-a") in record_models
    assert ("llm-b", "m-b") in record_models
    helper_prompts = [prompt for _id, model, prompt in calls if model == "m-b"]
    assert helper_prompts and any("You are helper pi" in p for p in helper_prompts)


def test_tasktree_mode_refuses_unrouted_harness_when_no_route_exists(
        tmp_path, monkeypatch):
    from adverge.config.loader import clear_config_cache
    from adverge.modes import swarm_tasktree

    config_path = tmp_path / "config.json"
    (tmp_path / "agents.yaml").write_text(
        "agents:\n" + "".join(
            "  - id: a%d\n    harness: %s\n    command: \"/bin/sh stub.sh\"\n"
            % (index, harness)
            for index, harness in enumerate(("opencode", "pi"), 1)),
        encoding="utf-8")
    config = {
        "agent_matrix": {"enabled": True, "revision": 1,
                         "cells": {
                             "opencode": {"llm": "missing-a", "enabled": True},
                             "pi": {"llm": "missing-b", "enabled": True},
                         },
                         "workflows": {"default": {"members": {
                             "opencode": "active", "pi": "active"}}}},
        "modes": {"swarm_tasktree": {
            "pool": ["opencode", "pi"], "min_agents": 2,
            "lead_review_every": 0}},
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setenv("ADVERGE_CONFIG", str(config_path))
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    clear_config_cache()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("adverge.retrieval.session.tasks_root",
                        lambda: tmp_path / "tasks")
    result = swarm_tasktree.run_swarm_tasktree(
        "tt-route-refused", "Prove the claim.", config, {})
    assert result["status"] == "failed"
    assert result["error"] == "tasktree_route_unavailable"
    assert "Providers & routing" in result["detail"]
    assert not (tmp_path / "tasks" / "tt-route-refused"
                / "coordination" / "board.json").exists()


def test_tasktree_frontend_role_editor_and_routing_preview_contract():
    panel = (FRONTEND / "agent-plan-panel.js").read_text(encoding="utf-8")
    settings = (FRONTEND / "settings-page.js").read_text(encoding="utf-8")
    settings_map = (FRONTEND / "settings-map.js").read_text(encoding="utf-8")
    css = (FRONTEND / "style.css").read_text(encoding="utf-8")
    assert "tasktreeRoleNames" in panel
    assert "tasktreeRoleAssignment" in panel
    assert "Lead and helper roles" in panel
    assert "Each selected harness fills exactly one role" in panel
    assert "swaps the two slots" in panel
    assert "Harness for role " in panel
    assert 'data-role", "role-route"' in panel
    assert "/settings#providers" in panel
    assert "routeSummary(state" in panel
    assert "Settings › Providers & routing" in panel
    assert "innerHTML" not in panel
    assert "Task Tree role" in settings
    assert "task_tree_roles" in settings
    assert "Task Tree team" in settings
    assert "/settings#agents" in settings
    assert "Task Tree lead/helper role slots" in settings_map
    assert ".pf-role-route" in css

    node = (
        "const AP = require(process.argv[1]);"
        "const roster = ['opencode','pi','hermes'].map(id => ({id, schedulable:true}));"
        "const pv = AP._preview({mode:'swarm_tasktree',"
        " data:{roster: roster, routes:{pi:{bound:true,provider_id:'llm-b',route_model:'m-b',schedulable:true}}},"
        " draft:{pool:['opencode','pi','hermes'],min_agents:3,"
        " roles:{'lead':'pi','helper-1':'opencode','helper-2':'hermes'}}});"
        "if (pv.roles.lead!=='pi' || pv.roles['helper-1']!=='opencode' || pv.roles['helper-2']!=='hermes')"
        " throw new Error('preview roles: '+JSON.stringify(pv.roles));"
        "const short = AP._preview({mode:'swarm_tasktree',"
        " data:{roster: roster, routes:{}},"
        " draft:{pool:['opencode'],min_agents:2,roles:{}}});"
        "if (!short.warnings.some(w => w.includes('needs a lead')))"
        " throw new Error('missing short-team warning');"
        "const swapped = AP._swapTasktreeRoles("
        " {lead:'pi','helper-1':'opencode','helper-2':'hermes'}, 'lead', 'hermes');"
        "if (swapped.lead!=='hermes' || swapped['helper-2']!=='pi' || swapped['helper-1']!=='opencode')"
        " throw new Error('swap failed: '+JSON.stringify(swapped));"
        "process.stdout.write('OK');"
    )
    proc = subprocess.run(["node", "-e", node, str(FRONTEND / "agent-plan-panel.js")],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr[-1200:] + proc.stdout[-400:]
    assert proc.stdout.strip() == "OK"


def test_cli_dispatches_tasktree_through_run_pipeline_not_deep_loop(
        tmp_path, monkeypatch):
    import adverge.pipeline.entry as entry
    from adverge.retrieval import cli, pipeline_hook, session

    root = tmp_path / "tasks"
    root.mkdir()
    monkeypatch.setattr(cli, "tasks_root", lambda: root)
    monkeypatch.setattr(session, "tasks_root", lambda: root)
    monkeypatch.chdir(tmp_path)
    recorded = {}

    def fake_pipeline(task_id, task_description, session_config=None):
        recorded.update(task_id=task_id, task=task_description,
                        session=session_config)
        return {"mode": "swarm_tasktree", "status": "completed",
                "verdict": "ACCEPT", "lead": "pi", "helpers": ["opencode"],
                "roles": {"lead": "pi", "helper-1": "opencode"},
                "final_output": str(root / task_id / "final" / "verified_result.md"),
                "task_tree": {"path": "coordination/board.json"}}

    monkeypatch.setattr(entry, "run_pipeline", fake_pipeline)
    monkeypatch.setattr(cli, "_load_config", lambda: {})
    monkeypatch.setattr(pipeline_hook, "pre_generate",
                        lambda *a, **k: (_ for _ in ()).throw(
                            AssertionError("deep-research loop must not run")))
    args = cli.build_parser().parse_args(
        ["run", "prove it", "--mode", "swarm_tasktree"])
    out = cli._run_task("prove it", args)
    assert out["mode"] == "swarm_tasktree"
    assert out["status"] == "completed"
    assert recorded["session"]["mode"] == "swarm_tasktree"
    assert recorded["session"]["task_id"] == out["task_id"]
    assert Path(recorded["session"]["task_dir"]) == root / out["task_id"]
    assert cli._run_exit_code(out) == 0
    assert cli._run_exit_code({"mode": "swarm_tasktree", "status": "failed"}) == 1


def test_tasktree_request_delegates_and_status_route_reports_it(
        tmp_path, monkeypatch):
    from gui.backend import research_routes
    from adverge.retrieval import pipeline_hook

    root = tmp_path / "tasks"
    task_dir = root / "tt-status"
    task_dir.mkdir(parents=True)
    (task_dir / "task.md").write_text("prove it", encoding="utf-8")
    (task_dir / "research_request.json").write_text(json.dumps({
        "mode": "swarm_tasktree", "category": "general"}), encoding="utf-8")
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": "tt-status", "mode": "swarm_tasktree",
        "status": "completed", "verdict": "ACCEPT",
        "lead": "pi", "helpers": ["opencode", "hermes"],
        "roles": {"lead": "pi", "helper-1": "opencode",
                  "helper-2": "hermes"},
        "calls_count": 5,
        "final_output": str(task_dir / "final" / "verified_result.md"),
        "task_tree": {"path": "coordination/board.json", "root": "t1",
                      "progress": {"complete": True, "landed": 3, "total": 3}},
    }), encoding="utf-8")
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: root)
    status, reply = research_routes.h_research_status({})
    assert status == 200
    payload = reply["payload"]
    assert payload["mode"] == "swarm_tasktree"
    assert payload["phase"] == "completed"
    assert payload["lead"] == "pi"
    assert payload["helpers"] == ["opencode", "hermes"]
    assert payload["roles"]["lead"] == "pi"
    assert payload["task_tree"]["lead"] == "pi"
    assert payload["task_tree"]["progress"]["complete"] is True
    # per-task status answer works too
    status2, reply2 = research_routes.h_research_status({"task_id": "tt-status"})
    assert status2 == 200
    assert reply2["payload"]["mode"] == "swarm_tasktree"

    # The deep-research hook must not open a session for this request.
    monkeypatch.setattr(pipeline_hook, "tasks_root", lambda: root)
    delegated = pipeline_hook.pre_generate("tt-status", "prove it", "general",
                                           {}, force=True)
    assert delegated["research"]["phase"] == "delegated"
    assert not (task_dir / "research_session.json").exists()


def test_tasktree_stop_and_recovery_respect_terminal_result(tmp_path, monkeypatch):
    from gui.backend import ask_routes

    root = tmp_path / "tasks"
    task_dir = root / "tt-done"
    task_dir.mkdir(parents=True)
    (task_dir / "task.md").write_text("prove it", encoding="utf-8")
    (task_dir / "research_request.json").write_text(json.dumps({
        "mode": "swarm_tasktree", "category": "general"}), encoding="utf-8")
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": "tt-done", "mode": "swarm_tasktree",
        "status": "completed"}), encoding="utf-8")
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: root)
    code, reply = ask_routes.h_research_stop({"task_id": "tt-done"})
    assert code == 409 and reply["error"] == "not_running"
    monkeypatch.setattr(ask_routes, "_ACTIVE", {})
    assert ask_routes.recover_interrupted()["requeued"] == []
