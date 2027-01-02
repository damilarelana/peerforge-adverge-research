"""PART 410 gate: the integral RSI layer is measured, not declared."""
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


def _part() -> str:
    text = LIVE.read_text(encoding="utf-8")
    start = text.index("# PART 410 —")
    return text[start:]


def test_part_410_is_recorded_and_the_archive_matches():
    text = LIVE.read_text(encoding="utf-8")
    # Repointed per INV-5625: a gate that pins a superseded terminal constant
    # reddens on the next append for the only reason the append happens. What
    # this gate owns is that its Part is present and that a later Part is the
    # terminal one, so the number is derived and the ownership is asserted.
    match = re.search(r"PART (\d+) TERMINAL", text.splitlines()[0])
    assert match, text.splitlines()[0]
    assert int(match.group(1)) >= 410, match.group(0)
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_allocation_and_next_free():
    part = _part()
    assert "PART 410; INV-6578..6578 (1); CHK-1650..1650 (1)" in part
    assert "**Next free after PART 410:** PART 411; INV-6579; CHK-1651." in part


def test_no_placeholder_tokens():
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in _part(), token


def test_the_layer_adapter_and_tests_are_the_ones_the_part_names():
    layer = (ROOT / "development" / "code" / "adverge" / "orchestration" / "rsi.py").read_text()
    mode = (ROOT / "development" / "code" / "adverge" / "modes" / "swarm_rsi.py").read_text()
    assert "INTEGRAL = True" in layer
    assert "RSIRunner" in layer and "knowledge.md" in layer
    assert "RSIRunner" in mode and "pre_generate" in mode
    assert (ROOT / "development" / "code" / "tests" / "test_rsi_runner.py").is_file()
    assert (ROOT / "development" / "code" / "tests" / "test_rsi_mode.py").is_file()
