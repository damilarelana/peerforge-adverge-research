"""PART 400 gate: the per-run utility scope."""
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
    start = text.index("# PART 400 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_400_marker_precedes_heading_and_a_later_part_is_terminal():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 400
    # Repointed per INV-5625: a gate that pins a superseded terminal constant
    # reddens on the next append for the only reason the append happens. What
    # this gate owns is that its Part is present and that a later Part is the
    # terminal one, so the number is derived and the ownership is asserted.
    match = re.search(r"PART (\d+) TERMINAL", text.splitlines()[0])
    assert match, text.splitlines()[0]
    assert int(match.group(1)) >= 403, match.group(0)
    marker = text.index("# END-SPEC ADDENDUM — PART 400")
    heading = text.index("# PART 400 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 400") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 400; INV-6529..6538 (10)" in part
    assert "**Next free after PART 400:** PART 401; INV-6539; CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6529, 6539)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_request_scope_defaults_off_and_refuses_non_boolean():
    from adverge.retrieval import request as request_mod

    assert request_mod.normalize()["ac_scope"] == {"utility": False}
    assert request_mod.normalize(ac_scope={"utility": True})["ac_scope"] == {"utility": True}
    try:
        request_mod.normalize(ac_scope={"utility": "true"})
    except request_mod.RequestError as exc:
        assert exc.field == "ac_scope"
    else:
        raise AssertionError("a string utility value must be refused")


def test_request_stage_modes_are_preserved():
    from adverge.retrieval import request as request_mod

    out = request_mod.normalize(stage_modes={"synthesis": "swarm_solo"})
    assert out["stage_modes"] == {"synthesis": "swarm_solo"}
    try:
        request_mod.normalize(stage_modes={"synthesis": 3})
    except request_mod.RequestError:
        pass
    else:
        raise AssertionError("a non-string mode must be refused")
