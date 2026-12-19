"""The IAA pack: blind sampling, refusal of a partial sheet, correct kappa."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import iaa_pack


def _write(path: Path, labels):
    path.write_text("\n".join(json.dumps({"id": ident, "label": label})
                              for ident, label in labels) + "\n",
                    encoding="utf-8")


def test_pack_writes_blind_sheets_and_a_manifest(tmp_path: Path):
    fixture = tmp_path / "fixture.jsonl"
    rows = [{"id": "r%d" % index, "paragraph": "p%d" % index,
             "claims": [{"id": "c1", "text": "c%d" % index}],
             "label": bool(index % 2), "note": "model label"}
            for index in range(10)]
    fixture.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    manifest = iaa_pack.pack(fixture, tmp_path / "iaa", sample=4, seed=3)
    assert manifest["sample"] == 4
    assert len(manifest["ids"]) == 4
    for annotator in ("A", "B"):
        sheet = tmp_path / ("iaa/sheets/annotator-%s.jsonl" % annotator)
        written = [json.loads(line) for line in sheet.read_text().splitlines()]
        assert len(written) == 4
        assert all(row["label"] is None for row in written)
        assert all("note" not in row for row in written)
    assert (tmp_path / "iaa/PROTOCOL.md").is_file()


def test_score_refuses_an_unlabelled_row(tmp_path: Path):
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write(a, [("1", 1), ("2", None)])
    _write(b, [("1", 1), ("2", 0)])
    with pytest.raises(ValueError):
        iaa_pack.score(a, b)


def test_score_computes_cohens_kappa(tmp_path: Path):
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write(a, [("1", 1), ("2", 1), ("3", 0), ("4", 0)])
    _write(b, [("1", 1), ("2", 0), ("3", 0), ("4", 0)])
    out = tmp_path / "report.json"
    result = iaa_pack.score(a, b, out)
    assert result["rows"] == 4
    assert result["agreement"] == 0.75
    assert result["kappa"] == 0.5
    assert [row["id"] for row in result["disagreements"]] == ["2"]
    assert json.loads(out.read_text())["kappa"] == 0.5


def test_score_refuses_sheets_that_cover_different_rows(tmp_path: Path):
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write(a, [("1", 1)])
    _write(b, [("2", 1)])
    with pytest.raises(ValueError):
        iaa_pack.score(a, b)
