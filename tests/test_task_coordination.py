"""Task-tree coordination integrated into existing engine and phased modes."""
from __future__ import annotations

import json
from pathlib import Path

from adverge.orchestration.task_coordination import (
    TaskTreeRun,
    coordination_settings,
)


def test_settings_default_on_with_explicit_opt_out_and_invalid_adapter():
    assert coordination_settings({}, {})["enabled"] is True
    assert coordination_settings({"coordination": False}, {})["enabled"] is False
    assert coordination_settings(
        {"coordination": {"adapter": "task_tree", "enabled": False}}, {})["enabled"] is False
    assert coordination_settings(
        {"coordination": {"task_tree": False}}, {})["enabled"] is True
    assert coordination_settings(
        {"coordination": "off"}, {})["enabled"] is False
    unknown = coordination_settings({"coordination": {"adapter": "carrier-pigeon"}},
                                    {})
    assert unknown["enabled"] is False
    assert "unknown_coordination_adapter" in unknown["reason"]
    # session overrides config
    assert coordination_settings({"coordination": True},
                                 {"coordination": False})["enabled"] is False


def test_engine_run_creates_a_task_tree_and_disabled_runs_do_not(tmp_path):
    from adverge.runner.engine import plan_for, run_plan
    from tests.test_part330_budget import _config, _workspace

    class Proc:
        returncode = 0
        stdout = "# drafted answer"

    def spawn(spec, invocation, prompt, task_dir):
        if "PHASE: CRITIQUE" in prompt:
            return type("P", (), {"returncode": 0,
                                  "stdout": "NO_OBJECTIONS"})()
        return Proc()

    harnesses = ("hermes", "pi", "opencode")
    _workspace(tmp_path, harnesses)
    result = run_plan("coord-on", "Write a short note.", config=_config(harnesses),
                      session_config={"mode": "swarm_convergence",
                                      "max_rounds": 1},
                      plan=plan_for("swarm_convergence"), spawn=spawn,
                      root=tmp_path)
    assert result["status"] == "completed"
    coordination = result["coordination"]
    assert coordination["enabled"] is True
    assert coordination["adapter"] == "task_tree"
    assert coordination["progress"]["complete"] is True
    board_path = tmp_path / "tasks" / "coord-on" / "coordination" / "board.json"
    assert board_path.is_file()
    board = json.loads(board_path.read_text(encoding="utf-8"))
    assert board["run_id"] == "coord-on"
    assert any(row["payload"].get("op") == "claim"
               for row in board["board"]["messages"] if row["kind"] == "subtasks")

    disabled_root = tmp_path / "disabled"
    disabled_root.mkdir()
    _workspace(disabled_root, harnesses)
    disabled = run_plan(
        "coord-off", "Write a short note.", config=_config(harnesses),
        session_config={"mode": "swarm_convergence", "max_rounds": 1,
                        "coordination": False},
        plan=plan_for("swarm_convergence"), spawn=spawn, root=disabled_root)
    assert disabled["status"] == "completed"
    assert disabled["coordination"]["enabled"] is False
    assert not (disabled_root / "tasks" / "coord-off" / "coordination"
                / "board.json").exists()


def test_engine_failed_leaf_is_recorded_not_fabricated_as_landed(tmp_path):
    from adverge.runner.engine import plan_for, run_plan
    from tests.test_part330_budget import _config, _workspace

    class Proc:
        returncode = 0
        stdout = "# ok"

    harnesses = ("hermes", "pi")
    _workspace(tmp_path, harnesses)
    attempts = {"count": 0}

    def spawn(spec, invocation, prompt, task_dir):
        attempts["count"] += 1
        if spec.harness == "pi" and "PHASE: GENERATE" in prompt:
            return type("F", (), {"returncode": 1, "stdout": ""})()
        if "PHASE: CRITIQUE" in prompt:
            return type("P", (), {"returncode": 0,
                                  "stdout": "NO_OBJECTIONS"})()
        return Proc()

    result = run_plan("coord-fail", "Write a short note.",
                      config=_config(harnesses), session_config={
                          "mode": "swarm_convergence", "max_rounds": 1,
                          "coordination": True},
                      plan=plan_for("swarm_convergence"), spawn=spawn,
                      root=tmp_path)
    coordination = result["coordination"]
    assert coordination["enabled"] is True
    assert coordination["progress"]["complete"] is False
    assert coordination["progress"]["landed"] >= 1
    board = json.loads((tmp_path / "tasks" / "coord-fail" / "coordination"
                        / "board.json").read_text(encoding="utf-8"))
    notes = [row for row in board["board"]["messages"] if row["kind"] == "notes"]
    assert any("attempt failed" in str(row["payload"].get("text") or "")
               for row in notes)


def test_phased_mode_uses_task_tree_coordination(tmp_path, monkeypatch):
    from adverge.modes import swarm_phased

    def fake_pre_generate(sub_id, description, category, config, force=False,
                          options=None):
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        body = ("VERDICT: ACCEPT\nok\n" if "Result under review" in description
                else "# proof\n\nthe answer\n")
        report.write_text(body, encoding="utf-8")
        return {"research": {"phase": "completed",
                             "report": {"path": str(report)}}}

    def fake_judge(role, prompt, meta, scope):
        return {"text": "VERDICT: ACCEPT\nderived"}

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "phased-coord", "prove the claim",
        {"modes": {"swarm_phased": {"explorers": 1, "team": 1, "rounds": 1,
                                    "workers": 1}}},
        {"category": "general"}, pre_generate_fn=fake_pre_generate,
        judge_fn=fake_judge)
    assert result["status"] == "completed"
    coordination = result["coordination"]
    assert coordination["enabled"] is True
    assert coordination["progress"]["landed"] >= 4
    board_path = tmp_path / "phased-coord" / "coordination" / "board.json"
    assert board_path.is_file()
    board = json.loads(board_path.read_text(encoding="utf-8"))
    kinds = {row["kind"] for row in board["board"]["messages"]}
    assert {"announce", "subtasks", "landed"} <= kinds
