"""The recent specification Parts must declare and define the same ids once.

The 2026-11-30 audit found PART 456's body reusing INV-6769/INV-6770 and
CHK-1778/CHK-1779, which PART 458 also declares. The cursor still passed because
it reads the live cursor, not the per-Part definition tables. This test reads the
tables themselves for the decision-layer Parts and checks the chain:

* a Part's header range equals the ids it defines in its own table;
* no two Parts in the chain declare the same id;
* the "next free" line is the next Part's first id.
"""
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
SPEC = ROOT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
FIRST = 452  # the advisory decision layer; earlier Parts carry historical aliases


def _parts(text: str):
    heads = [(int(m.group(1)), m.start())
             for m in re.finditer(r"^# PART (\d+)\b", text, re.M)]
    heads.sort()
    for index, (number, start) in enumerate(heads):
        end = heads[index + 1][1] if index + 1 < len(heads) else len(text)
        yield number, text[start:end]


def _range(section: str, prefix: str):
    match = re.search(prefix + r"-(\d+)\.\.(?:" + prefix + r"-)?(\d+)", section)
    return set(range(int(match.group(1)), int(match.group(2)) + 1)) if match else set()


def _defined(section: str, prefix: str):
    return {int(value) for value in re.findall(
        r"^\|\s*" + prefix + r"-(\d+)\s*\|", section, re.M)}


def test_recent_parts_declare_exactly_the_ids_they_define():
    text = SPEC.read_text(encoding="utf-8")
    seen_inv, seen_chk = set(), set()
    checked = 0
    for number, section in _parts(text):
        if number < FIRST:
            continue
        inv, chk = _range(section, "INV"), _range(section, "CHK")
        if not inv and not chk:
            continue
        assert inv == _defined(section, "INV"), (
            f"PART {number}: header INV range {sorted(inv)} != defined "
            f"{sorted(_defined(section, 'INV'))}")
        assert chk == _defined(section, "CHK"), (
            f"PART {number}: header CHK range {sorted(chk)} != defined "
            f"{sorted(_defined(section, 'CHK'))}")
        assert not (inv & seen_inv), f"PART {number} reuses INV ids {sorted(inv & seen_inv)}"
        assert not (chk & seen_chk), f"PART {number} reuses CHK ids {sorted(chk & seen_chk)}"
        seen_inv |= inv
        seen_chk |= chk
        checked += 1
    assert checked >= 7


def test_the_next_free_line_is_the_next_parts_allocation():
    text = SPEC.read_text(encoding="utf-8")
    parts = dict(_parts(text))
    for number in range(FIRST, max(parts) + 1):
        section = parts[number]
        match = re.search(
            r"Next free after PART " + str(number) +
            r":\*\* PART (\d+); INV-(\d+); CHK-(\d+)", section)
        if not match:
            continue
        next_part, next_inv, next_chk = (int(match.group(1)), int(match.group(2)),
                                         int(match.group(3)))
        if next_part not in parts:
            continue
        following = parts[next_part]
        following_inv = _range(following, "INV")
        if following_inv:
            assert next_inv == min(following_inv), (
                f"PART {number} says INV-{next_inv}, PART {next_part} starts "
                f"at {sorted(following_inv)[:1]}")
        following_chk = _range(following, "CHK")
        if following_chk:
            assert next_chk == min(following_chk), (
                f"PART {number} says CHK-{next_chk}, PART {next_part} starts "
                f"at {sorted(following_chk)[:1]}")
