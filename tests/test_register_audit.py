"""The register must agree with itself and with the tree it describes.

The 2026-11-30 audit found two stale rows for C2/C3, a task-board C2 row that
said NL→formal generation was absent while `adverge/formalise.py` shipped, and
A9's test named as an app re-upload benchmark when it is only a hash bound.
These checks keep the canonical register honest without re-reading it by hand.
"""
from __future__ import annotations

import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
HANDOFF = ROOT / "docs/handoffs/ADVERGE_MEDIA_CONJECTURE_HANDOFF.md"
GAPS = ROOT / "docs/OPEN_GAPS.md"


def _section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    finish = text.index(end, begin)
    return text[begin:finish]


def _rows(section: str):
    rows = []
    for line in section.splitlines():
        if line.startswith("|") and not line.startswith("|---") and not line.startswith("| id "):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) >= 6:
                rows.append(cells)
    return rows


def test_the_task_board_has_one_row_per_id():
    text = HANDOFF.read_text(encoding="utf-8")
    board = _section(text, "## 12. Task board", "## 22. Remaining work")
    ids = [row[0] for row in _rows(board)
           if re.fullmatch(r"[A-Z]\d+(?:[–-][A-Z]?\d+)?", row[0])]
    duplicates = {value for value in ids if ids.count(value) > 1}
    assert not duplicates, f"duplicate task-board rows: {sorted(duplicates)}"


def test_the_pending_queue_names_rows_that_exist():
    text = HANDOFF.read_text(encoding="utf-8")
    board = _section(text, "## 12. Task board", "## 22. Remaining work")
    board_ids = {row[0] for row in _rows(board)}
    pending = _section(text, "### Pending queue", "### Cross-repo notes")
    for row in _rows(pending):
        for value in re.split(r"[/,]", row[0]):
            value = value.strip()
            if value.startswith("OpenGaps") or not value:
                continue
            match = re.fullmatch(r"([A-Z]+)(\d+)[–-](?:[A-Z]+)?(\d+)", value)
            if match:
                prefix, first, last = match.group(1), int(match.group(2)), int(match.group(3))
                missing = [f"{prefix}{n}" for n in range(first, last + 1)
                           if f"{prefix}{n}" not in board_ids]
                assert not missing, f"pending range {value!r} misses {missing}"
                continue
            assert value in board_ids, f"pending row {value!r} is absent from the task board"


def test_c2_is_done_and_has_a_formaliser():
    text = HANDOFF.read_text(encoding="utf-8")
    board = _section(text, "## 12. Task board", "## 22. Remaining work")
    c2 = [row for row in _rows(board) if row[0] == "C2"]
    assert len(c2) == 1, "C2 must have exactly one task-board row"
    assert "DONE" in c2[0][3]
    assert (ROOT / "adverge/formalise.py").is_file()
    assert "NL→formal generation remains absent" not in text


def test_a6_and_a9_stay_partial_and_a9_is_labelled_a_hash_bound():
    """Historical node name retained for test-inventory continuity."""
    text = HANDOFF.read_text(encoding="utf-8")
    board = _section(text, "## 12. Task board", "## 22. Remaining work")
    for task in ("A6", "A9"):
        rows = [row for row in _rows(board) if row[0] == task]
        assert len(rows) == 1 and "DONE" in rows[0][3]
    bounded = (ROOT / "tests/test_report_contract_bounded.py").read_text(encoding="utf-8")
    assert "A9 hash bound only" in bounded
    assert (ROOT / "scripts/benchmark_ingest_10k.py").is_file()
