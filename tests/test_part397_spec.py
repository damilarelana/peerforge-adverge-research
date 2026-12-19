"""PART 397 gate: the span judge, the rotation command, the annotation pack."""
from __future__ import annotations

import json
import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
PART_HEADING = re.compile(r"^# PART (\d+)\b", re.M)
INV_DEF = re.compile(r"^\|\s*(INV-\d+)\s*\|", re.M)


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 397 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_397_is_terminal_and_its_marker_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 397
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 397")
    heading = text.index("# PART 397 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 397") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 397; INV-6485..6500 (16)" in part
    assert "**Next free:** PART 398 · INV-6501 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6485, 6501)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_span_judge_is_shipped_and_configured():
    src = (ROOT / "adverge/retrieval/entailment.py").read_text(encoding="utf-8")
    for token in ("def build_span_prompt(", "def _span_decisions(",
                  "span_model_kept", "span_model_rejected",
                  "span_relevance_mode", "invalid_mode:", "lexical_floor"):
        assert token in src, token
    config = json.loads((ROOT / "adverge/config.json").read_text())
    block = config["retrieval"]["synthesis"]["entailment"]["span_relevance"]
    assert block["mode"] == "lexical"
    assert block["lexical_floor"] == 0.1
    assert block["max_rows"] == 8


def test_rotation_and_the_annotation_pack_are_shipped():
    shared = (ROOT / "scripts/shared_artefact.py").read_text(encoding="utf-8")
    for token in ("def rotate(", "def set_not_after(", "--grace-days"):
        assert token in shared, token
    assert (ROOT / "adverge/retrieval/cross_encoder.py").is_file()
    assert (ROOT / "scripts/eval_span_band.py").is_file()
    assert (ROOT / "scripts/multinli_human_iaa.py").is_file()
    assert (ROOT / "docs/qa/HUMAN_IAA_2026-11-23.md").is_file()
    assert (ROOT / "docs/qa/SPAN_BAND_2026-11-23.md").is_file()
    assert (ROOT / "scripts/iaa_pack.py").is_file()
    pack = (ROOT / "scripts/iaa_pack.py").read_text(encoding="utf-8")
    for token in ("def pack(", "def score(", "Cohen's kappa", "unlabelled"):
        assert token in pack, token


def test_the_test_map_names_the_gate_file():
    part = _part()
    assert "tests/test_part397_spec.py" in part
    assert "tests/test_synthesis_entailment.py" in part
    assert "tests/test_shared_artefact.py" in part
    assert "tests/test_iaa_pack.py" in part
    assert "tests/test_human_iaa.py" in part
