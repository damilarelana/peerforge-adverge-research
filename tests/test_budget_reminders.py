"""Time-remaining reminders on RunBudget and in the engine (Fable 5.2)."""
from __future__ import annotations

import time

from adverge.budget.limits import REMINDER_FRACTIONS, RunBudget


def test_budget_reminders_cross_each_threshold_once():
    now = [100.0]
    budget = RunBudget(max_wall_seconds=100, clock=lambda: now[0])
    assert budget.remaining_s() == 100.0
    assert budget.take_reminder() is None
    now[0] = 126.0
    first = budget.take_reminder()
    assert first["threshold"] == 0.25
    assert first["remaining_s"] == 74.0
    assert "TIME" not in first["text"] and "remaining" in first["text"]
    assert budget.take_reminder() is None
    now[0] = 191.0
    due = [budget.take_reminder()]
    while due[-1] is not None and len(due) < len(REMINDER_FRACTIONS):
        due.append(budget.take_reminder())
    thresholds = [row["threshold"] for row in due if row]
    assert thresholds == [0.5, 0.75, 0.9]
    assert budget.to_dict()["reminders_sent"] == 4
    now[0] = 500.0
    assert budget.to_dict()["remaining_s"] == 0.0


def test_unarmed_budget_never_invents_a_reminder():
    budget = RunBudget(max_agent_calls=2)
    assert budget.remaining_s() is None
    assert budget.take_reminder() is None
    assert budget.to_dict()["remaining_s"] is None
    assert budget.to_dict()["reminders_sent"] == 0


def test_engine_puts_reminder_in_prompt_and_result(tmp_path):
    from adverge.runner.engine import plan_for, run_plan

    script = tmp_path / "stub.sh"
    script.write_text(
        "#!/bin/sh\nprompt=$(cat)\nprintf '%s\\n---\\n' \"$prompt\" >> \"$LOG\"\n"
        "sleep 0.35\ncase \"$prompt\" in\n"
        "  *\"PHASE: CRITIQUE\"*) echo NO_OBJECTIONS ;;\n"
        "  *) echo '# draft' ;;\nesac\n",
        encoding="utf-8")
    script.chmod(0o755)
    rows = []
    for index, harness in enumerate(("hermes", "pi", "opencode"), 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n"
                    % (index, harness, script))
    (tmp_path / "agents.yaml").write_text("agents:\n" + "".join(rows),
                                           encoding="utf-8")
    cells = {name: {"llm": "llm-a", "enabled": True, "notes": "", "updated_at": 0.0}
             for name in ("hermes", "pi", "opencode")}
    config = {
        "agent_matrix": {"enabled": True, "revision": 1, "cells": cells,
                         "workflows": {}},
        "agent_membership": {
            "enabled": True, "max_rounds": 1,
            "verify_command": "sh -c 'exit 0'",
            "loss_policy": {"on_degrade": "ask",
                            "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": "mode_minimum",
                            "quorum_floor": 2, "allow_last_agent_standing": True},
        },
        "routing_overrides": {"providers": [
            {"id": "llm-a", "provider": "deepseek",
             "model": "deepseek-v4-flash",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"}]},
    }
    prompts = []

    class Result:
        returncode = 0
        stdout = "# draft"

    def spawn(spec, invocation, prompt, cwd):
        prompts.append(prompt)
        if len(prompts) == 1:
            time.sleep(0.6)
        reply = Result()
        reply.stdout = "NO_OBJECTIONS" if "PHASE: CRITIQUE" in prompt else "# draft"
        return reply

    result = run_plan(
        "reminders", "Write a short note.", config=config,
        session_config={"mode": "swarm_convergence",
                        "max_wall_seconds": 2.0},
        plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp_path)
    assert any("TIME REMAINING" in prompt for prompt in prompts)
    assert result.get("budget", {}).get("reminders_sent", 0) >= 1
    assert result.get("reminders")
    assert result["reminders"][0]["remaining_s"] <= 2.0
