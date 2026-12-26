"""PART 409 gate: the packaged guide is reachable and has all editions."""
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
    start = text.index("# PART 409 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_409_is_recorded_and_the_archive_matches():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 409
    # Repointed per INV-5625: a gate that pins a superseded terminal constant
    # reddens on the next append for the only reason the append happens. What
    # this gate owns is that its Part is present and that a later Part is the
    # terminal one, so the number is derived and the ownership is asserted.
    match = re.search(r"PART (\d+) TERMINAL", text.splitlines()[0])
    assert match, text.splitlines()[0]
    assert int(match.group(1)) >= 409, match.group(0)
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()
    marker = text.index("# END-SPEC ADDENDUM — PART 409")
    heading = text.index("# PART 409 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 409") == 1


def test_allocation_and_next_free():
    part = _part()
    assert "PART 409; INV-6577..6577 (1); CHK-1649..1649 (1)" in part
    assert "**Next free after PART 409:** PART 410; INV-6578; CHK-1650." in part
    assert re.findall(r"^\|\s*(INV-\d+)\s*\|", part, re.M) == ["INV-6577"]
    assert re.findall(r"^\|\s*(CHK-\d+)\s*\|", part, re.M) == ["CHK-1649"]


def test_no_placeholder_tokens():
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in _part(), token


def test_the_guide_route_and_editions_are_the_ones_the_part_names():
    server = (ROOT / "development" / "code" / "gui" / "backend" / "main.py").read_text()
    nav = (ROOT / "development" / "code" / "gui" / "frontend" / "index.html").read_text()
    assert "GUIDE_URL_PREFIX" in server and '"/docs/user-guide"' in server
    assert 'href="/docs/user-guide/"' in nav
    for name in ("USER-GUIDE.md", "user-guide.pdf", "REFERENCE.md", "reference.html"):
        assert (ROOT / "development" / "code" / "docs" / "user-guide" / name).is_file(), name
