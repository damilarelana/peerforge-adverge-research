"""Work-kind detection and the pattern catalogue: the classifier, the shapes, the runner."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adverge.orchestration import patterns


# ── the classifier ───────────────────────────────────────────────────────

def test_each_kind_is_detected_from_its_own_work():
    cases = {
        "review": "Please review this draft: check the evidence and the argument.",
        "minutes_extraction": "Turn this meeting transcript into minutes with action items.",
        "creative_writing": "Write a short story from a premise with a consequential choice.",
        "image_generation": "Create an image: explore visual directions and write the brief.",
        "proof": "Prove that for every integer n, n+1 divides n^2+1, or give a counterexample.",
        "code_repair": "Fix the bug in this repo: the failing test has a stack trace.",
    }
    for expected, text in cases.items():
        result = patterns.classify_work(text)
        assert result["kind"] == expected, (expected, result)


def test_a_generic_question_falls_back_to_general_and_says_it_is_unsure():
    result = patterns.classify_work("What should we investigate next?")
    assert result["kind"] == "general"
    assert result["low_confidence"] is True
    assert result["pattern"] == "general"


def test_an_operator_hint_outranks_the_text():
    result = patterns.classify_work(
        "Please review this draft", hints={"work_kind": "creative_writing"})
    assert result["kind"] == "creative_writing"
    assert any("operator work_kind" in row["signal"]
               for row in result["evidence"])


def test_the_products_own_task_kind_is_mapped():
    result = patterns.classify_work("anything", hints={"task_kind": "math"})
    assert result["kind"] == "proof"
    assert result["pattern"] == "general"


def test_the_pipeline_advisory_task_kind_record_is_mapped():
    # run_pipeline stores task_kind as {"task_kind": {"kind": ...}, ...};
    # stringifying that dict lost the kind and left phased auto on general.
    nested = {"task_kind": {"kind": "proof", "confidence": "high"},
              "task_route": {"product": "research"}}
    result = patterns.classify_work("anything", hints={"task_kind": nested})
    assert result["kind"] == "proof"


def test_a_child_unit_inherits_the_parents_kind_when_its_text_is_silent():
    parent = patterns.classify_work("review this draft carefully")
    child = patterns.child_work_unit(parent, "looks plausible")
    assert child["kind"] == parent["kind"]
    assert any("inherited" in row["signal"] for row in child["evidence"])


def test_a_child_with_a_strong_signal_of_its_own_reclassifies():
    parent = {"kind": "review"}
    child = patterns.child_work_unit(
        parent, "Write a short story with a premise and a title.")
    assert child["kind"] == "creative_writing"


def test_the_seven_kinds_are_the_taxonomy():
    assert patterns.WORK_KINDS == (
        "general", "review", "proof", "creative_writing",
        "minutes_extraction", "image_generation", "code_repair")


# ── the catalogue ────────────────────────────────────────────────────────

STEP_KINDS = {"work_apart", "work_together", "combine", "choose",
              "outside_check", "work_alone", "final"}


def test_every_pattern_is_well_formed():
    for pattern_id, pattern in patterns.PATTERNS.items():
        assert pattern.id == pattern_id
        assert pattern.steps, pattern_id
        ids = [step.id for step in pattern.steps]
        assert len(ids) == len(set(ids)), pattern_id
        assert pattern.output_step in ids, pattern_id
        for step in pattern.steps:
            assert step.kind in STEP_KINDS, (pattern_id, step.id, step.kind)
            if step.kind == "work_apart":
                assert step.members >= 1
                assert len(step.lenses) in (0, step.members), (pattern_id, step.id)
            if step.kind == "outside_check":
                assert step.criterion, (pattern_id, step.id)
                if step.retry_target:
                    assert step.retry_target in ids
                    assert ids.index(step.retry_target) < ids.index(step.id)
                    assert step.max_retries >= 1


def test_the_task_specific_shapes_match_their_builder_sources():
    review = patterns.PATTERNS["review_a_draft"]
    assert [step.id for step in review.steps] == ["critics", "synthesize", "verify"]
    assert review.steps[0].members == 3 and len(review.steps[0].lenses) == 3
    assert review.steps[2].retry_target == "synthesize"

    minutes = patterns.PATTERNS["prepare_meeting_minutes"]
    assert [step.id for step in minutes.steps] == ["extract", "draft", "verify"]
    assert minutes.steps[2].retry_target == "draft"

    image = patterns.PATTERNS["create_an_image"]
    assert [step.kind for step in image.steps] == [
        "work_apart", "choose", "outside_check", "work_alone"]
    assert image.steps[2].retry_target == "brief"

    story = patterns.PATTERNS["write_a_story"]
    assert [step.id for step in story.steps] == [
        "premises", "select", "write", "edit"]
    assert not any(step.kind == "outside_check" for step in story.steps)


def test_the_general_pattern_and_the_prover_alias_are_one_structure():
    general = patterns.PATTERNS["general"]
    assert [step.id for step in general.steps] == ["explore", "prove", "judge"]
    assert general.steps[1].kind == "work_together"
    assert general.steps[1].rounds == 2
    assert patterns.pattern("prover").id == "general"
    assert patterns.pattern("nonsense").id == "general"


def test_the_catalogue_carries_its_source_and_never_copies_unlicensed_wording():
    for pattern in patterns.PATTERNS.values():
        if pattern.id == "general":
            continue
        assert "ASRI builder system" in pattern.source
        assert "structure only" in pattern.source


def test_the_catalogue_is_serialisable_for_the_api():
    payload = patterns.patterns_payload()
    assert {row["id"] for row in payload} == set(patterns.PATTERNS)
    json.dumps(payload)  # no unserialisable field


# ── the runner ───────────────────────────────────────────────────────────

class FakeAgent:
    """A deterministic agent: answers by the prompt's own markers."""

    def __init__(self, verdict="ACCEPT", reject_once=False):
        self.calls = []
        self.verdict = verdict
        self.reject_once = reject_once
        self.checks = 0

    def run(self, role, prompt, meta, scope):
        self.calls.append((role, prompt, meta["step"], meta["kind"]))
        if meta["kind"] == "outside_check":
            return {"text": "VERDICT: %s\nreason-%d" % (self.verdict,
                                                        len(self.calls))}
        if "Your lens:" in prompt:
            lens = prompt.split("Your lens:", 1)[1].strip().splitlines()[0]
            return {"text": "angle:%s" % lens[:40]}
        if "Merge the angle critiques" in prompt:
            return {"text": "SYNTHESIZED-REVIEW"}
        if "distinct visual composition" in prompt:
            return {"text": "PITCH"}
        if "Select the strongest visual direction" in prompt:
            return {"text": "BRIEF"}
        if "Generate the final image" in prompt:
            return {"text": "RENDERED-IMAGE"}
        return {"text": "OUTPUT-%s" % meta["step"]}

    def check(self, role, prompt, meta, scope):
        self.checks += 1
        self.calls.append((role, prompt, meta["step"], meta["kind"]))
        if self.reject_once and self.checks == 1:
            return {"text": "VERDICT: REJECT\nmissing evidence"}
        return {"text": "VERDICT: %s\nchecked" % self.verdict}


def _runner(tmp_path, pattern_id, inputs, agent):
    return patterns.PatternRunner(
        task_id="t", task_dir=tmp_path, run_agent=agent.run,
        check=agent.check, pattern_id=pattern_id, inputs=inputs,
        workers=1, work_kind="review")


def test_the_review_pattern_runs_apart_then_combines_then_checks(tmp_path):
    agent = FakeAgent()
    summary = _runner(tmp_path, "review_a_draft",
                      {"draft": "DRAFT-TEXT"}, agent).run()
    assert summary["status"] == "completed"
    assert summary["pattern"] == "review_a_draft"
    assert summary["work_kind"] == "review"
    # three critics, one synthesis, one check
    steps = [call["step"] for call in summary["calls"]]
    assert steps.count("critics") == 3
    assert steps.count("synthesize") == 1
    assert steps.count("verify") == 1
    assert summary["calls"][0]["step"] == "critics"
    # the synthesis saw the critics' outputs; the check saw the synthesis
    synth = [call for call in summary["calls"] if call["step"] == "synthesize"][0]
    assert "angle:" in synth["prompt"], "the synthesis sees the critics' outputs"
    check = [call for call in summary["calls"] if call["step"] == "verify"][0]
    assert "SYNTHESIZED-REVIEW" in check["prompt"], "the check sees the review"
    final = Path(summary["final_output"]).read_text(encoding="utf-8")
    assert final == "SYNTHESIZED-REVIEW"
    assert (tmp_path / "pattern" / "review_a_draft" / "report.json").is_file()


def test_a_rejected_check_retries_the_named_step_then_completes(tmp_path):
    agent = FakeAgent(reject_once=True)
    summary = _runner(tmp_path, "review_a_draft",
                      {"draft": "DRAFT"}, agent).run()
    assert summary["status"] == "completed"
    assert summary["retries"] == 1
    assert [row["verdict"] for row in summary["attempts"]] == ["REJECT", "ACCEPT"]
    steps = [call["step"] for call in summary["calls"]]
    assert steps.count("synthesize") == 2, "the retry target ran again"
    synth_prompts = [call["prompt"] for call in summary["calls"]
                     if call["step"] == "synthesize"]
    assert "missing evidence" in synth_prompts[-1]


def test_an_exhausted_check_names_the_objections(tmp_path):
    agent = FakeAgent(verdict="REJECT")
    summary = _runner(tmp_path, "prepare_meeting_minutes",
                      {"transcript": "TRANSCRIPT"}, agent).run()
    assert summary["status"] == "exhausted"
    assert summary["unresolved"]
    gap = Path(summary["final_output"]).read_text(encoding="utf-8")
    assert "Gap report" in gap


def test_the_image_pattern_chooses_checks_and_renders(tmp_path):
    agent = FakeAgent()
    summary = _runner(tmp_path, "create_an_image",
                      {"concept": "a lighthouse"}, agent).run()
    assert summary["status"] == "completed"
    steps = [call["step"] for call in summary["calls"]]
    assert steps == ["directions"] * 3 + ["brief", "brief_check", "render"]
    assert Path(summary["final_output"]).read_text() == "RENDERED-IMAGE"


def test_the_story_pattern_has_no_outside_check(tmp_path):
    agent = FakeAgent()
    summary = _runner(tmp_path, "write_a_story", {"topic": "a lighthouse"},
                      agent).run()
    assert summary["status"] == "completed"
    steps = [call["step"] for call in summary["calls"]]
    assert steps == ["premises", "select", "write", "edit"]
    assert agent.checks == 0
    assert summary["calls"][-1]["text"] == "OUTPUT-edit"


def test_a_missing_pattern_input_is_refused(tmp_path):
    agent = FakeAgent()
    with pytest.raises(ValueError) as exc:
        _runner(tmp_path, "review_a_draft", {}, agent)
    assert "draft" in str(exc.value)


def test_the_general_pattern_keeps_a_blind_first_team_round(tmp_path):
    agent = FakeAgent()
    summary = patterns.PatternRunner(
        task_id="g", task_dir=tmp_path, run_agent=agent.run,
        check=agent.check, pattern_id="general",
        inputs={"problem": "PROBLEM"}, workers=1).run()
    assert summary["status"] == "completed"
    prove = [call for call in summary["calls"] if call["step"] == "prove"]
    assert prove, "the team must run"
    # Round 1 is a blind round: no peer note in any round-1 prompt.
    first_round = [call for call in prove if "Peer note" not in call["prompt"]]
    assert first_round


def test_the_review_check_can_see_every_critique_so_dropped_issues_fail():
    """The synthesis is lossy unless the outside check holds it to the critics.

    The §52 measurement found the review pattern dropping a planted flaw on one
    repetition. The verify step now receives the critiques themselves and its
    criterion names the coverage requirement, so a dropped issue is a rejection
    and the synthesis is retried.
    """
    review = patterns.PATTERNS["review_a_draft"]
    verify = [step for step in review.steps if step.id == "verify"][0]
    assert "critics" in verify.inputs
    assert "every blocking issue" in verify.criterion
    assert verify.retry_target == "synthesize"


# ── the deterministic coverage gate ─────────────────────────────────────

class GatedReview:
    """Critics declare ITEM lines; the synthesis can omit one until retried."""

    ITEMS = {
        "01": "missing control group",
        "02": "sample too small",
        "03": "cherry picked runs",
    }

    def __init__(self, cover_after_retry=True):
        self.calls = []
        self.cover_after_retry = cover_after_retry
        self.syntheses = 0

    def run(self, role, prompt, meta, scope):
        self.calls.append((role, prompt, meta["step"], meta["kind"]))
        if meta["step"] == "critics":
            index = role.rsplit("-", 1)[-1]
            return {"text": "critique\nITEM: %s" % self.ITEMS[index]}
        if meta["step"] == "synthesize":
            self.syntheses += 1
            if self.syntheses == 1:
                return {"text": "BLOCKING: sample too small; cherry picked runs"}
            if self.cover_after_retry:
                return {"text": "BLOCKING: missing control group; sample too "
                                "small; cherry picked runs"}
            return {"text": "BLOCKING: sample too small; cherry picked runs"}
        return {"text": "VERDICT: ACCEPT\nfine"}

    def check(self, role, prompt, meta, scope):
        self.calls.append((role, prompt, meta["step"], meta["kind"]))
        return {"text": "VERDICT: ACCEPT\nfine"}


def _gated_runner(tmp_path, agent, retries=1):
    return patterns.PatternRunner(
        task_id="gated", task_dir=tmp_path, run_agent=agent.run,
        check=agent.check, pattern_id="review_a_draft",
        inputs={"draft": "DRAFT"}, work_kind="review", workers=1)


def test_an_omitted_critique_item_is_rejected_deterministically_and_retried(tmp_path):
    agent = GatedReview()
    summary = _gated_runner(tmp_path, agent).run()
    assert summary["status"] == "completed"
    assert agent.syntheses == 2, "the coverage gate forced a second synthesis"
    verdicts = [row["verdict"] for row in summary["attempts"]]
    assert verdicts == ["REJECT_COVERAGE", "ACCEPT"]
    first = summary["attempts"][0]
    assert first["coverage_missing"] == ["missing control group"]
    assert first["coverage_checked"] == 3
    assert "missing control group" in summary["calls"][-1]["prompt"]


def test_a_review_that_never_covers_an_item_is_exhausted_not_published(tmp_path):
    agent = GatedReview(cover_after_retry=False)
    summary = _gated_runner(tmp_path, agent).run()
    assert summary["status"] == "exhausted"
    assert any("missing control group" in item
               for item in summary["unresolved"])
    gap = Path(summary["final_output"]).read_text(encoding="utf-8")
    assert "Gap report" in gap
    # The produced review is published alongside the unresolved items, not
    # replaced by the gap report.
    assert "BLOCKING: sample too small" in gap


def test_no_declared_items_means_the_gate_is_inert(tmp_path):
    class Plain(FakeAgent):
        pass

    summary = _runner(tmp_path, "review_a_draft",
                      {"draft": "DRAFT"}, Plain()).run()
    assert summary["status"] == "completed"
    assert all(row["verdict"] == "ACCEPT" for row in summary["attempts"])
    assert summary["attempts"][-1]["coverage_checked"] == 0


def test_an_outside_check_prompt_is_bounded_while_other_steps_are_not(tmp_path):
    """A check judges evidence; it must not carry a minute-long transcript."""
    seen = {}

    def run_agent(role, prompt, meta, scope):
        seen.setdefault(meta["step"], []).append(len(prompt))
        return {"text": "ITEM: a blocking issue\noutput"}

    class Long:
        def run(self, role, prompt, meta, scope):
            return run_agent(role, prompt, meta, scope)

        def check(self, role, prompt, meta, scope):
            seen.setdefault("check", []).append(len(prompt))
            return {"text": "VERDICT: ACCEPT\nfine"}

    huge = "word " * 60000
    patterns.PatternRunner(
        task_id="bound", task_dir=tmp_path, run_agent=Long().run,
        check=Long().check, pattern_id="review_a_draft",
        inputs={"draft": huge}, work_kind="review", workers=1).run()
    assert seen["check"], "the check ran"
    assert seen["check"][0] <= patterns.CHECK_PROMPT_CAP + 100
    # A non-check step may carry more of the evidence than the check does.
    assert seen["synthesize"][0] > seen["check"][0]


def test_near_duplicate_critique_items_are_counted_once():
    """Two critics raising the same issue must not double the gate's demand."""
    items = patterns._item_lines([
        "angle one\nITEM: missing control group for the latency claim",
        "angle two\nITEM: missing a control group in the latency claim",
        "angle three\nITEM: cherry-picked runs",
    ])
    assert len(items) == 2, items
    assert "cherry-picked" in items[1]


def test_the_synthesis_step_carries_a_capped_view_of_each_member(tmp_path):
    asked = []

    def run_agent(role, prompt, meta, scope):
        if meta["step"] == "critics":
            return {"text": "ITEM: one issue " + "x" * 9000}
        asked.append(len(prompt))
        return {"text": "review covering one issue"}

    class Fake:
        def run(self, role, prompt, meta, scope):
            return run_agent(role, prompt, meta, scope)

        def check(self, role, prompt, meta, scope):
            asked.append(len(prompt))
            return {"text": "VERDICT: ACCEPT\nfine"}

    summary = patterns.PatternRunner(
        task_id="cap", task_dir=tmp_path, run_agent=Fake().run,
        check=Fake().check, pattern_id="review_a_draft",
        inputs={"draft": "DRAFT"}, work_kind="review", workers=1).run()
    assert summary["status"] == "completed"
    # The synthesis prompt is much smaller than the raw critic output.
    assert max(asked) < 20000


def test_the_split_review_pattern_is_two_short_syntheses_then_the_check():
    split = patterns.PATTERNS["review_a_draft_split"]
    assert [step.id for step in split.steps] == ["critics", "blocking", "rest",
                                                 "verify"]
    assert split.steps[1].kind == "combine" and split.steps[2].kind == "combine"
    assert split.steps[1].evidence_chars == 2500
    verify = split.steps[3]
    # The check publishes both halves and still sees the critics for coverage.
    assert verify.artifact_inputs == ("blocking", "rest")
    assert verify.coverage_items == "critics"
    assert verify.retry_target == "blocking"


class SplitFake:
    """Two synthesis calls; the second one sees the first."""

    def __init__(self):
        self.syntheses = []

    def run(self, role, prompt, meta, scope):
        if meta["step"] == "critics":
            return {"text": "critique\nITEM: missing control group"}
        if meta["step"] == "blocking":
            return {"text": "BLOCKING: missing control group"}
        if meta["step"] == "rest":
            self.syntheses.append(prompt)
            return {"text": "RECOMMENDATIONS: add a control group"}
        return {"text": "VERDICT: ACCEPT\nfine"}

    def check(self, role, prompt, meta, scope):
        return {"text": "VERDICT: ACCEPT\nfine"}


def test_split_synthesis_publishes_both_halves(tmp_path):
    agent = SplitFake()
    summary = patterns.PatternRunner(
        task_id="split", task_dir=tmp_path, run_agent=agent.run,
        check=agent.check, pattern_id="review_a_draft",
        inputs={"draft": "DRAFT"}, work_kind="review", workers=1,
        split_synthesis=True).run()
    assert summary["pattern"] == "review_a_draft_split"
    assert summary["status"] == "completed"
    final = Path(summary["final_output"]).read_text(encoding="utf-8")
    assert "BLOCKING: missing control group" in final
    assert "RECOMMENDATIONS: add a control group" in final
    assert agent.syntheses and "BLOCKING" in agent.syntheses[0]
