"""PART 407 gate: mode ceiling, final artifact and operator trigger."""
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
    start = text.index("# PART 407 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_407_is_recorded_and_the_archive_matches():
    text = _text()
    # Repointed per INV-5625: a gate that pins a superseded terminal constant
    # reddens on the next append for the only reason the append happens. What
    # this gate owns is that its Part is present and that a later Part is the
    # terminal one, so the number is derived and the ownership is asserted.
    match = re.search(r"PART (\d+) TERMINAL", text.splitlines()[0])
    assert match, text.splitlines()[0]
    assert int(match.group(1)) >= 407, match.group(0)
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 407
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()
    marker = text.index("# END-SPEC ADDENDUM — PART 407")
    heading = text.index("# PART 407 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 407") == 1


def test_allocation_and_next_free():
    part = _part()
    assert "PART 407; INV-6575..6575 (1); CHK-1647..1647 (1)" in part
    assert "**Next free after PART 407:** PART 408; INV-6576; CHK-1648." in part
    assert re.findall(r"^\|\s*(INV-\d+)\s*\|", part, re.M) == ["INV-6575"]
    assert "CHK-1647" in part


def test_no_placeholder_tokens():
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in _part(), token


def test_the_plan_ceiling_and_final_artifact_are_the_ones_the_part_names():
    from adverge.runner.engine import plan_for

    solo = plan_for("swarm_solo")
    assert solo.max_agents == 1 and solo.max_rounds == 1
    assert plan_for("swarm_sidekick").max_agents == 2
    assert plan_for("swarm_relay").max_agents == 3
    assert (ROOT / "development" / "code" / "tests" / "test_research_mode_contract.py").exists()
    assert (ROOT / "development" / "code" / "tests" / "test_research_trigger.py").exists()
    assert "trigger_text" in (ROOT / "development" / "code" / "adverge" / "retrieval" / "pipeline_hook.py").read_text()
    assert "_operator_task" in (ROOT / "development" / "code" / "adverge" / "pipeline" / "entry.py").read_text()
