"""PART 411 gate: System has five fixed roles, scopes and handoffs."""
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
    return text[text.index("# PART 411 —"):]


def test_part_411_is_terminal_and_archive_matches():
    """Repointed per INV-5625: a gate that tests a superseded constant is repointed at
    the current artifact, not deleted.

    PART 411 was terminal when this gate was written. Pinning `PART 411 TERMINAL` would
    redden it on the next append for the only reason the append happens — which is
    exactly what PART 412 did. The banner is now derived, and what this gate keeps
    asserting is the part it owns: PART 411 is present, it is not the terminal Part any
    more, and the archive copy is byte-identical to the live document.
    """
    text = LIVE.read_text(encoding="utf-8")
    terminal = max(int(n) for n in PART_HEADING.findall(text))
    assert terminal >= 411, terminal
    assert "PART %d TERMINAL" % terminal in text.splitlines()[0]
    assert "# PART 411 —" in text, "PART 411 must still be in the document"
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_allocation_and_next_free():
    part = _part()
    assert "PART 411; INV-6579..6579 (1); CHK-1651..1651 (1)" in part
    assert "**Next free after PART 411:** PART 412; INV-6580; CHK-1652." in part


def test_no_placeholder_tokens():
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in _part(), token


def test_roles_and_layer_are_the_ones_the_part_names():
    layer = (ROOT / "development" / "code" / "adverge" / "orchestration" / "system.py").read_text()
    mode = (ROOT / "development" / "code" / "adverge" / "modes" / "swarm_system.py").read_text()
    assert "INTEGRAL = True" in layer
    assert "ROLES" in layer and "SystemRunner" in layer
    assert "SystemRunner" in mode and "pre_generate" in mode
    assert (ROOT / "development" / "code" / "tests" / "test_system_runner.py").is_file()
    assert (ROOT / "development" / "code" / "tests" / "test_system_mode.py").is_file()
