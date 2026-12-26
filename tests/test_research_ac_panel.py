"""The research AC panel: mode -> number of synthesis calls, not a label."""
from __future__ import annotations

from pathlib import Path

from adverge.retrieval import ac, synthesize


def _route(role):
    return {"role": role, "record": {"id": "r-" + role, "model": "m-" + role,
                                     "key_required": False},
            "provider_id": "r-" + role, "model": "m-" + role,
            "temperature": 0.1}


def test_the_ladder_has_distinct_call_counts_and_utility_roles():
    assert ac.estimated_calls("swarm_solo") == 1
    assert ac.estimated_calls("swarm_relay") == 3
    assert ac.estimated_calls("swarm_sidekick") == 2
    assert ac.estimated_calls("swarm_convergence") == 3
    assert ac.estimated_calls("swarm_verifier") == 3
    assert ac.utility_role("swarm_convergence") == "chair"
    assert ac.utility_role("swarm_sequential") == "step1"


def test_a_convergence_panel_runs_two_independent_drafts_then_chair_reconciles(monkeypatch):
    routes = [_route("draft-1"), _route("draft-2"), _route("chair")]
    calls = []

    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))
    monkeypatch.setattr(synthesize, "_claims", lambda records: [{"id": "c1", "text": "x"}])
    monkeypatch.setattr(synthesize, "build_prompt", lambda q, claims: "prompt")
    monkeypatch.setattr(synthesize, "build_reconciliation_prompt",
                        lambda q, claims, drafts, role: "reconcile")
    monkeypatch.setattr(synthesize, "write_result", lambda out, task_dir=None: out)

    prompts = {}
    def fake_run(question, records, config, **kwargs):
        calls.append(kwargs["role"])
        prompts[kwargs["role"]] = kwargs.get("prompt_override")
        return {"status": "ok", "sections": [{"heading": "A", "paragraphs": []}],
                "entailment": {"entailed": 1}, "validation": {"accepted": 1},
                "usage": {"input_tokens": 2, "output_tokens": 3},
                "provider_id": kwargs["route"][1], "model": kwargs["route"][2],
                "reason": ""}

    monkeypatch.setattr(synthesize, "run", fake_run)
    out = ac.run_panel("q", [object()], {"retrieval": {"synthesis": {}}},
                       mode="swarm_convergence")
    assert calls == ["draft-1", "draft-2", "chair"]
    assert prompts["draft-2"] == "prompt"
    assert prompts["chair"] == "reconcile"
    assert "topology" not in out
    assert "topology_applied" not in out
    assert out["mode"] == "swarm_convergence"
    assert out["drafts"] == 3
    assert len(out["panel"]) == 3
    assert out["usage"] == {"input_tokens": 6, "output_tokens": 9}
    assert out["selected"] in (0, 1, 2)


def test_a_verifier_panel_makes_three_independent_candidates(monkeypatch):
    routes = [_route("candidate-1"), _route("candidate-2"), _route("candidate-3")]
    calls = []
    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))
    monkeypatch.setattr(synthesize, "_claims", lambda records: [{"id": "c1", "text": "x"}])
    monkeypatch.setattr(synthesize, "build_prompt", lambda q, claims: "prompt")
    monkeypatch.setattr(synthesize, "write_result", lambda out, task_dir=None: out)

    def fake_run(question, records, config, **kwargs):
        calls.append(kwargs["role"])
        return {"status": "ok", "sections": [], "entailment": {"entailed": 0},
                "validation": {"accepted": 0},
                "usage": {"input_tokens": 1, "output_tokens": 1},
                "provider_id": kwargs["route"][1], "model": kwargs["route"][2],
                "reason": ""}

    monkeypatch.setattr(synthesize, "run", fake_run)
    out = ac.run_panel("q", [object()], {"retrieval": {"synthesis": {}}},
                       mode="swarm_verifier")
    assert calls == ["candidate-1", "candidate-2", "candidate-3"]
    assert out["status"] == "fallback"
    assert out["reason"] == "panel_no_grounded_candidate"


def test_utility_route_is_the_mode_role_or_named_fallback():
    from adverge.retrieval import ac

    routes = [{"role": "draft-1"}, {"role": "draft-2"}, {"role": "chair"}]
    assert ac.utility_route(routes, "swarm_convergence") is routes[2]
    assert ac.utility_route(routes, "swarm_verifier") is None
    assert "entailment_judge" in ac.UTILITY_CALLS


def test_enabled_utility_passes_one_judge_route_to_every_candidate(monkeypatch):
    from adverge.retrieval import ac, synthesize

    routes = [
        {"role": "draft-1", "record": {"id": "r1"}, "provider_id": "p1", "model": "m1"},
        {"role": "draft-2", "record": {"id": "r2"}, "provider_id": "p2", "model": "m2"},
        {"role": "chair", "record": {"id": "r3"}, "provider_id": "p3", "model": "m3"},
    ]
    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))
    seen = []

    def fake_run(question, records, config, **kwargs):
        seen.append(kwargs.get("entailment_routes"))
        return {"sections": [{"heading": "A", "paragraphs": [{"text": "x"}]}],
                "entailment": {"entailed": 1}, "validation": {"accepted": 1},
                "status": "ok", "usage": {}, "role": kwargs.get("role")}

    monkeypatch.setattr(synthesize, "run", fake_run)
    out = ac.run_panel("q", [], {}, mode="swarm_convergence", utility=True)
    assert out["utility"] is True
    assert out["utility_route"] == "mode_role"
    assert len(seen) == 3
    for routes in seen:
        assert [row["role"] for row in routes] == ["judge-1", "judge-2", "judge-3"]
        assert [(row["record"]["id"], row["provider_id"], row["model"])
                for row in routes] == [("r1", "p1", "m1"),
                                       ("r2", "p2", "m2"),
                                       ("r3", "p3", "m3")]
    assert out["judge_mode"] == "swarm_convergence"
    assert out["judge_calls_planned"] == 3
