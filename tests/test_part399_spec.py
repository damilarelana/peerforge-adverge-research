"""PART 399 gate: the research synthesis panel."""
from __future__ import annotations

import re
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
LIVE = ROOT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = ROOT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
PART_HEADING = re.compile(r"^# PART (\d+)\b", re.M)
INV_DEF = re.compile(r"^\|\s*(INV-\d+)\s*\|", re.M)


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 399 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_399_is_terminal_and_marker_precedes_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 399
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 399")
    heading = text.index("# PART 399 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 399") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 399; INV-6517..6528 (12)" in part
    assert "**Next free:** PART 400 · INV-6529 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6517, 6529)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()
