"""PART 403 gate: the split, the verifier and the invocation lifecycle."""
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
    start = text.index("# PART 403 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_403_is_recorded_and_the_archive_matches():
    text = _text()
    # Repointed per INV-5625: a gate that pins a superseded terminal constant
    # reddens on the next append for the only reason the append happens. What
    # this gate owns is that its Part is present and that a later Part is the
    # terminal one, so the number is derived and the ownership is asserted.
    match = re.search(r"PART (\d+) TERMINAL", text.splitlines()[0])
    assert match, text.splitlines()[0]
    assert int(match.group(1)) >= 403, match.group(0)
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 403
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()
    marker = text.index("# END-SPEC ADDENDUM — PART 403")
    heading = text.index("# PART 403 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 403") == 1


def test_allocation_and_next_free():
    part = _part()
    assert "PART 403; INV-6571..6571 (1); CHK-1643..1643 (1)" in part
    assert "**Next free after PART 403:** PART 404; INV-6572; CHK-1644." in part
    assert re.findall(r"^\|\s*(INV-\d+)\s*\|", part, re.M) == ["INV-6571"]
    assert "CHK-1643" in part


def test_no_placeholder_tokens():
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in _part(), token


def test_the_selector_and_capabilities_match_the_part():
    from adverge.modes import registry
    from adverge.orchestration import capabilities

    # PART 488 adds the opt-in AMS phased structure to the selector; the later
    # Fable 5.2 task-tree structure adds swarm_tasktree (eight AC modes).
    assert len(registry.AC_MODES) == 8
    assert "swarm_phased" in registry.AC_MODES
    assert "swarm_tasktree" in registry.AC_MODES
    assert registry.SELECTABLE_MODES == tuple(
        mode for mode in registry.PORTED_MODES if mode in registry.AC_MODES)
    assert {row["id"] for row in capabilities.rows()} == {"batch", "rsi", "system"}
    # PART 404 supersedes §403.7 L1 for Batch only.
    assert capabilities.row("batch")["integral"] is True
    assert capabilities.row("rsi")["integral"] is True
    assert capabilities.row("system")["integral"] is True


def test_the_verifier_is_a_selecting_plan():
    from adverge.runner.engine import plan_for

    plan = plan_for("swarm_verifier")
    assert plan.select == "best_of"
    assert plan.critique is False and plan.revise is False
    assert plan.max_rounds == 1
    assert (ROOT / "development" / "code" / "adverge" / "runner" / "invocation.py").exists()
    assert (ROOT / "development" / "code" / "tests" / "test_swarm_verifier_mode.py").exists()
    assert (ROOT / "development" / "code" / "tests" / "test_invocation_scope.py").exists()
