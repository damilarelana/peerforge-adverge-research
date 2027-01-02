"""The phased AMS layer: explore apart, prove together, judge independently."""
from __future__ import annotations

import json
from pathlib import Path

from adverge.orchestration import phases


def _runner(tmp_path, *, explorers=3, team=None, rounds=2, retries=1,
            workers=1, judge=None):
    state = {"explore": 0, "prove": 0, "synthesis": 0, "judge": 0,
             "prompts": []}

    def run_agent(role, prompt, meta, scope):
        state["prompts"].append((role, meta["phase"], prompt, meta.get("round", 0)))
        if meta["phase"] == "explore":
            state["explore"] += 1
            return {"text": "candidate %d: answer = 2n" % state["explore"]}
        if meta["phase"] == "prove":
            state["prove"] += 1
            return {"text": "member %s round %d note" % (role, meta["round"])}
        if meta["phase"] == "synthesize":
            state["synthesis"] += 1
            return {"text": "PROOF: the answer is 2n. QED."}
        if meta["phase"] == "judge":
            state["judge"] += 1
            return {"text": "VERDICT: ACCEPT\nall steps re-verified"}
        raise AssertionError("unexpected phase %r" % meta["phase"])

    runner = phases.PhaseRunner(
        task_id="t", task_dir=tmp_path, run_agent=run_agent, judge=judge,
        explorers=explorers,
        team_size=team or phases.DEFAULT_TEAM, rounds=rounds,
        max_retries=retries, workers=workers, goal="prove a claim")
    return runner, state


def test_the_three_phases_run_and_accept(tmp_path):
    runner, state = _runner(tmp_path)
    summary = runner.run("Prove that every even number is twice an integer.")
    assert summary["status"] == "completed"
    assert summary["verdict"] == phases.ACCEPT
    assert summary["structure"] == "explore-apart/prove-together/judge-independently"
    assert state["explore"] == 3
    assert state["synthesis"] == 1
    assert state["judge"] == 1
    final = Path(summary["final_output"])
    assert final.is_file() and final.name == "verified_result.md"
    assert "PROOF" in final.read_text(encoding="utf-8")
    report = json.loads((tmp_path / "phases" / "report.json").read_text())
    assert report["attempts"] == 1
    assert report["phase_calls"]["explore"]


def test_the_first_team_round_is_blind(tmp_path):
    runner, state = _runner(tmp_path)
    runner.run("task")
    round_one = [prompt for role, phase, prompt, round_index in state["prompts"]
                 if phase == "prove" and round_index == 1]
    assert round_one, "the team must run"
    for prompt in round_one:
        assert "Peer note" not in prompt, "round 1 must not carry a peer note"


def test_the_judge_sees_only_the_task_and_the_proof(tmp_path):
    captured = {}

    def judge(role, prompt, meta, scope):
        captured["prompt"] = prompt
        return {"text": "VERDICT: ACCEPT"}

    runner, _ = _runner(tmp_path, judge=judge)
    runner.run("the task text")
    prompt = captured["prompt"]
    assert "the task text" in prompt
    assert "PROOF" in prompt
    assert "candidate 1" not in prompt
    assert "member " not in prompt
    # The isolation is a property of the one builder that assembles the judge.
    built = phases.judge_prompt("the task text", "PROOF: body")
    assert "candidate" not in built.lower()
    assert "peer" not in built.lower()


def test_judge_rejects_then_retry_receives_ruled_out_directions(tmp_path):
    seen = {"judge": 0, "retry_prompt": ""}

    def run_agent(role, prompt, meta, scope):
        if meta["phase"] == "explore":
            if meta["attempt"] == 2:
                seen["retry_prompt"] = prompt
            return {"text": "candidate at attempt %d" % meta["attempt"]}
        if meta["phase"] == "prove":
            return {"text": "a proof"}
        if meta["phase"] == "synthesize":
            return {"text": "PROOF attempt %d" % meta["attempt"]}
        if meta["phase"] == "judge":
            seen["judge"] += 1
            return {"text": "VERDICT: REJECT\nthe induction step is missing"}
        raise AssertionError(meta["phase"])

    summary = phases.PhaseRunner(
        task_id="t", task_dir=tmp_path, run_agent=run_agent,
        explorers=2, team_size=2, rounds=1, max_retries=1,
        workers=1).run("task")
    assert seen["judge"] == 2
    assert summary["attempts"] == 2
    assert summary["verdict"] == phases.REJECT
    assert summary["status"] == "exhausted"
    assert "Already ruled out" in seen["retry_prompt"]
    assert "induction step is missing" in seen["retry_prompt"]
    report = json.loads((tmp_path / "phases" / "report.json").read_text())
    assert len(report["archive"]) == 2, "every attempt is archived"
    assert report["attempt_rows"][0]["sampled_attempt"] is None
    assert (tmp_path / "final" / "gap_report.md").is_file()


def test_an_ambiguous_verdict_is_a_rejection(tmp_path):
    verdict, reason = phases.parse_verdict("ACCEPT ... actually REJECT")
    assert verdict == phases.REJECT
    assert "ambiguous" in reason
    verdict, reason = phases.parse_verdict("looks good to me")
    assert verdict == phases.REJECT
    assert "no unambiguous verdict" in reason
    verdict, _ = phases.parse_verdict("VERDICT: ACCEPT\nfine")
    assert verdict == phases.ACCEPT


def test_a_failed_judge_is_not_an_acceptance(tmp_path):
    def run_agent(role, prompt, meta, scope):
        if meta["phase"] == "judge":
            raise RuntimeError("judge process died")
        if meta["phase"] == "synthesize":
            return {"text": "a proof"}
        return {"text": "candidate"}

    summary = phases.PhaseRunner(
        task_id="t", task_dir=tmp_path, run_agent=run_agent,
        explorers=1, team_size=1, rounds=1, max_retries=2,
        workers=1).run("task")
    assert summary["status"] == "failed"
    assert summary["verdict"] == phases.REJECT
    assert summary["proof"] == ""
    assert "judge process died" in summary["reason"]


def test_no_explorer_output_is_a_failure_not_a_guess(tmp_path):
    def run_agent(role, prompt, meta, scope):
        if meta["phase"] == "explore":
            raise RuntimeError("provider unavailable")
        return {"text": "unreachable"}

    summary = phases.PhaseRunner(
        task_id="t", task_dir=tmp_path, run_agent=run_agent,
        explorers=2, team_size=2, rounds=1, workers=1).run("task")
    assert summary["status"] == "failed"
    assert summary["attempts"] == 1
    assert summary["attempt_rows"][0]["phase"] == "explore"


def test_agreement_metrics_measure_literal_agreement():
    same = phases.agreement_metrics(["answer 42", "answer 42", "Answer, 42!"])
    assert same["count"] == 3 and same["distinct"] == 1
    assert same["identical_pairs"] == 3 and same["pairs"] == 3
    assert same["mean_overlap"] == 1.0
    mixed = phases.agreement_metrics(["alpha beta", "gamma delta"])
    assert mixed["distinct"] == 2 and mixed["identical_pairs"] == 0
    assert mixed["mean_overlap"] == 0.0
    single = phases.agreement_metrics(["only one"])
    assert single["mean_overlap"] is None
    blank = phases.agreement_metrics(["", "  "])
    assert blank["count"] == 0 and blank["blank"] == 2
    assert blank["mean_overlap"] is None


def test_archive_sampling_is_deterministic_and_uniform_over_states():
    archive = [{"attempt": 1}, {"attempt": 2}, {"attempt": 3}]
    first = [phases.archive_sample(archive, 2, "task-a")["attempt"] for _ in range(5)]
    assert len(set(first)) == 1, "same seed must pick the same state"
    picks = {phases.archive_sample(archive, attempt, "task-b")["attempt"]
             for attempt in range(2, 30)}
    assert picks == {1, 2, 3}, "the sample must reach every archived state"
    assert phases.archive_sample([], 2, "task") is None


def test_the_layer_declares_integral():
    assert phases.INTEGRAL is True

def test_an_explicit_verdict_line_wins_over_quoted_instruction_text():
    """The pilot regression: a judge that quotes both words is not ambiguous.

    The research judge originally ran a full research pass, and its report
    contained the instruction ("VERDICT: ACCEPT or VERDICT: REJECT") before its
    own decision. "Explicit line wins" reads the decision, not the quote.
    """
    verdict, reason = phases.parse_verdict(
        "The instruction says VERDICT: ACCEPT or VERDICT: REJECT.\n"
        "VERDICT: ACCEPT\nevery step re-derived")
    assert verdict == phases.ACCEPT
    assert "ACCEPT" in reason and "re-derived" in reason
    # Two contradictory explicit lines remain ambiguous.
    verdict, reason = phases.parse_verdict("VERDICT: ACCEPT\nVERDICT: REJECT")
    assert verdict == phases.REJECT and "ambiguous" in reason
