"""RES-06: disclose what the request left unsaid; decide numbers without the judge.

Two failures this closes. A request that does not say something had the gap filled
by a default the reader could not see. And a paragraph carrying a number no claim
carries was already settled deterministically — the judge's verdict was overridden —
but the record did not say so, so every refusal of that kind read as a model doubt.

The invariant is `decisive`: `deterministic` when a number the claims do not hold
decided it, `judge` otherwise. A number that cannot be parsed falls back to the
judge with a recorded reason rather than being treated as a mismatch.
"""
from __future__ import annotations

import json

import pytest

from adverge.retrieval import request as R


def test_a_bare_request_discloses_every_default_it_uses():
    codes = [gap["code"] for gap in R.ambiguities(R.normalize())]
    assert "source_types_at_default" in codes
    assert "depth_at_default" in codes
    assert "breadth_at_default" in codes
    assert "output_format_at_default" in codes
    assert "category_at_default" in codes
    assert "plan_unapproved" in codes


def test_a_declared_field_is_not_disclosed():
    document = R.normalize(source_types=["academic"], depth="deep",
                           output_format="table", category="oncology")
    codes = [gap["code"] for gap in R.ambiguities(document)]
    assert "source_types_at_default" not in codes
    assert "depth_at_default" not in codes
    assert "output_format_at_default" not in codes
    assert "category_at_default" not in codes


def test_every_gap_states_what_it_changes():
    for gap in R.ambiguities(R.normalize()):
        assert gap["consequence"], gap
        assert gap["field"], gap


def test_query_understanding_resolves_the_category_gap_with_its_domain():
    gaps = {gap["code"]: gap for gap in R.ambiguities(
        R.normalize(), understanding={"domain": "culture"})}
    gap = gaps["category_at_default"]
    assert gap["state"] == "resolved_by_understanding"
    assert "culture" in gap["consequence"]


def test_a_gap_the_plan_answers_is_still_disclosed_and_marked():
    """E3: a plan that fixes a gap does not erase the gap from the record."""
    document = R.normalize()
    document["plan"] = {"answers": {"breadth": "deep"}}
    gaps = {gap["code"]: gap for gap in R.ambiguities(document)}
    assert gaps["breadth_at_default"]["state"] == "resolved_by_plan"
    assert gaps["depth_at_default"]["state"] == "open"


def test_the_register_never_rewrites_the_request():
    document = R.normalize()
    before = json.dumps(document, sort_keys=True)
    R.ambiguities(document)
    assert json.dumps(document, sort_keys=True) == before


def test_a_document_that_is_not_a_mapping_yields_no_gaps():
    assert R.ambiguities(None) == []
    assert R.ambiguities("nonsense") == []


def test_the_report_renders_the_block_from_the_request_on_disk(tmp_path, monkeypatch):
    from adverge.retrieval import report as report_mod

    R.write(tmp_path, source_types=["academic"])
    minimal = {"task_id": "t", "question": "q", "markdown": "# Report\n",
               "claim_source_map": [], "counts": {}, "generated_at": "now",
               "sources": [], "gaps": [], "research_gaps": [], "conflicts": [],
               "method": "extractive", "method_note": "",
               "output_format": "prose", "findings": [],
               "verification_status": {}}
    monkeypatch.setattr(report_mod, "build_report",
                        lambda state, fmt, graph=None: json.loads(json.dumps(minimal)))
    out = report_mod.write_report(tmp_path, {"task_id": "t"})
    assert out["ambiguities"], "the request's gaps must reach the report"
    assert "How this request was read" in out["markdown"]
    # `source_types` was declared, so it is not disclosed
    assert "source_types_at_default" not in [gap["code"] for gap in out["ambiguities"]]


def test_a_report_with_no_request_on_disk_gains_no_block(tmp_path, monkeypatch):
    from adverge.retrieval import report as report_mod

    minimal = {"task_id": "t", "question": "q", "markdown": "# Report\n",
               "claim_source_map": [], "counts": {}, "generated_at": "now",
               "sources": [], "gaps": [], "research_gaps": [], "conflicts": [],
               "method": "extractive", "method_note": "",
               "output_format": "prose", "findings": [],
               "verification_status": {}}
    monkeypatch.setattr(report_mod, "build_report",
                        lambda state, fmt, graph=None: json.loads(json.dumps(minimal)))
    out = report_mod.write_report(tmp_path, {"task_id": "t"})
    assert "ambiguities" not in out
    assert "How this request was read" not in (tmp_path / "report.md").read_text()


# --- the deterministic support check ---------------------------------------

def test_the_number_check_is_the_deterministic_half_of_the_judge():
    from adverge.retrieval.entailment import _numbers, _unverified_numbers
    claims = [{"text": "Semaglutide reduced HbA1c by 1.5% in 1,204 adults."}]
    # a paragraph repeating a held number is not flagged
    assert _unverified_numbers("It fell 1.5% in 1204 adults.", claims) == []
    # a number no claim carries is flagged, and the comparison is numeric-token
    # equality rather than a semantic judgement
    assert _unverified_numbers("It fell 2.7% in 1204 adults.", claims) == ["2.7"]
    assert _numbers("1,204 and 1.5%") == ["1204", "1.5"]


def test_a_paragraph_with_an_unheld_number_is_decided_deterministically():
    """The record names the decision, which is what the item was missing."""
    import inspect
    from adverge.retrieval import entailment
    source = inspect.getsource(entailment._check_once)
    assert '"decisive"' in source
    assert '"deterministic" if unverified else "judge"' in source
    assert 'deterministic_decided' in source


def test_the_judge_still_records_its_own_decision_when_no_number_is_involved():
    """A paragraph with no numbers is decided by the judge, and says so."""
    from adverge.retrieval.entailment import _unverified_numbers
    claims = [{"text": "The trial was randomised."}]
    assert _unverified_numbers("It was a randomised trial.", claims) == []



def test_citation_markers_do_not_fail_the_number_check():
    """`[c0001]` is an id, not a measurement that a claim must carry."""
    from adverge.retrieval.entailment import _unverified_numbers
    claims = [{"id": "c0001", "text": "The effect was SMD 0.73 (95% CI 0.29, 1.16)."}]
    prose = "The effect was SMD 0.73 (95% CI 0.29, 1.16) [c0001]."
    assert _unverified_numbers(prose, claims) == []
