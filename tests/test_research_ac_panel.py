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
    assert ac.estimated_calls("swarm_verifier") == 4
    assert ac.estimated_calls("swarm_phased") == 4
    assert ac.utility_role("swarm_convergence") == "chair"
    assert ac.utility_role("swarm_sequential") == "step1"


def test_a_convergence_panel_runs_two_independent_drafts_then_chair_reconciles(monkeypatch):
    routes = [_route("draft-1"), _route("draft-2"), _route("chair")]
    calls = []

    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))
    monkeypatch.setattr(synthesize, "_claims", lambda records, question="": [{"id": "c1", "text": "x"}])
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


def test_a_verifier_panel_makes_three_candidates_and_a_verifier_call(monkeypatch):
    routes = [_route("candidate-1"), _route("candidate-2"), _route("candidate-3"),
              _route("verifier")]
    calls = []
    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))
    monkeypatch.setattr(synthesize, "_claims", lambda records, question="": [{"id": "c1", "text": "x"}])
    monkeypatch.setattr(synthesize, "build_prompt", lambda q, claims: "prompt")
    monkeypatch.setattr(synthesize, "build_reconciliation_prompt",
                        lambda q, claims, drafts, role: "verifier prompt")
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
    assert calls == ["candidate-1", "candidate-2", "candidate-3", "verifier"]
    assert out["convergence"]["policy"] == "three-candidates-then-verifier"
    assert out["status"] == "fallback"
    assert out["reason"] == "panel_no_grounded_candidate"


def test_a_phased_panel_runs_explorers_prover_and_judge(monkeypatch):
    routes = [_route("explorer-1"), _route("explorer-2"),
              _route("prover"), _route("judge")]
    calls = []
    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))
    monkeypatch.setattr(synthesize, "_claims", lambda records, question="": [{"id": "c1", "text": "x"}])
    monkeypatch.setattr(synthesize, "build_prompt", lambda q, claims: "prompt")
    monkeypatch.setattr(synthesize, "build_reconciliation_prompt",
                        lambda q, claims, drafts, role: role + " prompt")
    monkeypatch.setattr(synthesize, "build_revision_prompt",
                        lambda q, claims, prior, role, **kw: role + " prompt")
    monkeypatch.setattr(synthesize, "write_result", lambda out, task_dir=None: out)

    def fake_run(question, records, config, **kwargs):
        calls.append(kwargs["role"])
        return {"status": "ok", "sections": [{"heading": "A", "paragraphs": []}],
                "entailment": {"entailed": 1}, "validation": {"accepted": 1},
                "usage": {"input_tokens": 1, "output_tokens": 1},
                "provider_id": kwargs["route"][1], "model": kwargs["route"][2],
                "reason": ""}

    monkeypatch.setattr(synthesize, "run", fake_run)
    out = ac.run_panel("q", [object()], {"retrieval": {"synthesis": {}}},
                       mode="swarm_phased")
    assert calls == ["explorer-1", "explorer-2", "prover", "judge"]
    assert out["convergence"]["policy"] == "explore-prove-judge"
    assert out["status"] == "ok"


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


def test_revision_prompt_includes_structured_gate_findings_only_when_given():
    claims = [{"id": "c1", "text": "AlphaFold predicts 3D coordinates"}]
    prior = [{"heading": "Answer", "paragraphs": [{"text": "A previous paragraph."}]}]
    plain = synthesize.build_revision_prompt("question", claims, prior, "fixer")
    assert "GATE FINDINGS" not in plain
    assert "A previous paragraph." in plain
    finding = {
        "title": "Unsupported attribution", "clause": "claims match cited work",
        "evidence": "Key claims says 10,000 validated", "remediation": "mark unsupported",
    }
    repaired = synthesize.build_revision_prompt(
        "question", claims, prior, "fixer", findings=[finding])
    assert "GATE FINDINGS" in repaired
    assert "PROBLEM: Unsupported attribution" in repaired
    assert "CONTRACT CLAUSE: claims match cited work" in repaired
    assert "EVIDENCE: Key claims says 10,000 validated" in repaired
    assert "SUGGESTED SOLUTION: mark unsupported" in repaired
    assert "A previous paragraph." in repaired


def test_run_panel_reenters_synthesis_stage_with_prior_draft_and_tickets(monkeypatch):
    routes = [_route("draft-1"), _route("draft-2"), _route("chair")]
    prompts = {}
    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))
    monkeypatch.setattr(synthesize, "_claims", lambda records, question="": [{"id": "c1", "text": "x"}])
    monkeypatch.setattr(synthesize, "build_prompt", lambda q, claims: "fresh prompt")
    monkeypatch.setattr(synthesize, "write_result", lambda out, task_dir=None: out)

    def fake_run(question, records, config, **kwargs):
        role = kwargs["role"]
        prompts[role] = kwargs.get("prompt_override")
        return {"status": "ok", "sections": [{"heading": "A", "paragraphs": [{"text": "y"}]}],
                "entailment": {"entailed": 1}, "validation": {"accepted": 1},
                "usage": {"input_tokens": 1, "output_tokens": 1},
                "provider_id": kwargs["route"][1], "model": kwargs["route"][2],
                "reason": ""}

    monkeypatch.setattr(synthesize, "run", fake_run)
    prior = {"status": "ok", "sections": [{"heading": "Answer",
                                           "paragraphs": [{"text": "Original draft."}]}]}
    ticket = {"title": "Missing caveat", "clause": "must flag conflict",
              "evidence": "section B", "remediation": "add caveat"}
    out = ac.run_panel("q", [object()], {"retrieval": {"synthesis": {}}},
                       mode="swarm_convergence", prior_synthesis=prior,
                       repair_tickets=[ticket])
    assert set(prompts) == {"draft-1", "draft-2", "chair"}
    for prompt in prompts.values():
        assert "Original draft." in prompt
        assert "PROBLEM: Missing caveat" in prompt
        assert "SUGGESTED SOLUTION: add caveat" in prompt
        assert prompt != "fresh prompt"
    assert out["repair"]["stage"] == "synthesis"
    assert out["repair"]["mode"] == "stage_reentry"
    assert out["repair"]["tickets"] == 1


def test_run_panel_solo_repair_reenters_with_revision_prompt(monkeypatch):
    captured = {}
    monkeypatch.setattr(synthesize, "_claims", lambda records, question="": [{"id": "c1", "text": "x"}])
    monkeypatch.setattr(synthesize, "build_prompt", lambda q, claims: "base prompt")

    def fake_run(question, records, config, **kwargs):
        captured.update(kwargs)
        return {"status": "ok", "sections": [{"heading": "A", "paragraphs": [{"text": "fixed"}]}],
                "entailment": {"entailed": 1}, "validation": {"accepted": 1},
                "usage": {}, "reason": ""}

    monkeypatch.setattr(synthesize, "run", fake_run)
    prior = {"status": "ok", "sections": [{"heading": "Answer",
                                           "paragraphs": [{"text": "Original solo draft."}]}]}
    ticket = {"title": "Wrong DOI", "clause": "verified refs", "evidence": "[2]",
              "remediation": "render audit metadata"}
    out = ac.run_panel("q", [object()], {"retrieval": {"synthesis": {}}},
                       mode="swarm_solo", prior_synthesis=prior,
                       repair_tickets=[ticket])
    assert captured["role"] == "fixer"
    assert "Original solo draft." in captured["prompt_override"]
    assert "PROBLEM: Wrong DOI" in captured["prompt_override"]
    assert out["repair"]["mode"] == "stage_reentry"
