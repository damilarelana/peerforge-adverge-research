"""PART 386 — per-model context fitting for the adversarial phases."""
from __future__ import annotations

import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
sys.path.insert(0, str(ROOT))

from adverge.runner import context_budget  # noqa: E402
from adverge.runner.context_budget import fit_prompt, window_for_record  # noqa: E402


def test_the_matching_model_row_wins_over_the_record_default():
    record = {
        "context_window": 8192,
        "models": [
            {"id": "small", "context_window": 4096},
            {"id": "inkling-2-mini-sq-20", "contextMax": 65536},
        ],
    }
    assert window_for_record(record, "small") == 4096
    assert window_for_record(record, "inkling-2-mini-sq-20") == 65536
    assert window_for_record({"model": "x", "models": []}, "x") is None


def test_a_local_record_is_capped_at_8k_and_an_unknown_window_is_4k():
    capped = {"base_url": "http://127.0.0.1:47831/v1",
              "models": [{"id": "m", "contextMax": 65536}]}
    assert window_for_record(capped, "m") == 8192
    unknown = {"base_url": "http://localhost:8080/v1", "models": []}
    assert window_for_record(unknown, "m") == 4096
    cloud = {"base_url": "https://api.example/v1",
             "models": [{"id": "m", "context_window": 1000000}]}
    assert window_for_record(cloud, "m") == 1000000


def test_a_local_4k_window_is_not_raised_to_8k():
    local = {"base_url": "http://127.0.0.1:11434/v1",
             "models": [{"id": "small", "context_length": 4096,
                         "contextMax": 65536}]}
    assert window_for_record(local, "small") == 4096


def test_strata_style_meta_n_ctx_is_read():
    assert window_for_record(
        {"models": [{"id": "m", "meta": {"n_ctx": 65536}}]}, "m") == 65536


def test_a_prompt_that_fits_is_returned_unchanged():
    prompt = "PHASE: GENERATE\n" + ("x" * 400)
    kept, facts = fit_prompt(prompt, 8192)
    assert kept is prompt
    assert facts["applied"] is False and facts["reason"] == "fits"


def test_an_over_window_prompt_keeps_the_head_and_tail_and_a_marker():
    prompt = "HEAD " + ("m" * 20000) + " TAIL"
    kept, facts = fit_prompt(prompt, 2048, reserve_tokens=256)
    assert facts["applied"] is True
    assert facts["window"] == 2048
    assert kept.startswith("HEAD ")
    assert kept.endswith(" TAIL")
    assert "context-budget cut" in kept
    assert len(kept) < len(prompt)
    assert facts["kept_tokens_est"] < facts["prompt_tokens_est"]


def test_a_buried_citation_survives_the_compaction():
    prompt = ("HEAD " + ("x" * 20000) + "\n## Findings\n"
              "[12] The trial reported no effect on mortality.\n"
              + ("y" * 20000) + " TAIL")
    kept, facts = fit_prompt(prompt, 2048, reserve_tokens=256)
    assert facts["applied"] is True
    assert "[12]" in kept
    assert "no effect" in kept
    assert kept.endswith(" TAIL")


def test_an_unknown_window_never_truncates():
    prompt = "x" * 100000
    kept, facts = fit_prompt(prompt, None)
    assert kept is prompt
    assert facts["reason"] == "window_not_published"


def test_the_window_reaches_the_spawn_environment():
    from dataclasses import dataclass

    @dataclass
    class Invocation:
        env: dict

    inv = context_budget.with_context_env(Invocation({"A": "1"}), 65536, True)
    assert inv.env["PEERFORGE_CONTEXT_WINDOW"] == "65536"
    assert inv.env["PEERFORGE_CONTEXT_TRUNCATED"] == "1"
    assert inv.env["A"] == "1"


def test_estimate_is_named_and_conservative():
    assert context_budget.estimate_tokens("") == 1
    assert context_budget.estimate_tokens("abcd") == 1
    assert context_budget.estimate_tokens("a" * 4096) == 1024


def test_local_8k_and_cloud_1m_harnesses_do_not_share_a_budget(tmp_path):
    """One long draft reaches both cells; the local cell gets 8K, not the cloud's 1M."""
    from tests.test_part330_budget import FakeProc, _config, _workspace
    from adverge.runner.engine import plan_for, run_plan

    _workspace(tmp_path)
    config = _config(("hermes", "pi"))
    config["agent_matrix"]["cells"]["hermes"]["llm"] = "llm-a"
    config["agent_matrix"]["cells"]["pi"]["llm"] = "llm-b"
    config["routing_overrides"]["providers"] = [
        {"id": "llm-a", "provider": "strata", "model": "inkling-2-mini-sq-10",
         "base_url": "http://127.0.0.1:47831/v1", "local": True,
         "models": [{"id": "inkling-2-mini-sq-10", "contextMax": 65536}]},
        {"id": "llm-b", "provider": "deepseek", "model": "deepseek-v4-flash",
         "base_url": "https://api.deepseek.com/v1",
         "api_key_env": "DEEPSEEK_API_KEY",
         "models": [{"id": "deepseek-v4-flash", "context_window": 1000000}]},
    ]
    seen = []

    def spawn(spec, invocation, prompt, task_dir):
        seen.append({
            "harness": spec.harness,
            "prompt": prompt,
            "window": invocation.env.get("PEERFORGE_CONTEXT_WINDOW"),
            "truncated": invocation.env.get("PEERFORGE_CONTEXT_TRUNCATED"),
        })

        class Proc(FakeProc):
            stdout = "# draft\n" + ("x" * 300000)

        return Proc()

    run_plan("t386-mixed", "y" * 300000, config=config,
             session_config={"mode": "swarm_convergence", "category": "general"},
             plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp_path)
    hermes = [row for row in seen if row["harness"] == "hermes"]
    pi = [row for row in seen if row["harness"] == "pi"]
    assert hermes and pi
    # The local cell never receives the 1M cell's allowance.
    assert all(row["window"] == "8192" for row in hermes)
    assert all(row["truncated"] == "1" for row in hermes)
    assert all(len(row["prompt"]) <= 28680 for row in hermes)
    # The 1M cell is not cut by the local 8K budget.
    assert all(row["window"] == "1000000" for row in pi)
    assert all(row["truncated"] is None for row in pi)
    assert all(len(row["prompt"]) > 300000 for row in pi)
    # Critique/revise prompts are fitted too, including the peer draft.
    assert len(hermes) >= 2 and len(pi) >= 2


def test_the_engine_fits_each_phase_to_the_mapped_model_window(tmp_path):
    from tests.test_part330_budget import FakeProc, _config, _workspace
    from adverge.runner.engine import plan_for, run_plan

    _workspace(tmp_path)
    config = _config(("hermes", "pi"))
    config["routing_overrides"]["providers"][0]["models"] = [
        {"id": "deepseek-v4-flash", "context_window": 1024}]
    seen = []

    def spawn(spec, invocation, prompt, task_dir):
        seen.append((len(prompt), dict(invocation.env)))

        class Proc(FakeProc):
            stdout = "# draft"

        return Proc()

    run_plan("t386", "x" * 40000, config=config,
             session_config={"mode": "swarm_convergence", "category": "general"},
             plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp_path)
    assert seen
    for length, env in seen:
        assert env["PEERFORGE_CONTEXT_WINDOW"] == "1024"
        assert env["PEERFORGE_CONTEXT_TRUNCATED"] == "1"
        assert length <= 1024
