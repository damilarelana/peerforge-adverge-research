"""W3: ``swarm_verifier`` is candidates -> screen -> selection, not convergence.

The research synthesis panel already implements the verifier topology for
retrieval. This suite pins the *mode runner* to the same topology:

* candidates are independent (no critique, no revision, one round);
* the deterministic screen runs per candidate, so a rejected candidate cannot
  win;
* the verifier call chooses only among survivors;
* a verifier that names no valid candidate falls back deterministically and
  says so;
* a failed gate (or no evidence) does not accept a winner.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from adverge.runner import engine
from adverge.runner.engine import (VERDICT_UNVERIFIED,
                                   VERDICT_VERIFICATION_FAILED, plan_for,
                                   run_plan)
from tests.test_part330_budget import _config, _workspace


@dataclass
class _Proc:
    stdout: str
    returncode: int = 0


def _spawn(texts, *, verifier_answer="CANDIDATE: 2", verifier_rc=0,
           verifier_answers=None):
    """Generation returns one text per harness; each verifier call returns a line.

    ``verifier_answers`` is consumed in order so a test can give the first
    verifier a bad answer and the fresh one a good one.
    """
    seen = []
    answers = list(verifier_answers or [verifier_answer])
    state = {"index": 0}

    def spawn(spec, invocation, prompt, task_dir):
        seen.append({"harness": spec.harness, "prompt": prompt})
        if "You are the verifier" in prompt:
            index = min(state["index"], len(answers) - 1)
            state["index"] += 1
            return _Proc(answers[index], verifier_rc)
        return _Proc(texts.get(spec.harness, "# draft"))

    return spawn, seen


def _run(tmp_path, texts, **kwargs):
    harnesses = tuple(texts)
    _workspace(tmp_path, harnesses)
    config = _config(harnesses, max_rounds=1)
    spawn, seen = _spawn(texts, **kwargs)
    result = run_plan(
        "verifier", "Answer the task.", config=config,
        session_config={"mode": "swarm_verifier", "category": "general"},
        plan=plan_for("swarm_verifier"), spawn=spawn, root=tmp_path)
    return result, seen


def test_the_plan_is_not_convergence_shaped():
    verifier = plan_for("swarm_verifier")
    convergence = plan_for("swarm_convergence")

    assert verifier.select == "best_of"
    assert verifier.critique is False and verifier.revise is False
    assert verifier.max_rounds == 1
    assert verifier.roles == ("candidate",)
    assert (verifier.critique, verifier.revise, verifier.max_rounds) != (
        convergence.critique, convergence.revise, convergence.max_rounds)


def test_three_independent_candidates_and_the_verifier_picks_one(tmp_path):
    texts = {"hermes": "# candidate one", "pi": "# candidate two",
             "opencode": "# candidate three"}
    result, seen = _run(tmp_path, texts)

    generated = [row for row in seen if "You are the verifier" not in row["prompt"]]
    assert len(generated) == 3
    # No critique or revision call was made: the candidate set is independent.
    assert all("CRITIQUE" not in row["prompt"] for row in seen)
    assert all("REVISE" not in row["prompt"] for row in seen)

    selection = result["selection"]
    assert selection["method"] == "verifier"
    assert selection["candidates"] == sorted(texts)
    assert selection["rejected"] == []
    # Survivors are sorted by harness, so "CANDIDATE: 2" is the second one.
    assert result["winner"] == selection["survivors"][1]
    assert result["winner_accepted"] is True


def test_a_verifier_without_a_valid_choice_falls_back_and_says_so(tmp_path):
    result, _seen = _run(tmp_path, {"hermes": "# one", "pi": "# two",
                                    "opencode": "# three"},
                         verifier_answer="I cannot decide")

    selection = result["selection"]
    assert selection["method"] == "deterministic_fallback"
    assert selection["chosen"] == selection["survivors"][0]
    assert selection["reason"] == "verifier_gave_no_valid_candidate"
    assert result["winner"] == selection["survivors"][0]


def test_a_stalled_verifier_is_replaced_by_a_fresh_one(tmp_path):
    """W3: a verifier that names no valid candidate does not end the selection.

    A fresh verifier reads the compact handoffs; only when it also fails does
    the deterministic fallback apply.
    """
    result, seen = _run(
        tmp_path, {"hermes": "# one", "pi": "# two", "opencode": "# three"},
        verifier_answers=["CANDIDATE: 9", "CANDIDATE: 2"])

    selection = result["selection"]
    assert selection["method"] == "fresh_verifier"
    assert len(selection["verifiers"]) == 2
    assert selection["verifiers"][0] != selection["verifiers"][1]
    assert result["winner"] == selection["survivors"][1]
    verifier_prompts = [row["prompt"] for row in seen
                        if "You are the verifier" in row["prompt"]]
    assert len(verifier_prompts) == 2
    # The fresh attempt used the compact form: refs, no excerpts.
    assert "excerpt:" not in verifier_prompts[1]
    assert "artifact:" in verifier_prompts[1]


def test_a_second_verifier_failure_falls_back(tmp_path):
    result, _seen = _run(
        tmp_path, {"hermes": "# one", "pi": "# two", "opencode": "# three"},
        verifier_answers=["CANDIDATE: 9", "nope"])

    assert result["selection"]["method"] == "deterministic_fallback"
    assert len(result["selection"]["verifiers"]) == 2


def test_an_out_of_range_choice_is_not_a_choice(tmp_path):
    result, _seen = _run(tmp_path, {"hermes": "# one", "pi": "# two",
                                    "opencode": "# three"},
                         verifier_answer="CANDIDATE: 9")

    assert result["selection"]["method"] == "deterministic_fallback"


def test_a_failed_gate_records_a_winner_but_accepts_none(tmp_path):
    harnesses = ("hermes", "pi", "opencode")
    _workspace(tmp_path, harnesses)
    config = _config(harnesses, max_rounds=1)
    config["agent_membership"]["verify_command"] = "sh -c 'exit 1'"
    spawn, _seen = _spawn({"hermes": "# one", "pi": "# two", "opencode": "# three"})
    result = run_plan("verifier-fail", "Answer.", config=config,
                      session_config={"mode": "swarm_verifier",
                                      "category": "general"},
                      plan=plan_for("swarm_verifier"), spawn=spawn, root=tmp_path)

    assert result["verdict"] == VERDICT_VERIFICATION_FAILED
    assert result["selection"]["method"] == "verifier"
    assert result["winner"] is not None
    assert result["winner_accepted"] is False


def test_unverified_evidence_does_not_accept_a_winner(tmp_path):
    harnesses = ("hermes", "pi", "opencode")
    _workspace(tmp_path, harnesses)
    config = _config(harnesses, max_rounds=1)
    config["agent_membership"].pop("verify_command", None)
    spawn, _seen = _spawn({"hermes": "# one", "pi": "# two", "opencode": "# three"})
    result = run_plan("verifier-unverified", "Answer.", config=config,
                      session_config={"mode": "swarm_verifier",
                                      "category": "general"},
                      plan=plan_for("swarm_verifier"), spawn=spawn, root=tmp_path)

    assert result["verdict"] == VERDICT_UNVERIFIED
    assert result["winner"] is not None
    assert result["winner_accepted"] is False


def test_each_candidate_has_a_handoff_and_the_result_records_the_scopes(tmp_path):
    result, seen = _run(tmp_path, {"hermes": "# one", "pi": "# two",
                                   "opencode": "# three"})

    ids = {row["invocation_id"] for row in result["selection"]["invocations"]}
    assert ids == {
        "verifier.hermes.generate", "verifier.pi.generate",
        "verifier.opencode.generate", "verifier.verifier.select"}

    invocations = tmp_path / "tasks" / "verifier" / "invocations"
    for harness in ("hermes", "pi", "opencode"):
        scope = invocations / ("verifier.%s.generate" % harness)
        handoff = json.loads((scope / "handoff.json").read_text(encoding="utf-8"))
        assert handoff["status"] == "candidate"
        assert handoff["evidence"][0]["artifact"].endswith(".md")
        assert handoff["effects"][0]["kind"] == "artifact"
        assert (scope / "start.json").exists()
        assert (scope / "summary.json").exists()

    # The verifier reads handoffs, not the drafts: its prompt carries the
    # artifact reference and the bounded excerpt.
    verifier_prompt = next(row["prompt"] for row in seen
                           if "You are the verifier" in row["prompt"])
    assert "artifact:" in verifier_prompt
    assert "excerpt:" in verifier_prompt


def test_a_candidate_with_an_unsourced_claim_cannot_win(tmp_path, monkeypatch):
    harnesses = ("hermes", "pi", "opencode")
    _workspace(tmp_path, harnesses)
    config = _config(harnesses, max_rounds=1)
    texts = {"hermes": "# GOOD one", "pi": "# BAD claim", "opencode": "# GOOD two"}
    spawn, _seen = _spawn(texts)
    monkeypatch.setattr(engine, "research_gate", lambda task_id: (
        {"s1": object()},
        lambda text, store: [_Binding(text)],
        _verify_text,
    ))
    monkeypatch.setattr(
        "adverge.retrieval.pipeline_hook.pre_generate",
        lambda *a, **k: {"phase": "completed"})
    result = run_plan("verifier-unsourced", "Answer.", config=config,
                      session_config={"mode": "swarm_verifier",
                                      "category": "general"},
                      plan=plan_for("swarm_verifier"), spawn=spawn, root=tmp_path)

    selection = result["selection"]
    assert [row["candidate"] for row in selection["rejected"]] == ["pi"]
    assert "pi" not in selection["survivors"]
    assert result["winner"] in selection["survivors"]
    # The run-wide gate sees only the winner's text, so the losing candidate's
    # claim cannot fail the run it did not win.
    assert result["verdict"] != VERDICT_VERIFICATION_FAILED


def test_no_survivor_means_no_winner(tmp_path, monkeypatch):
    harnesses = ("hermes", "pi", "opencode")
    _workspace(tmp_path, harnesses)
    config = _config(harnesses, max_rounds=1)
    texts = {"hermes": "# BAD one", "pi": "# BAD two", "opencode": "# BAD three"}
    spawn, _seen = _spawn(texts)
    monkeypatch.setattr(engine, "research_gate", lambda task_id: (
        {"s1": object()},
        lambda text, store: [_Binding(text)],
        _verify_text,
    ))
    monkeypatch.setattr(
        "adverge.retrieval.pipeline_hook.pre_generate",
        lambda *a, **k: {"phase": "completed"})
    result = run_plan("verifier-none", "Answer.", config=config,
                      session_config={"mode": "swarm_verifier",
                                      "category": "general"},
                      plan=plan_for("swarm_verifier"), spawn=spawn, root=tmp_path)

    assert result["winner"] is None
    assert result["winner_accepted"] is False
    assert result["selection"]["reason"] == "no_candidate_passed_the_gate"
    assert result["verdict"] == VERDICT_VERIFICATION_FAILED


class _Binding:
    """The shape ``bind_claims`` returns: an object with ``as_dict()``."""

    def __init__(self, text):
        self._text = text

    def as_dict(self):
        return {"text": self._text}


def _verify_text(bindings, store):
    """A stand-in research gate: any draft containing BAD is unsourced."""
    bad = [{"text": row["text"]} for row in bindings if "BAD" in str(row.get("text"))]
    return {"unsourced": bad}
