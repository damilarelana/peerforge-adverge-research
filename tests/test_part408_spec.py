"""PART 408 gate: sequential always exposes the best current answer."""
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


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 408 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_408_is_recorded_and_the_archive_matches():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 408
    # Repointed per INV-5625: a gate that pins a superseded terminal constant
    # reddens on the next append for the only reason the append happens. What
    # this gate owns is that its Part is present and that a later Part is the
    # terminal one, so the number is derived and the ownership is asserted.
    match = re.search(r"PART (\d+) TERMINAL", text.splitlines()[0])
    assert match, text.splitlines()[0]
    assert int(match.group(1)) >= 408, match.group(0)
    
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()
    marker = text.index("# END-SPEC ADDENDUM — PART 408")
    heading = text.index("# PART 408 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 408") == 1


def test_allocation_and_next_free():
    part = _part()
    assert "PART 408; INV-6576..6576 (1); CHK-1648..1648 (1)" in part
    assert "**Next free after PART 408:** PART 409; INV-6577; CHK-1649." in part
    assert re.findall(r"^\|\s*(INV-\d+)\s*\|", part, re.M) == ["INV-6576"]
    assert "CHK-1648" in part


def test_no_placeholder_tokens():
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in _part(), token


def test_the_chain_and_test_are_the_ones_the_part_names():
    source = (ROOT / "development" / "code" / "adverge" / "runner" / "chain.py").read_text()
    assert "_write_final_answer" in source
    assert '"final_output": final_output' in source
    assert (ROOT / "development" / "code" / "tests" / "test_swarm_sequential_chain.py").exists()
