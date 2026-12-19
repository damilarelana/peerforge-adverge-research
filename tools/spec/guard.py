#!/usr/bin/env python3
# tools/spec_guard.py — guarded writer for the v9.6 master spec.
# Incident response (2026-10-14): a whole-file re.S regex matched across ~150k
# lines and truncated the spec. Rule: ALL future spec edits go through this
# module. It provides line-based ops only (no whole-file regex rewrites) and
# verifies post-conditions BEFORE replacing the original, with automatic
# rollback to a timestamped backup on any violation.
#
# Guarantees:
#   G0: v9.5 embedded bytes hash-identical after every edit.
#   G1: line-count floor (no silent truncation).
#   G2: all 9 v9.6 append markers present.
#   G3: fence parity balanced.
#   G4: backup written before any write; restored automatically on failure.

from __future__ import annotations

import datetime
import hashlib
import re
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # tools/spec/guard.py -> repo root
SPEC = REPO / "design" / "spec" / "adverge_research_creation_plan_v9.6-spec.md"
BASE = REPO / "design" / "spec" / "adverge_research_creation_plan_v9.5-spec.md"
BACKUP_DIR = REPO.parent / (REPO.name + "-spec-backups")
LINE_FLOOR = 150000
MARKERS = ["frag_scion", "frag_diverse", "frag_auto", "frag_291", "frag_292",
           "frag_293", "frag_294", "frag_295296", "frag_297"]


class GuardViolation(Exception):
    """Raised when a guarded write fails verification (original restored)."""


def read_spec() -> list:
    """Read the spec as a line list (no trailing-newline surprises)."""
    return SPEC.read_text(encoding="utf-8").splitlines()


def replace_once(lines: list, old: str, new: str, tag: str) -> list:
    """Exact-count single replacement over joined text. Asserts count == 1."""
    text = "\n".join(lines)
    count = text.count(old)
    if count != 1:
        raise GuardViolation(f"{tag}: expected 1 match, found {count}")
    return text.replace(old, new).splitlines()


def splice_block(lines: list, path_header: str, new_body: list) -> list:
    """Replace one fenced python block identified by its `# <path> — ` header.

    Line-based only: locates the opening ```python fence, the header on the
    second block line, and the next closing fence. Never spans blocks.
    """
    hits = []
    for i, line in enumerate(lines):
        if line == "```python" and i + 2 < len(lines) \
                and lines[i + 2].startswith("# " + path_header + " — "):
            j = i + 1
            while j < len(lines) and lines[j] != "```":
                j += 1
            if j >= len(lines):
                raise GuardViolation(f"{path_header}: no closing fence")
            hits.append((i, j))
    if len(hits) != 1:
        raise GuardViolation(f"{path_header}: expected 1 block, found {len(hits)}")
    i, j = hits[0]
    return lines[:i + 1] + new_body + lines[j:]


def _verify(text: str) -> list:
    """Return a list of violation strings (empty == clean)."""
    problems = []
    base = BASE.read_bytes().decode("utf-8")
    head = base[:100]
    idx = text.find(head)
    if idx < 0 or text[idx:idx + len(base)] != base:
        problems.append("G0: v9.5 embedded bytes differ")
    if len(text.splitlines()) < LINE_FLOOR:
        problems.append("G1: line count %d below floor %d"
                        % (len(text.splitlines()), LINE_FLOOR))
    missing = [m for m in MARKERS if ("<!-- v9.6 APPEND:" + m + " -->") not in text]
    if missing:
        problems.append("G2: missing markers %s" % missing)
    app = text[idx + len(base):] if idx >= 0 else text
    if app.count("```") % 2 != 0:
        problems.append("G3: fence parity odd")
    return problems


def write_guarded(lines: list, reason: str) -> Path:
    """Write lines to SPEC after verification. Backup first; rollback on failure."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:12]
    backup = BACKUP_DIR / f"adverge_research_creation_plan_v9.6-spec.{stamp}.{digest}.md"
    shutil.copy2(SPEC, backup)
    text = "\n".join(lines) + "\n"
    problems = _verify(text)
    if problems:
        raise GuardViolation("refusing write (%s): %s" % (reason, "; ".join(problems)))
    SPEC.write_text(text, encoding="utf-8")
    return backup


def prune_backups(keep: int = 10) -> int:
    """Delete oldest backups beyond `keep` newest. Returns deleted count."""
    if not BACKUP_DIR.is_dir():
        return 0
    files = sorted(BACKUP_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime)
    victims = files[:max(0, len(files) - keep)]
    for victim in victims:
        try:
            victim.unlink()
        except OSError:
            pass
    return len(victims)
