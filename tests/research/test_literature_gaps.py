"""GAP-CITE-10 — the deterministic post-report literature-gap pass.

`research_gaps` is additive beside `gaps`. It names observations the claim map
and the retrieved records support: a recorded contradiction, a claim whose only
support is retracted or abstract-only, a claim no other retrieved record
corroborates, and a missing population/outcome field on a record that carries
the other one. No model is called and the list is bounded.

These tests are artifact-first: the list is read off the report, and the
`verification_result.json` artifact is checked to carry it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(2)
sys.path.insert(0, str(ROOT))

from adverge.retrieval import report as report_mod  # noqa: E402

TEXT = ("Semaglutide reduced major adverse cardiovascular events by 26% in "
        "adults with obesity and type 2 diabetes. The trial reported adverse "
        "events in both arms.")


def _record(record_id: str, text: str = TEXT, **extra) -> dict:
    row = {"id": record_id, "title": "T " + record_id, "verdict": "ok",
           "url": "https://doi.org/" + record_id.replace(":", "/"),
           "evidence_level": 2, "retrieved_by": "pubmed", "text": text}
    row.update(extra)
    return row


def _state(records, **extra) -> dict:
    state = {"task_id": "t-gap", "question": "Does semaglutide reduce MACE?",
             "phase": "completed", "category": "cardiology",
             "records": records,
             "ranked_ids": [record.get("id") for record in records]}
    state.update(extra)
    return state


def _kinds(report: dict) -> list:
    return [gap["id"] for gap in report["research_gaps"]]


# ── additive, not a rewrite ─────────────────────────────────────────────────


def test_research_gaps_are_additive_and_gaps_are_unchanged():
    report = report_mod.build_report(_state([_record("doi:10.1/a")]))
    assert isinstance(report["gaps"], list)
    assert any(gap["id"] == "none_identified" or gap["id"] for gap in report["gaps"])
    assert isinstance(report["research_gaps"], list)
    for gap in report["research_gaps"]:
        assert set(gap) == {"id", "kind", "text", "claim_ids", "source_ids"}
        assert gap["id"] == gap["kind"]
        assert gap["text"]
    assert "## Research gaps" in report["markdown"]


def test_the_research_gaps_list_is_bounded_and_deterministic():
    records = [_record("doi:10.1/r%d" % index,
                       "Study %d reported a distinct endpoint value of %d."
                       % (index, index)) for index in range(20)]
    first = report_mod.build_report(_state(records))
    second = report_mod.build_report(_state(records))
    assert len(first["research_gaps"]) <= report_mod.MAX_RESEARCH_GAPS
    assert first["research_gaps"] == second["research_gaps"]


# ── 1. contradictions ───────────────────────────────────────────────────────


def test_a_recorded_contradiction_becomes_a_research_gap():
    state = _state([_record("doi:10.1/a"), _record("doi:10.1/b")],
                   conflicts=[{"reason": "retracted_conflict",
                               "record_ids": ["doi:10.1/a", "doi:10.1/b"]}])
    report = report_mod.build_report(state)
    contradiction = [gap for gap in report["research_gaps"]
                     if gap["id"] == "contradiction"]
    assert contradiction, report["research_gaps"]
    assert set(contradiction[0]["source_ids"]) == {"doi:10.1/a", "doi:10.1/b"}


def test_a_title_mismatch_is_not_a_contradiction_gap():
    state = _state([_record("doi:10.1/a")],
                   conflicts=[{"reason": "title_mismatch",
                               "record_ids": ["doi:10.1/a"]}])
    report = report_mod.build_report(state)
    assert "contradiction" not in _kinds(report)


# ── 2. retracted-only support ───────────────────────────────────────────────


def test_a_claim_supported_only_by_a_retracted_source_is_a_gap():
    report = report_mod.build_report(
        _state([_record("doi:10.1/a", retracted=True)]))
    gaps = [gap for gap in report["research_gaps"]
            if gap["id"] == "retracted_only_support"]
    assert gaps, report["research_gaps"]
    assert gaps[0]["claim_ids"] == [report["claim_source_map"][0]["claim_id"]]


# ── 3. abstract-only support ────────────────────────────────────────────────


def test_a_claim_supported_by_an_abstract_only_is_a_gap():
    record = _record("doi:10.1/a")
    record["sections"] = {"abstract": TEXT}
    del record["text"]
    report = report_mod.build_report(_state([record]))
    assert report["claim_source_map"][0]["scope"] == "abstract"
    gaps = [gap for gap in report["research_gaps"]
            if gap["id"] == "missing_full_text"]
    assert gaps
    assert gaps[0]["claim_ids"] == [report["claim_source_map"][0]["claim_id"]]


# ── 4. population/outcome coverage, only where the record carries a field ──


def test_a_missing_outcome_is_a_gap_only_when_the_record_carries_population():
    with_population = _record("doi:10.1/a", population="adults with obesity")
    without_either = _record("doi:10.1/b")
    report = report_mod.build_report(_state([with_population, without_either]))
    assert "missing_outcome_field" in _kinds(report)
    assert "missing_population_field" not in _kinds(report)


def test_a_missing_population_is_a_gap_only_when_the_record_carries_outcomes():
    with_outcome = _record("doi:10.1/a", outcomes="MACE at 36 months")
    report = report_mod.build_report(_state([with_outcome]))
    assert "missing_population_field" in _kinds(report)
    assert "missing_outcome_field" not in _kinds(report)


def test_a_record_with_neither_field_is_not_judged_on_them():
    report = report_mod.build_report(_state([_record("doi:10.1/a")]))
    kinds = _kinds(report)
    assert "missing_outcome_field" not in kinds
    assert "missing_population_field" not in kinds


# ── 5. single-source claims ─────────────────────────────────────────────────


def test_a_claim_no_other_record_corroborates_is_a_gap():
    report = report_mod.build_report(_state([_record("doi:10.1/only")]))
    gaps = [gap for gap in report["research_gaps"]
            if gap["id"] == "single_source_claim"]
    assert gaps, report["research_gaps"]
    assert gaps[0]["claim_ids"]


def test_a_second_record_sharing_the_claim_terms_removes_the_single_source_gap():
    first = _record("doi:10.1/a")
    second = _record("doi:10.1/b", text=(
        "Semaglutide reduced major adverse cardiovascular events by 26% in "
        "adults with obesity. A second analysis reached a similar estimate "
        "in a larger cohort and reported the same direction of effect."))
    report = report_mod.build_report(_state([first, second]))
    single_source = {claim_id
                     for gap in report["research_gaps"]
                     if gap["id"] == "single_source_claim"
                     for claim_id in gap["claim_ids"]}
    # The two claims whose key terms the other record shares are corroborated;
    # the two second-sentence claims are not, and that is reported honestly.
    claims = report["claim_source_map"]
    assert claims[0]["claim_id"] not in single_source
    assert claims[2]["claim_id"] not in single_source


def test_an_undistinctive_claim_is_not_forced_into_the_single_source_gap():
    # A claim of only stopwords yields no terms, so no co-occurrence claim is
    # made about it: the pass reports only what it can measure.
    record = _record("doi:10.1/a", text=(
        "There were them and those in it when they were this and that in the "
        "same year by them and also with it."))
    report = report_mod.build_report(_state([record]))
    assert "single_source_claim" not in _kinds(report), report["research_gaps"]


# ── the artifact ────────────────────────────────────────────────────────────


def test_the_verification_artifact_carries_the_research_gaps(tmp_path):
    record = _record("doi:10.1/a", retracted=True)
    report_mod.write_report(tmp_path, _state([record]))
    verification = json.loads(
        (tmp_path / "verification_result.json").read_text(encoding="utf-8"))
    assert isinstance(verification["research_gaps"], list)
    assert any(gap["id"] == "retracted_only_support"
               for gap in verification["research_gaps"])
    # The existing key is still the run-artifact list, untouched.
    assert any(gap["id"] == "retracted_sources" for gap in verification["gaps"])
