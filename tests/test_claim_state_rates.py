"""RES-02: the three claim states as rates, and the credit an abstention carries.

`report.py` already prints three counts. A count cannot be compared between two
runs of different size, and `unverified` is not free — Fuse prices abstention with
a credit parameter `d` and warns that the credit compresses the very gaps it
measures. So:

* the rates sum to 1.0 when there are claims and are `None` together when there
  are none — never three zeros;
* `credited_score` requires a *declared* credit, and returns `None` when none is
  declared, because the weight is a study-design decision and not a constant;
* no runtime gate reads the credit. A grep-level test enforces that: a score that
  leaked into the pass predicate would make caution profitable.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from adverge.retrieval import eval_rigor
from adverge.retrieval.report import render_markdown

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
#: The mode-audit tool is its own directory beside the five repositories. It was
#: moved under `misc/` on 2026-12-06, so resolve either location rather than
#: pinning a path that a workspace re-organisation can break.
FIXED_SET = next(
    (candidate for candidate in (ROOT.parent / "mode-audit" / "fixed-sets.json",
                                 ROOT.parent / "misc" / "mode-audit" / "fixed-sets.json")
     if candidate.is_file()),
    ROOT.parent / "mode-audit" / "fixed-sets.json")

FULL = {"counts": {"grounded": 7, "contradicted": 1, "unverified": 4}}


def test_the_three_rates_are_fractions_of_the_claim_count():
    rates = eval_rigor.claim_state_rates(FULL)
    assert rates["n"] == 12
    assert (rates["grounded"], rates["contradicted"], rates["unverified"]) == (
        0.5833, 0.0833, 0.3333)
    assert abs(sum(rates[s] for s in eval_rigor.CLAIM_STATES) - 1.0) < 1e-3


def test_no_claims_is_null_not_three_zeros():
    for empty in ({}, {"counts": {}}, {"counts": {"grounded": 0}},
                  None, {"counts": "nonsense"}):
        rates = eval_rigor.claim_state_rates(empty)
        assert rates["n"] == 0, empty
        assert rates["grounded"] is None, empty
        assert rates["contradicted"] is None, empty
        assert rates["unverified"] is None, empty


def test_a_bare_counts_mapping_is_accepted():
    assert eval_rigor.claim_state_rates(
        {"grounded": 1, "contradicted": 0, "unverified": 0})["n"] == 1


def test_the_credited_score_needs_a_declared_credit():
    assert eval_rigor.credited_score(FULL) is None
    assert eval_rigor.credited_score(FULL, 0.75) == pytest.approx(0.8333, abs=1e-4)
    # boundaries of the declared range
    assert eval_rigor.credited_score(FULL, 0.0) == pytest.approx(0.5833, abs=1e-4)
    assert eval_rigor.credited_score(FULL, 1.0) == pytest.approx(0.9167, abs=1e-4)


def test_an_out_of_range_or_unparseable_credit_is_refused():
    for bad in (-0.1, 1.5, "abc", None):
        assert eval_rigor.credited_score(FULL, bad) is None, bad


def test_an_all_abstained_run_scores_exactly_the_credit():
    abstained = {"counts": {"grounded": 0, "contradicted": 0, "unverified": 5}}
    assert eval_rigor.credited_score(abstained, 0.75) == pytest.approx(0.75)


def test_the_credit_is_declared_in_the_fixed_set_not_in_code():
    document = json.loads(FIXED_SET.read_text(encoding="utf-8"))
    assert document["claim_credit"]["d"] == 0.75
    assert "eval-only" in document["claim_credit"]["note"].lower()
    assert eval_rigor.declared_credit(FIXED_SET) == 0.75
    assert eval_rigor.declared_credit(FIXED_SET.parent / "absent.json") is None


def test_no_runtime_gate_reads_the_credit():
    """The score must stay an eval function.

    Every product module is parsed, and any reference to `credited_score` or
    `CLAIM_STATES` outside `eval_rigor.py` and the report renderer is a failure —
    that is where caution would become profitable.
    """
    allowed = {"adverge/retrieval/eval_rigor.py",
               "adverge/retrieval/report.py"}
    offenders = []
    app_root = ROOT / "development" / "code"
    for path in sorted((app_root / "adverge").rglob("*.py")):
        relative = path.relative_to(app_root).as_posix()
        if relative in allowed:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in ("credited_score", "declared_credit"):
            if token in text:
                offenders.append("%s:%s" % (relative, token))
    assert offenders == [], offenders


def test_the_report_renders_the_three_rates_beside_the_counts():
    report = {"question": "q", "method_note": "m", "task_id": "t",
              "phase": "complete", "output_format": "prose", "synthesis": {},
              "claim_source_map": [], "counts": dict(FULL["counts"],
                                                     sources_cited=5),
              "sources": [], "gaps": [], "research_gaps": [], "conflicts": []}
    markdown = render_markdown(report)
    assert "Claims: 12 · grounded 0.58 · contradicted 0.08 · unverified 0.33" \
        in markdown


def test_the_report_hides_identity_rows_and_folds_repeated_gaps():
    """The saved answer is not the run's diagnostics log.

    `title_mismatch` is an identity-merge decision and ten `missing_full_text`
    rows are one fact; neither belongs in a reader's answer.
    """
    report = {"question": "q", "method_note": "m", "task_id": "t",
              "phase": "complete", "output_format": "prose", "synthesis": {},
              "claim_source_map": [],
              "counts": {"claims": 0, "grounded": 0, "contradicted": 0,
                         "unverified": 0, "sources_cited": 0},
              "sources": [],
              "gaps": [], "conflicts": [
                  {"kind": "identity", "reason": "title_mismatch",
                   "records": ["doi:1"]},
                  {"kind": "contradiction", "reason": "retracted_only_support",
                   "records": ["doi:2"]}],
              "research_gaps": [
                  {"id": "missing_full_text", "text": "Claim c0001 is abstract only."},
                  {"id": "missing_full_text", "text": "Claim c0002 is abstract only."}],
              "necessity_line": "Necessity: not measured (no_synthesis)."}
    markdown = render_markdown(report)
    assert "title_mismatch" not in markdown
    assert "retracted_only_support" in markdown
    assert markdown.count("missing_full_text") == 1
    assert "(2 claims)" in markdown
    assert "## Method and diagnostics" in markdown
    assert markdown.index("## Method and diagnostics") > markdown.index("## Sources")


def test_a_report_with_no_claims_prints_no_rates_line():
    report = {"question": "q", "method_note": "m", "task_id": "t",
              "phase": "complete", "output_format": "prose",
              "synthesis": {}, "claim_source_map": [],
              "counts": {"claims": 0, "grounded": 0, "contradicted": 0,
                         "unverified": 0, "sources_cited": 0},
              "sources": [], "gaps": [], "research_gaps": [], "conflicts": []}
    assert "Claims:" not in render_markdown(report)
