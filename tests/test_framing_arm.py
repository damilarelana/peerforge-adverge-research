"""RES-07: the opposing-hypothesis arm.

The study this comes from asked a retrieval system to argue against the answer it
had produced, to find out whether the answer survives being attacked. That needs a
framing axis and a record of what each arm produced.

Two invariants do the work:

* INV-RES-18 — framing moves the **prompt**, never the query. If the opposing arm
  searched for different things, the delta would measure the query change and be
  reported as a framing effect. A comparison between arms with different query
  hashes is **refused**, not reported.
* INV-RES-19 — the opposing arm never changes the neutral arm's verdicts. Each arm
  writes into its own task directory and nothing here writes into another's file.

An arm that produces fewer claims is a result (E1), a single arm is
`insufficient_evidence` (E3), and a question that already asserts its hypothesis is
refused `already_opposing` (E2) rather than run against a conclusion it declares.
"""
from __future__ import annotations

import json

import pytest

from adverge.retrieval import framing as F


# --- the axis ---------------------------------------------------------------

def test_the_two_framings_and_a_safe_default():
    assert F.FRAMINGS == ("neutral", "opposing")
    assert [F.normalise(value) for value in
            ("neutral", "opposing", "OPPOSING", "bogus", None, "")] == \
        ["neutral", "opposing", "opposing", "neutral", "neutral", "neutral"]


def test_the_preamble_is_one_declared_sentence():
    assert F.OPPOSING_PREAMBLE.count(".") == 1
    assert F.OPPOSING_PREAMBLE.endswith("assumption.")


def test_the_framing_reaches_the_prompt_and_nothing_else():
    """INV-RES-18, the part a unit test can hold."""
    prompt = "Check every paragraph."
    assert F.prompt_for("neutral", prompt) == prompt
    opposing = F.prompt_for("opposing", prompt)
    assert opposing.startswith(F.OPPOSING_PREAMBLE)
    assert opposing.endswith(prompt)


def test_an_empty_prompt_is_not_decorated():
    assert F.prompt_for("opposing", "") == ""


def test_the_prompt_for_the_opposing_arm_is_a_different_prompt():
    assert F.prompt_sha(F.prompt_for("opposing", "x")) != \
        F.prompt_sha(F.prompt_for("neutral", "x"))


# --- E2: a question that already asserts its answer -------------------------

def test_a_declared_hypothesis_is_refused():
    for question in ("We expect that semaglutide reduces mortality.",
                     "Our hypothesis is that X holds.",
                     "This study shows that X causes Y.",
                     "It is clear that the drug works."):
        refusal = F.refusal(question, "opposing")
        assert refusal and refusal["code"] == "already_opposing", question
        assert refusal["marker"], question
        assert "neutral arm would not be neutral" in refusal["reason"]


def test_a_plain_question_is_not_refused():
    for question in ("Does semaglutide reduce HbA1c?",
                     "What is the effect on cardiovascular mortality?",
                     "Which patients benefit most?"):
        assert F.refusal(question, "opposing") is None, question


def test_a_declared_hypothesis_does_not_block_the_neutral_arm():
    assert F.refusal("We expect that X holds.", "neutral") is None


# --- the record -------------------------------------------------------------

def test_the_arm_records_its_queries_and_their_hash(tmp_path):
    block = F.record_arm(tmp_path, "opposing", "Does X hold?",
                         ["a b", "c d"], 7)
    assert block["query_sha"] == F.query_sha(["a b", "c d"])
    assert block["grounded"] == 7
    assert F.read_arm(tmp_path)["framing"] == "opposing"


def test_the_arm_hash_ignores_nothing_that_matters():
    assert F.query_sha(["a b"]) == F.query_sha(["a b"])
    assert F.query_sha(["a b"]) != F.query_sha(["a b", "c"])
    assert F.query_sha(["a b"]) != F.query_sha(["a c"])


def test_a_recorded_refusal_is_kept(tmp_path):
    refusal = {"code": "already_opposing", "marker": "We expect", "reason": "r"}
    block = F.record_arm(tmp_path, "neutral", "We expect X.", ["q"], 3,
                         refused=refusal)
    assert block["refused"]["code"] == "already_opposing"
    assert F.read_arm(tmp_path)["refused"]["marker"] == "We expect"


def test_reading_a_missing_or_broken_arm_is_none(tmp_path):
    assert F.read_arm(tmp_path) is None
    (tmp_path / F.ARM_NAME).write_text("{not json")
    assert F.read_arm(tmp_path) is None
    (tmp_path / F.ARM_NAME).write_text(json.dumps({"framing": "sideways"}))
    assert F.read_arm(tmp_path) is None


def test_the_arm_artifact_names_its_own_directory_only(tmp_path):
    """INV-RES-19: an arm writes into its task dir, so it cannot move a verdict."""
    a, b = tmp_path / "neutral", tmp_path / "opposing"
    a.mkdir(); b.mkdir()
    F.record_arm(a, "neutral", "Q", ["q"], 10)
    F.record_arm(b, "opposing", "Q", ["q"], 6)
    assert json.loads((a / F.ARM_NAME).read_text())["grounded"] == 10
    assert json.loads((b / F.ARM_NAME).read_text())["grounded"] == 6


# --- the delta --------------------------------------------------------------

def test_a_delta_needs_both_arms():
    """E3."""
    block = F.compare({"query_sha": "x", "queries": ["q"], "grounded": 3}, {})
    assert block["framing_delta"] is None
    assert block["reason"] == "insufficient_evidence"


def test_the_delta_is_a_difference_of_counts():
    same = F.query_sha(["q"])
    block = F.compare({"query_sha": same, "queries": ["q"], "grounded": 14},
                      {"query_sha": same, "queries": ["q"], "grounded": 9})
    assert block == {"framing_delta": -5, "neutral": 14, "opposing": 9,
                     "reason": "", "detail": ""}


def test_fewer_claims_is_a_result_not_a_failure():
    """E1."""
    same = F.query_sha(["q"])
    block = F.compare({"query_sha": same, "queries": ["q"], "grounded": 2},
                      {"query_sha": same, "queries": ["q"], "grounded": 0})
    assert block["framing_delta"] == -2
    assert block["reason"] == ""


def test_different_queries_refuse_the_delta():
    """INV-RES-18: a moved query is the whole explanation, so there is no delta."""
    block = F.compare({"query_sha": F.query_sha(["a"]), "queries": ["a"],
                       "grounded": 14},
                      {"query_sha": F.query_sha(["b"]), "queries": ["b"],
                       "grounded": 9})
    assert block["framing_delta"] is None
    assert block["reason"] == "query_mismatch"
    assert "not a framing effect" in block["detail"]


def test_an_arm_with_no_count_is_not_zero():
    same = F.query_sha(["q"])
    block = F.compare({"query_sha": same, "queries": ["q"], "grounded": 14},
                      {"query_sha": same, "queries": ["q"], "grounded": None})
    assert block["framing_delta"] is None
    assert block["reason"] == "insufficient_evidence"


# --- rendering --------------------------------------------------------------

def test_the_line_states_both_counts_and_the_direction():
    same = F.query_sha(["q"])
    line = F.render(F.compare({"query_sha": same, "queries": ["q"], "grounded": 14},
                              {"query_sha": same, "queries": ["q"], "grounded": 9}))
    assert "14 grounded claim(s) neutral vs 9 opposing" in line
    assert "5 fewer claims" in line
    assert "identical in both arms" in line


def test_a_zero_delta_reads_as_no_change():
    same = F.query_sha(["q"])
    line = F.render(F.compare({"query_sha": same, "queries": ["q"], "grounded": 4},
                              {"query_sha": same, "queries": ["q"], "grounded": 4}))
    assert "the same number of claims" in line


def test_a_refused_comparison_renders_its_reason_not_a_number():
    line = F.render(F.compare({"query_sha": "x", "queries": ["q"], "grounded": 1}, {}))
    assert "no delta" in line and "one arm only" in line


# --- the wiring -------------------------------------------------------------

def test_the_judge_carries_the_framing_into_the_prompt():
    import inspect
    from adverge.retrieval import entailment
    assert "prompt_for" in inspect.getsource(entailment.build_prompt)
    assert "framing" in inspect.signature(entailment.build_prompt).parameters
    assert "framing" in inspect.signature(entailment._check_once).parameters
    assert "framing" in inspect.signature(entailment._check_panel).parameters
    source = inspect.getsource(entailment.check)
    assert 'get("framing")' in source
    assert '"framing_status"' in source


def test_an_unknown_framing_is_neutral_and_says_so():
    """A bad value must not become `opposing` by accident."""
    from adverge.retrieval import entailment

    seen = {}

    def fake_client(record, prompt, **kwargs):
        seen["prompt"] = prompt
        return {"text": '{"verdicts": []}'}

    payload = {"sections": [{"paragraphs": [
        {"text": "It fell.", "citations": ["c1"]}]}]}
    claims = [{"id": "c1", "text": "It fell by 1.5 points."}]
    # A route is supplied so the judge is reachable: a caller that injects a client
    # still needs a record, and no suite may borrow the operator's store — PART 481
    # moved it outside every checkout.
    result = entailment.check(payload, claims,
                              {"retrieval": {"framing": "sideways"}},
                              routes=[{"record": {"id": "test", "key_required": False},
                                       "provider_id": "test", "model": "test-model"}],
                              client=fake_client)
    assert result["framing"] == "neutral"
    assert result["framing_status"] == "invalid:sideways"
    # and the judge was actually sent the neutral prompt, not a decorated one
    assert not seen["prompt"].startswith(F.OPPOSING_PREAMBLE)


def test_the_run_records_the_arm_and_the_report_renders_a_pair():
    import inspect
    from adverge.retrieval import loop, report
    loop_src = inspect.getsource(loop.run)
    assert "query_sha" in loop_src and "framing_refused" in loop_src
    report_src = inspect.getsource(report.write_report)
    assert "record_arm" in report_src
    assert "attribution_for" in report_src
    assert "framing_delta" in report_src

def test_two_arms_with_no_queries_have_no_delta():
    """HOLE, closed: an empty query list on both sides is agreement about nothing.

    Two runs that both recorded no queries produce the same hash, so a hash-equality
    check alone would call them comparable and report a delta computed from an
    absence. Agreement needs something to agree about.
    """
    empty = F.query_sha([])
    block = F.compare({"query_sha": empty, "queries": [], "grounded": 14},
                      {"query_sha": empty, "queries": [], "grounded": 9})
    assert block["framing_delta"] is None
    assert block["reason"] == "insufficient_evidence"
    assert "nothing to hold equal" in block["detail"]


def test_the_count_field_is_named_for_what_it_measures(tmp_path):
    """`on_topic` would have been the grounded count wearing a better word."""
    block = F.record_arm(tmp_path, "neutral", "Q", ["q"], 12)
    assert "grounded" in block
    assert "on_topic" not in block, "no on-topic classifier exists to justify the name"
