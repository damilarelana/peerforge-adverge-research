"""Research mode ceilings and the final artifact every plan leaves."""
from __future__ import annotations

from adverge.runner.engine import plan_for, run_plan
from tests.test_part330_budget import _config, _workspace
from tests.test_swarm_verifier_mode import _spawn


def test_solo_is_one_agent_and_one_round(tmp_path):
    texts = {"hermes": "# hermes", "pi": "# pi", "opencode": "# opencode"}
    _workspace(tmp_path, tuple(texts))
    config = _config(tuple(texts), max_rounds=3)
    spawn, seen = _spawn(texts)
    result = run_plan("solo", "Answer.", config=config,
                      session_config={"mode": "swarm_solo"},
                      plan=plan_for("swarm_solo"), spawn=spawn, root=tmp_path)

    assert len(seen) == 1
    assert seen[0]["harness"] == "hermes"
    assert result["winner"] == "hermes"
    final = tmp_path / "tasks" / "solo" / "final" / "stage_output.md"
    assert final.exists()
    assert final.read_text(encoding="utf-8").strip() == "# hermes"


def test_session_agents_select_the_run_pool(tmp_path):
    texts = {"hermes": "# hermes", "pi": "# pi", "opencode": "# opencode"}
    _workspace(tmp_path, tuple(texts))
    config = _config(tuple(texts), max_rounds=1)
    spawn, seen = _spawn(texts)
    result = run_plan("chosen", "Answer.", config=config,
                      session_config={"mode": "swarm_solo", "agents": ["pi"]},
                      plan=plan_for("swarm_solo"), spawn=spawn, root=tmp_path)

    assert [row["harness"] for row in seen] == ["pi"]
    assert result["winner"] == "pi"


def test_solo_keeps_its_declared_one_round_even_when_config_asks_three(tmp_path):
    plan = plan_for("swarm_solo")
    assert plan.max_rounds == 1
    assert plan.max_agents == 1


def test_a_recovered_draft_is_a_final_artifact(tmp_path):
    from tests.test_swarm_verifier_mode import _Proc

    texts = {"hermes": "# hermes", "omp": "# omp"}
    _workspace(tmp_path, tuple(texts))
    config = _config(tuple(texts), max_rounds=1)
    calls = []

    def spawn(spec, invocation, prompt, task_dir):
        calls.append(spec.harness)
        if len(calls) == 1:
            return _Proc("", 1)
        return _Proc("# recovered by %s" % spec.harness)

    result = run_plan("recovered", "Answer.", config=config,
                      session_config={"mode": "swarm_solo"},
                      plan=plan_for("swarm_solo"), spawn=spawn, root=tmp_path)

    final = tmp_path / "tasks" / "recovered" / "final" / "stage_output.md"
    assert final.exists()
    assert "recovered" in final.read_text(encoding="utf-8")
    assert result["final_output"] == str(final)
