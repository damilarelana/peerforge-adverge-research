"""RES-04: a verification verdict is a claim, and a claim can be revised.

TheoPhysEval's account: the experts' own solutions were subtly wrong, and after
they corrected them the agent's answers were right. A verdict that cannot be
revised therefore records the reviewer's error as the model's.

Four rules make a reversal trustworthy, and the tests are organised around them:
the basis is a closed set, two distinct checkers are required, the cited evidence
must be held by the task, and the original verdict is never overwritten.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adverge.retrieval import adjudication as A
from adverge.retrieval.report import write_report


def _task(tmp_path, claims=None):
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "report.json").write_text(json.dumps({
        "claim_source_map": claims if claims is not None else [
            {"claim_id": "c0001", "verification_status": "contradicted",
             "source_text_sha256": "sha-a", "span_basis": "source_text",
             "text": "a finding"},
            {"claim_id": "c0002", "verification_status": "grounded",
             "source_text_sha256": "sha-b", "span_basis": "sanitized_html",
             "text": "another finding"}],
        "sources": [{"source_id": "pubmed:1"}]}), encoding="utf-8")
    return task


def test_a_contradicted_verdict_can_be_overturned(tmp_path):
    task = _task(tmp_path)
    row = A.adjudicate(task, "c0001", "grounded", "source_corrected",
                       "expert-a", "expert-b", "sha-a")
    assert (row["from"], row["verdict"]) == ("contradicted", "grounded")
    assert A.summary(task)["reversed"] == 1


def test_the_basis_is_a_closed_set(tmp_path):
    task = _task(tmp_path)
    with pytest.raises(A.AdjudicationError) as exc:
        A.adjudicate(task, "c0001", "grounded", "i_disagree", "a", "b", "sha-a")
    assert exc.value.code == "unknown_basis"
    assert set(A.BASES) == {"source_retracted", "source_corrected",
                            "extraction_error", "entailment_error"}


def test_one_checker_reviewing_itself_is_refused(tmp_path):
    task = _task(tmp_path)
    with pytest.raises(A.AdjudicationError) as exc:
        A.adjudicate(task, "c0001", "grounded", "source_retracted",
                     "same", "same", "sha-a")
    assert exc.value.code == "self_adjudication"


def test_evidence_the_task_does_not_hold_is_refused(tmp_path):
    task = _task(tmp_path)
    with pytest.raises(A.AdjudicationError) as exc:
        A.adjudicate(task, "c0001", "grounded", "source_retracted", "a", "b",
                     "sha-not-in-task")
    assert exc.value.code == "evidence_absent"


def test_a_reported_source_id_is_accepted_as_evidence(tmp_path):
    """The source's own hash is evidence even when no claim carries a text SHA."""
    task = _task(tmp_path)
    import hashlib
    digest = hashlib.sha256(b"pubmed:1").hexdigest()
    row = A.adjudicate(task, "c0002", "unverified", "extraction_error", "a", "b",
                       digest)
    assert row["verdict"] == "unverified"


def test_an_unknown_claim_is_refused(tmp_path):
    task = _task(tmp_path)
    with pytest.raises(A.AdjudicationError) as exc:
        A.adjudicate(task, "c9999", "grounded", "source_retracted", "a", "b",
                     "sha-a")
    assert exc.value.code == "unknown_claim"


def test_no_report_is_refused_rather_than_creating_one(tmp_path):
    task = tmp_path / "empty"
    task.mkdir()
    with pytest.raises(A.AdjudicationError) as exc:
        A.adjudicate(task, "c0001", "grounded", "source_retracted", "a", "b", "x")
    assert exc.value.code == "no_report"
    assert not (task / A.FILE).exists()


def test_two_reversals_both_persist_and_the_last_governs(tmp_path):
    task = _task(tmp_path)
    A.adjudicate(task, "c0001", "grounded", "source_corrected", "a", "b", "sha-a")
    A.adjudicate(task, "c0001", "unverified", "extraction_error", "c", "d", "sha-a")
    rows = A.read(task)
    assert len(rows) == 2, "the history is append-only"
    latest = A.overlay(task)["c0001"]
    assert latest["verdict"] == "unverified"
    assert latest["basis"] == "extraction_error"


def test_a_grounded_claim_can_be_reversed_to_contradicted(tmp_path):
    """E4: a source can be retracted after publication."""
    task = _task(tmp_path)
    row = A.adjudicate(task, "c0002", "contradicted", "source_retracted",
                       "a", "b", "sha-b")
    assert row["from"] == "grounded" and row["verdict"] == "contradicted"


def test_the_summary_counts_bases_and_names_both_checkers(tmp_path):
    task = _task(tmp_path)
    A.adjudicate(task, "c0001", "grounded", "source_corrected", "a", "b", "sha-a")
    A.adjudicate(task, "c0002", "contradicted", "source_retracted", "c", "d", "sha-b")
    summary = A.summary(task)
    assert summary["claims_touched"] == 2 and summary["reversed"] == 2
    assert summary["by_basis"] == {"source_corrected": 1, "source_retracted": 1}
    assert summary["rows"][0]["checkers"] == ["a", "b"]


def test_a_reversal_that_changes_nothing_is_not_counted_as_reversed(tmp_path):
    task = _task(tmp_path)
    A.adjudicate(task, "c0002", "grounded", "entailment_error", "a", "b", "sha-b")
    summary = A.summary(task)
    assert summary["claims_touched"] == 1
    assert summary["reversed"] == 0


def test_the_report_carries_the_overlay_and_keeps_the_original(tmp_path, monkeypatch):
    """INV-RES-13: the gate's verdict and the gate's counts are not rewritten."""
    from adverge.retrieval import report as report_mod

    task = _task(tmp_path)
    A.adjudicate(task, "c0001", "grounded", "source_corrected", "a", "b", "sha-a")

    minimal = {"task_id": "t", "question": "q", "markdown": "# Report\n",
               "claim_source_map": [
                   {"claim_id": "c0001", "verification_status": "contradicted",
                    "source_text_sha256": "sha-a", "span_basis": "source_text",
                    "text": "a finding"}],
               "counts": {"grounded": 0, "contradicted": 1, "unverified": 0},
               "generated_at": "now", "sources": [], "gaps": [],
               "research_gaps": [], "conflicts": [], "method": "extractive",
               "method_note": "", "output_format": "prose",
               "findings": [], "verification_status": {}}
    monkeypatch.setattr(report_mod, "build_report",
                        lambda state, fmt, graph=None: json.loads(json.dumps(minimal)))
    out = report_mod.write_report(task, {"task_id": "t"})

    claim = out["claim_source_map"][0]
    assert claim["verification_status"] == "contradicted", "the original stands"
    assert claim["adjudicated_verdict"] == "grounded"
    assert claim["adjudicated_basis"] == "source_corrected"
    assert claim["adjudicators"] == ["a", "b"]
    assert claim["span_basis"] == "source_text", "a reversal stays re-checkable"
    assert out["counts"]["contradicted"] == 1, "the gate's counts are unchanged"
    assert out["adjudication"]["reversed"] == 1
    assert "Verdicts a review changed" in out["markdown"]
    verification = json.loads((task / "verification_result.json").read_text())
    assert verification["claim_source_map"][0]["verification_status"] == "contradicted"


def test_a_report_without_adjudications_gains_no_block(tmp_path, monkeypatch):
    from adverge.retrieval import report as report_mod

    task = _task(tmp_path)
    minimal = {"task_id": "t", "question": "q", "markdown": "# Report\n",
               "claim_source_map": [], "counts": {}, "generated_at": "now",
               "sources": [], "gaps": [], "research_gaps": [], "conflicts": [],
               "method": "extractive", "method_note": "",
               "output_format": "prose", "findings": [],
               "verification_status": {}}
    monkeypatch.setattr(report_mod, "build_report",
                        lambda state, fmt, graph=None: json.loads(json.dumps(minimal)))
    out = report_mod.write_report(task, {"task_id": "t"})
    assert "adjudication" not in out
    assert "Verdicts a review changed" not in (task / "report.md").read_text()
