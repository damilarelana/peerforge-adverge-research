"""PART 404 gate: research's integral Batch layer over independent questions."""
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
    start = text.index("# PART 404 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_404_is_recorded_and_the_archive_matches():
    text = _text()
    # Repointed per INV-5625: a gate that pins a superseded terminal constant
    # reddens on the next append for the only reason the append happens. What
    # this gate owns is that its Part is present and that a later Part is the
    # terminal one, so the number is derived and the ownership is asserted.
    match = re.search(r"PART (\d+) TERMINAL", text.splitlines()[0])
    assert match, text.splitlines()[0]
    assert int(match.group(1)) >= 404, match.group(0)
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 404
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()
    marker = text.index("# END-SPEC ADDENDUM — PART 404")
    heading = text.index("# PART 404 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 404") == 1


def test_allocation_and_next_free():
    part = _part()
    assert "PART 404; INV-6572..6572 (1); CHK-1644..1644 (1)" in part
    assert "**Next free after PART 404:** PART 405; INV-6573; CHK-1645." in part
    assert re.findall(r"^\|\s*(INV-\d+)\s*\|", part, re.M) == ["INV-6572"]
    assert "CHK-1644" in part


def test_no_placeholder_tokens():
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in _part(), token


def test_the_batch_layer_is_integral_and_the_selector_is_unchanged():
    from adverge.modes import registry
    from adverge.orchestration import capabilities

    # PART 488 adds the opt-in AMS phased structure to the selector; the later
    # Fable 5.2 task-tree structure adds swarm_tasktree (eight AC modes).
    assert len(registry.AC_MODES) == 8
    assert "swarm_phased" in registry.AC_MODES
    assert "swarm_tasktree" in registry.AC_MODES
    assert registry.SELECTABLE_MODES == tuple(
        mode for mode in registry.PORTED_MODES if mode in registry.AC_MODES)
    assert capabilities.row("batch")["available"] is True
    assert capabilities.row("batch")["integral"] is True
    assert capabilities.row("batch")["entry"] == (
        "adverge.modes.swarm_batch:run_swarm_batch")
    assert capabilities.row("rsi")["integral"] is True
    assert capabilities.row("system")["integral"] is True


def test_the_layer_and_adapter_are_the_modules_the_part_names():
    assert (ROOT / "development" / "code" / "adverge" / "orchestration" / "batch.py").exists()
    assert (ROOT / "development" / "code" / "adverge" / "modes" / "swarm_batch.py").exists()
    assert (ROOT / "development" / "code" / "tests" / "test_batch_runner.py").exists()
    assert (ROOT / "development" / "code" / "tests" / "test_research_batch.py").exists()
