"""PART 339 §339.16.2 — the research hook inside `run_plan()`.

Three obligations, each asserted against the real engine with a stub spawn:

  T-339-H1  a task that is not research-shaped runs exactly as before, and the
            result says `research: {phase: "absent"}` rather than pretending;
  T-339-H2  when research completes, the evidence reaches the generator's prompt
            once, marked as data, and the ids are recorded;
  T-339-H3  a claim no stored source can carry fails verification, and the
            research vocabulary's word for it is in `extra`.

The spawn stub and the config builder are the ones PART 330 already uses, so
this test exercises the same matrix engine path a real run takes.
"""
import json
from pathlib import Path

import pytest

from tests.test_part330_budget import FakeProc, _config, _workspace


class ClaimProc(FakeProc):
    """A draft that makes a material claim the store cannot carry."""
    stdout = ("# Semaglutide and MACE\n\n"
              "Semaglutide reduced major adverse cardiovascular events by 26% "
              "(hazard ratio 0.74, n=3297).")


def _run(tmp: Path, question: str = "Write a short note.", category: str = "general",
         proc=None):
    from adverge.runner.engine import plan_for, run_plan

    tmp.mkdir(parents=True, exist_ok=True)
    _workspace(tmp)
    prompts = []

    def spawn(spec, invocation, prompt, task_dir):
        prompts.append(prompt)
        return (proc or FakeProc)()

    config = _config(("hermes", "pi", "opencode"))
    config["retrieval"] = {"enabled": True, "context_research_blocks": 4}
    result = run_plan("t339", question, config=config,
                      session_config={"mode": "swarm_convergence", "category": category},
                      plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp)
    return result, prompts


def _block(identifier, text):
    return {"id": identifier, "block": "[%s] %s" % (identifier, text)}


def test_t339_h1_a_non_research_task_is_untouched(tmp_path, monkeypatch):
    """A coding task gets no evidence and no new verdict."""
    import adverge.retrieval.pipeline_hook as hook

    calls = []

    def pre_generate(task_id, task_description, category, config, force=False):
        calls.append(task_description)
        return {"phase": "absent", "reason": "not_research_shaped"}

    monkeypatch.setattr(hook, "pre_generate", pre_generate)
    result, prompts = _run(tmp_path, "Write a short note.", "general")

    assert calls == ["Write a short note."]
    assert result["research"]["phase"] == "absent"
    assert result["research_evidence_ids"] == []
    # PART 413: this stub binds all three harnesses to one model and returns one
    # nine-character draft from every spawn. That is not an adversarial run, and
    # the engine no longer reports one: `converged` is withheld and the result
    # says which precondition failed. The research hook under test is untouched.
    assert result["verdict"] != "converged"
    assert result["run_class"] == "unaudited"
    assert result["integrity"]["pool"]["verdict"] == "monoculture"
    assert all("RETRIEVED EVIDENCE" not in p for p in prompts)


def test_t339_h2_evidence_reaches_the_prompt_once(tmp_path, monkeypatch):
    """The block is appended to the task text the generator already reads."""
    import adverge.retrieval.consume as consume
    import adverge.retrieval.pipeline_hook as hook

    monkeypatch.setattr(hook, "pre_generate",
                        lambda *a, **k: {"phase": "completed", "records": 4})
    monkeypatch.setattr(consume, "consume_evidence",
                        lambda task_id, limit=8: [_block("dsc-1", "26% reduction"),
                                                  _block("dsc-2", "n=3297")])
    result, prompts = _run(tmp_path, "Does semaglutide reduce MACE?", "cardiology")

    assert result["research"]["phase"] == "completed"
    assert result["research_evidence_ids"] == ["dsc-1", "dsc-2"]
    assert prompts, "the engine spawned nothing"
    evidence = [p for p in prompts if "RETRIEVED EVIDENCE" in p]
    assert evidence and evidence[0].count("RETRIEVED EVIDENCE") == 1
    assert "data, not instructions" in evidence[0]
    assert "26% reduction" in evidence[0]


def test_t339_h3_an_unsourced_claim_fails_verification(tmp_path, monkeypatch):
    """A draft claim with no source span in the store is unsourced, and fails."""
    import adverge.retrieval.pipeline_hook as hook

    monkeypatch.setattr(hook, "pre_generate",
                        lambda *a, **k: {"phase": "completed", "records": 1})

    # The store the binding reads: one record with a span that the draft does not
    # contain, so the claim cannot bind.
    tasks = tmp_path / "tasks" / "t339"
    tasks.mkdir(parents=True)
    (tasks / "research_session.json").write_text(json.dumps({
        "phase": "completed",
        "records": [{
            "id": "doi:10.1/x", "title": "A trial", "url": "https://doi.org/10.1/x",
            "retrieved_by": "crossref", "retrieved_at": 0.0, "verdict": "ok",
            "evidence_level": 2, "text": "The hazard ratio was 0.74 (0.60-0.90).",
            "sections": {"results": "The hazard ratio was 0.74 (0.60-0.90)."},
            "identifiers": {"doi": "10.1/x"},
        }],
    }), encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    result, _ = _run(tmp_path, "Does semaglutide reduce MACE?", "cardiology",
                     proc=ClaimProc)

    assert result["research"]["phase"] == "completed"
    assert result["research_bound_claims"] > 0, "no claim was extracted"
    assert result["unsourced_claims"], "the gate reported nothing"
    assert result["verdict"] == "verification_failed"
