"""RES-10: which findings are load-bearing? Reported, never acted on.

A report is capped at ten findings, and a cap is not a measure. A ten-claim report
can carry three claims nothing cites and no declared sub-question needs, and the
artifact said nothing about it.

Two refusals shape the module, and both are the family's rule in a new place:

* no accepted synthesis means no citation graph, so `cited` and `orphan` are `null`
  with `reason: no_synthesis` — never `0`, which would claim every finding is an
  orphan;
* a paragraph the entailment gate rejected is not in `synthesis`, so its citations
  were never counted. Reading the *accepted* synthesis rather than the raw sections
  is what keeps that true.

Nothing here removes a finding (INV-RES-22), and an orphan is a finding nothing
cites, not a finding that is wrong (INV-RES-23).
"""
from __future__ import annotations

import json

from adverge.retrieval import report_necessity as N


def _report(**over):
    report = {
        "claim_source_map": [
            {"claim_id": "c0001", "text": "semaglutide reduced hba1c in adults "
                                          "with type 2 diabetes"},
            {"claim_id": "c0002", "text": "gastrointestinal adverse events were common"},
            {"claim_id": "c0003", "text": "trial duration was twelve weeks"}],
        "synthesis": {"status": "ok", "sections": [{"paragraphs": [
            {"citations": ["c0001"], "text": "x"},
            {"citations": ["c0002"], "text": "y"}]}]},
        "sub_questions": [
            {"id": "q1", "question": "Does semaglutide reduce hba1c?"},
            {"id": "q2", "question": "What is the effect on cardiovascular mortality?"}],
    }
    report.update(over)
    return report


def test_cited_and_orphan_are_counted_from_the_accepted_synthesis():
    block = N.measure(_report())
    assert block["findings"] == 3
    assert block["cited"] == 2
    assert block["orphan"] == 1
    assert block["orphan_claims"] == ["c0003"]
    assert block["reason"] == ""


def test_no_accepted_synthesis_is_null_not_zero():
    for status in ("fallback", "disabled", "refused", ""):
        block = N.measure(_report(synthesis={"status": status}))
        assert block["cited"] is None, status
        assert block["orphan"] is None, status
        assert block["reason"] == "no_synthesis", status
        assert "not measured" in N.summary_line(block)


def test_a_rejected_paragraph_does_not_cite():
    """E3: only the paragraphs that survived the gate are in `synthesis`."""
    report = _report(synthesis={"status": "ok", "sections": [
        {"paragraphs": [{"citations": ["c0001", "c0003"], "text": "kept"}]}]})
    # a paragraph citing c0002 was dropped by the gate, so c0002 is an orphan
    block = N.measure(report)
    assert block["cited"] == 2
    assert block["orphan"] == 1
    assert block["orphan_claims"] == ["c0002"]


def test_one_finding_cited_once_is_not_an_orphan():
    """E1, stated honestly: with one finding the count depends on the answer."""
    report = _report(
        claim_source_map=[{"claim_id": "c0001", "text": "a single finding"}],
        synthesis={"status": "ok", "sections": [
            {"paragraphs": [{"citations": ["c0001"], "text": "x"}]}]})
    block = N.measure(report)
    assert (block["cited"], block["orphan"]) == (1, 0)


def test_one_finding_and_no_synthesis_has_no_orphan_count():
    """The plan's E1 assumed a synthesis; without one the count is unknown."""
    report = _report(claim_source_map=[{"claim_id": "c0001", "text": "a finding"}],
                     synthesis={"status": "fallback"})
    block = N.measure(report)
    assert block["orphan"] is None
    assert block["reason"] == "no_synthesis"


def test_sub_question_coverage_names_what_nothing_answers():
    coverage = N.measure(_report())["coverage"]
    assert coverage["questions"] == 2
    assert coverage["answered"] == 1
    assert [row["id"] for row in coverage["unaddressed"]] == ["q2"]


def test_no_sub_questions_means_no_coverage_claim():
    assert N.measure(_report(sub_questions=[]))["coverage"] is None
    assert N.measure(_report(sub_questions=None))["coverage"] is None


def test_the_coverage_threshold_is_declared_not_magic():
    assert N.SUB_QUESTION_OVERLAP == 0.5
    assert N.measure(_report())["coverage"]["threshold"] == N.SUB_QUESTION_OVERLAP


def test_the_summary_line_is_one_sentence_with_the_numbers():
    line = N.summary_line(N.measure(_report()))
    assert line.startswith("Necessity: 3 finding(s), 2 cited by the answer, 1 not cited")
    assert "1 of 2 declared sub-question(s) answered" in line


def test_nothing_is_removed_from_the_report():
    report = _report()
    before = len(report["claim_source_map"])
    N.measure(report)
    assert len(report["claim_source_map"]) == before


def test_the_real_builder_carries_the_block_and_the_line():
    """The wiring is tested where it lives: a real `build_report` call."""
    from adverge.retrieval.report import build_report

    state = {"task_id": "t", "question": "Does semaglutide reduce hba1c?",
             "category": "medical", "phase": "completed",
             "sub_questions": [{"id": "q1",
                                "question": "Does semaglutide reduce hba1c?"}],
             "sections": [{"heading": "Answer",
                           "paragraphs": [{"text": "It does.",
                                           "citations": ["c0001"]}]}],
             "synthesis": {"status": "ok", "provider_id": "p", "model": "m"},
             "records": [], "sources": [], "claims": []}
    out = build_report(state, "prose", None)
    assert out["sub_questions"] == [{"id": "q1",
                                     "question": "Does semaglutide reduce hba1c?"}]
    assert "necessity" in out and "necessity_line" in out
    assert out["necessity"]["coverage"]["questions"] == 1
    assert "Necessity:" in out["markdown"]
