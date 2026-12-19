"""PART 398 gate: the console audit closure."""
from __future__ import annotations

import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
PART_HEADING = re.compile(r"^# PART (\d+)\b", re.M)
INV_DEF = re.compile(r"^\|\s*(INV-\d+)\s*\|", re.M)


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 398 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_398_is_terminal_and_its_marker_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 398
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 398")
    heading = text.index("# PART 398 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 398") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 398; INV-6501..6516 (16)" in part
    assert "**Next free:** PART 399 · INV-6517 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6501, 6517)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part, token


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_complete_copies_are_clean():
    import subprocess
    import sys

    proc = subprocess.run([sys.executable, str(ROOT / "scripts/spec/audit_complete_copies.py")],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-1000:]
    assert "DRIFTED" not in proc.stdout


def test_the_qa_record_is_carried():
    assert (ROOT / "docs/qa/CONSOLE_QA_2026-11-23.md").is_file()
    part = _part()
    assert "docs/qa/CONSOLE_QA_2026-11-23.md" in part
    assert "tests/test_part398_console_closure.py" in part


def test_the_measured_modes_are_named_in_the_part():
    part = _part()
    for mode in ("swarm_solo", "swarm_convergence", "swarm_relay",
                 "swarm_sidekick", "swarm_verifier", "swarm_sequential"):
        assert "`%s`" % mode in part
    assert "20.9 s" in part and "24.9 s" in part
    assert "E_SEQ_DIRTY_TREE" in part
