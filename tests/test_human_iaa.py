"""Human IAA from the MultiNLI annotator columns."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import multinli_human_iaa


def _fixture(path: Path) -> None:
    rows = [
        {"id": "a", "label": True, "provenance": "multinli:validation_matched:p1"},
        {"id": "b", "label": False, "provenance": "multinli:validation_matched:p2"},
        {"id": "c", "label": True, "provenance": "multinli:validation_matched:p3"},
        {"id": "d", "label": True, "provenance": "multinli:validation_matched:missing"},
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")


def _release(path: Path) -> None:
    rows = [
        {"pairID": "p1", "annotator_labels": ["entailment"] * 5},
        {"pairID": "p2", "annotator_labels": ["neutral"] * 5},
        {"pairID": "p3", "annotator_labels": ["entailment"] * 4 + ["neutral"]},
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")


def test_join_and_fleiss_from_the_annotator_columns(tmp_path: Path):
    fixture = tmp_path / "fixture.jsonl"
    release = tmp_path / "dev.jsonl"
    _fixture(fixture)
    _release(release)
    result = multinli_human_iaa.score(fixture, release)
    assert result["joined_rows"] == 3
    assert result["missing_from_release"] == 1
    assert result["fleiss"]["raters"] == 5
    assert result["fleiss"]["fleiss_kappa"] == pytest.approx(0.7222, abs=0.001)
    assert result["human_majority_vs_fixture"]["agreement"] == 1.0
    assert result["pairwise_cohen"]["pairs"] == 10


def test_a_short_join_is_refused(tmp_path: Path):
    fixture = tmp_path / "fixture.jsonl"
    release = tmp_path / "dev.jsonl"
    _fixture(fixture)
    (release).write_text(
        json.dumps({"pairID": "p1", "annotator_labels": ["entailment"] * 5}) + "\n")
    with pytest.raises(ValueError):
        multinli_human_iaa.score(fixture, release)


def test_incomplete_annotation_rows_are_counted_not_scored(tmp_path: Path):
    fixture = tmp_path / "fixture.jsonl"
    release = tmp_path / "dev.jsonl"
    _fixture(fixture)
    rows = [
        {"pairID": "p1", "annotator_labels": ["entailment"] * 5},
        {"pairID": "p2", "annotator_labels": ["neutral"] * 4},
        {"pairID": "p3", "annotator_labels": ["entailment"] * 5},
    ]
    release.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    result = multinli_human_iaa.score(fixture, release)
    assert result["incomplete_annotations"] == 1
    assert result["missing_from_release"] == 1
    assert result["joined_rows"] == 2
