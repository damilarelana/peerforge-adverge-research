"""PART 396 gate: the published answer, operating point, affordability gate."""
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
    start = text.index("# PART 396 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_396_is_terminal_and_its_marker_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 396
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 396")
    heading = text.index("# PART 396 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 396") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 396; INV-6473..6484 (12)" in part
    assert "**Next free:** PART 397 · INV-6485 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6473, 6485)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_answer_and_evidence_surfaces_are_shipped():
    src = (ROOT / "adverge/retrieval/entailment.py").read_text(encoding="utf-8")
    for token in ("evidence_sections", 'result["withheld"]',
                  "answer_allowed", "evidence_allowed"):
        assert token in src, token
    config = json.loads((ROOT / "adverge/config.json").read_text())
    block = config["retrieval"]["synthesis"]["entailment"]
    assert block["abstain_below"] == 0.9
    assert block["operating_point"]["chosen_threshold"] == 0.9
    loop = (ROOT / "adverge/retrieval/loop.py").read_text(encoding="utf-8")
    assert "def _answer_budget_insufficient(" in loop
    assert "insufficient_budget_for_answer" in loop


def test_the_operating_point_is_recorded():
    doc = (ROOT / "docs/qa/ENTAILMENT_OPERATING_POINT.md").read_text()
    assert "0.90" in doc and "1.000" in doc and "0.931" in doc
    assert "withheld" in doc.lower()


def test_the_test_map_names_the_gate_file():
    part = _part()
    assert "tests/test_part396_spec.py" in part
    assert "tests/test_synthesis_entailment.py" in part
