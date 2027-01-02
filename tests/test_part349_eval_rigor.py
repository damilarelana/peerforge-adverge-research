#!/usr/bin/env python3
"""PART 349 — the eval-rigour slice: per-slice recall, an honest interval, a target.

Twelve checks on the module the Part specifies, plus the eval set it reads. Each
test names the invariant it holds, so a failure points at the clause rather than
at a line number.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT))

from adverge.retrieval import eval_rigor  # noqa: E402

EVAL_SET = CHECKOUT / "design/specs/audits/research_eval_set.jsonl"


def row(rid, slice_name, identifiers, min_recall=0.5):
    return {
        "id": rid,
        "system_slice": slice_name,
        "category": "anything",
        "known_answer_identifiers": list(identifiers),
        "min_recall": min_recall,
    }


# ---------------------------------------------------------------- the eval set


def test_t349_01_every_shipped_row_has_a_slice_and_keeps_its_category():
    rows = eval_rigor.load_eval_set(EVAL_SET)
    assert len(rows) == 30
    for r in rows:
        assert isinstance(r["system_slice"], str) and r["system_slice"], r["id"]
        assert r["system_slice"] != r["category"], r["id"]  # INV-5881
    assert len({r["system_slice"] for r in rows}) == 4


def test_t349_02_a_row_without_a_slice_is_a_load_failure():
    with pytest.raises(ValueError, match="system_slice"):
        eval_rigor.recall_by_slice([{"id": "X1", "known_answer_identifiers": ["a"]}], [])


# ------------------------------------------------------------ per-slice recall


def test_t349_03_per_slice_keys_equal_the_slice_set():
    rows = [row("A", "s1", ["doi:1"]), row("B", "s2", ["doi:2"])]
    report = eval_rigor.recall_by_slice(rows, [])
    assert set(report) == {"s1", "s2"}  # INV-5878


def test_t349_04_a_row_without_identifiers_is_skipped_not_failed():
    rows = [row("A", "s1", ["doi:1"]), row("B", "s1", [])]
    report = eval_rigor.recall_by_slice(rows, ["doi:1"])["s1"]
    assert report["n"] == 1 and report["skipped"] == 1 and report["hits"] == 1


def test_t349_05_a_small_slice_is_point_only_with_no_interval():
    rows = [row("A", "s1", ["doi:1"])]
    report = eval_rigor.recall_by_slice(rows, ["doi:1"], min_n_for_ci=10)["s1"]
    assert report["recall"] == 1.0
    assert report["recall_se"] is None
    assert report["recall_with_ci"] is None
    assert report["point_only"] is True  # E29 / INV-5879


def test_t349_06_a_large_slice_carries_a_binomial_interval():
    rows = [row("R%d" % i, "s1", ["doi:%d" % i]) for i in range(12)]
    hits = ["doi:%d" % i for i in range(9)]
    report = eval_rigor.recall_by_slice(rows, hits, min_n_for_ci=10)["s1"]
    assert report["n"] == 12 and report["hits"] == 9
    p = 9 / 12
    expected = math.sqrt(p * (1 - p) / 12)
    assert report["recall_se"] == pytest.approx(expected)
    assert report["recall_with_ci"] == "0.750 ± 0.125"
    assert report["point_only"] is False


def test_t349_07_a_perfect_or_zero_slice_has_no_interval():
    rows = [row("R%d" % i, "s1", ["doi:%d" % i]) for i in range(12)]
    perfect = eval_rigor.recall_by_slice(rows, ["doi:%d" % i for i in range(12)], 10)["s1"]
    assert perfect["recall"] == 1.0 and perfect["recall_se"] is None and perfect["point_only"] is True
    zero = eval_rigor.recall_by_slice(rows, [], 10)["s1"]
    assert zero["recall"] == 0.0 and zero["recall_se"] is None and zero["point_only"] is True


def test_t349_08_an_empty_slice_reports_none_never_zero():
    rows = [row("A", "s1", [])]
    report = eval_rigor.recall_by_slice(rows, ["doi:1"])["s1"]
    assert report["n"] == 0 and report["recall"] is None and report["skipped"] == 1


def test_t349_09_a_row_hits_at_its_own_min_recall():
    rows = [row("A", "s1", ["doi:1", "doi:2"], min_recall=1.0),
            row("B", "s1", ["doi:3", "doi:4"], min_recall=0.5)]
    report = eval_rigor.recall_by_slice(rows, ["doi:1", "doi:3"])["s1"]
    assert report["n"] == 2 and report["hits"] == 1  # A misses (half), B hits (half)


# --------------------------------------------------------------- target metric


def test_t349_10_a_disabled_target_is_none_not_false():
    assert eval_rigor.target_met({}, {"enabled": False, "name": "x", "value": 1}) is None
    assert eval_rigor.target_met({}, None) is None


def test_t349_11_an_enabled_target_without_a_field_raises_and_names_it():
    with pytest.raises(ValueError, match="name/value"):
        eval_rigor.target_met({}, {"enabled": True, "name": "", "value": 1})
    with pytest.raises(ValueError, match="name/value"):
        eval_rigor.target_met({}, {"enabled": True, "name": "f1", "value": None})


def test_t349_12_the_target_is_measured_against_its_tolerance():
    session = {"sub_questions": [{"rounds": [{"records": [{"f1": 0.91}]}]}]}
    assert eval_rigor.target_met(session, {"enabled": True, "name": "f1", "value": 0.9}) is False
    assert eval_rigor.target_met(
        session, {"enabled": True, "name": "f1", "value": 0.9, "tolerance": 0.02}) is True
    assert eval_rigor.target_met(
        session, {"enabled": True, "name": "f1", "value": 0.99, "tolerance": 0.05}) is False


def test_t349_21_each_row_is_judged_on_its_own_retrievals():
    """The pooled form credited one slice with another slice's find; this one does not."""
    rows = [row("A", "s1", ["doi:a"]), row("B", "s2", ["doi:b"])]
    pooled = eval_rigor.recall_by_slice(rows, ["doi:a", "doi:b"])
    assert pooled["s2"]["hits"] == 1  # both identifiers in one pool
    per_row = eval_rigor.recall_by_slice_per_row(rows, {"A": ["doi:a"], "B": []})
    assert per_row["s1"]["hits"] == 1 and per_row["s2"]["hits"] == 0
    assert per_row["s2"]["recall"] == 0.0


def test_t349_22_a_row_missing_from_the_map_retrieved_nothing():
    rows = [row("A", "s1", ["doi:a"])]
    report = eval_rigor.recall_by_slice_per_row(rows, {})["s1"]
    assert report["n"] == 1 and report["hits"] == 0


def test_t349_23_the_interval_rule_is_one_function():
    rows = [row("R%d" % i, "s1", ["doi:%d" % i]) for i in range(12)]
    by_row = {r["id"]: (["doi:%d" % i] if i < 9 else []) for i, r in enumerate(rows)}
    per_row = eval_rigor.recall_by_slice_per_row(rows, by_row, 10)["s1"]
    assert per_row["recall_with_ci"] == "0.750 ± 0.125" and per_row["point_only"] is False


def test_t349_24_the_harness_summarises_per_row_and_keeps_the_block_flat():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "harness", CHECKOUT / "design/specs/audits/research_eval_harness.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = eval_rigor.load_eval_set(EVAL_SET)
    results = [{"id": r["id"], "passed": True,
                "retrieved_ids": [str(x).lower() for x in (r["verified_identifiers"] or [])]}
               for r in rows]
    block = module.summarise_slices(rows, results, 10)
    assert set(block) == {"per_slice"}
    assert block["per_slice"]["clinical_outcomes"]["n"] == 18
    for value in block["per_slice"].values():
        assert set(value) == {"n", "hits", "skipped", "recall", "recall_se",
                              "recall_with_ci", "point_only"}


def test_t349_26_the_target_line_has_three_sentences_and_no_zero():
    cfg = lambda **t: {"retrieval": {"target_metric": t}}
    assert eval_rigor.target_line({}, cfg()) == "target: none declared"
    session = {"sub_questions": [{"rounds": [{"records": [{"f1": 0.91}]}]}]}
    assert eval_rigor.target_line(session, cfg(enabled=True, name="f1", value=0.9,
                                              tolerance=0.02)) == "target: f1=0.910/0.900 met"
    assert eval_rigor.target_line(session, cfg(enabled=True, name="f1", value=0.99,
                                              tolerance=0.0)) == "target: f1=0.910/0.990 not met"
    assert eval_rigor.target_line({}, cfg(enabled=True, name="f1", value=1.0)) == \
        "target: f1=not measured (declared 1.0)"


def test_t349_27_the_cli_status_payload_carries_the_target_line():
    body = (ROOT / "adverge/retrieval/cli.py").read_text(encoding="utf-8")
    assert "_rigor.target_line(state, _load_config())" in body
    assert '"target": target' in body
