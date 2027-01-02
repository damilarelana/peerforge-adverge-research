#!/usr/bin/env python3
"""O3 gate: the live specification may not name the retired `design/spec/` tree.

`design/spec/` was renamed to `design/specs/` (PART 361 §361.3). The live v9.10
spec nevertheless carried 31 references to the old tree. Every one of them was
inside a complete-copy fence, so hand-editing the document would have broken
INV-5840's byte-identity gate; the fix landed in the shipped source files whose
run-command/report paths were the stale claims, and `scripts/spec/resync_complete.py`
carried them into the document.

Four mentions are genuine history and must stay — they are the allowlist below:

  * the two normalisers that map a pre-rename heading back to the renamed tree
    (`scripts/spec/audit_complete_copies.py`, `tests/test_part356_closure.py`).
    They must keep reading the old prefix, which is exactly what they record;
  * the audit script's docstring sentence that says why the old prefix survives;
  * the note about the historical v9.0 CI path that no longer exists.

The second test keeps the allowlist from rotting: an allowlisted sentence that
disappears fails too, so the list cannot become a blanket exemption added to when
a stale path needs an escape hatch.

Run: python3 -m pytest -q tests/test_spec_live_paths.py
"""
from __future__ import annotations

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

#: Documented historical mentions, as literal line fragments (not regexes): the
#: point is that these exact sentences are the only survivors.
HISTORICAL = (
    # scripts/spec/audit_complete_copies.py — the docstring recording the rename
    "Headings from Parts 316-358 name ``design/spec/…``; the tree was renamed to",
    # scripts/spec/audit_complete_copies.py — old heading -> renamed tree
    'name.replace("design/spec/", "design/specs/", 1)',
    # tests/test_part356_closure.py — the same normalisation for the register
    'rel.replace("design/spec/", "design/specs/", 1)',
    # design/specs/audits/conformance_v99.py — a pre-rename v9.0 CI path
    "`design/spec/adverge_research_creation_plan_v9.0-spec.md`",
)


def _old_tree_lines(text: str):
    return [(n, line) for n, line in enumerate(text.splitlines(), 1)
            if "design/spec/" in line]


def test_the_live_spec_has_no_live_design_spec_path():
    """No line may name `design/spec/` unless it is one of the historical four."""
    text = LIVE.read_text(encoding="utf-8")
    leftovers = []
    for lineno, line in _old_tree_lines(text):
        if any(mention in line for mention in HISTORICAL):
            continue
        leftovers.append((lineno, line.strip()[:200]))
    assert not leftovers, (
        "the live spec names the retired design/spec/ tree on %d live line(s). "
        "Fix the shipped source and run scripts/spec/resync_complete.py; do not "
        "hand-edit a complete-copy fence (INV-5840):\n%s"
        % (len(leftovers), "\n".join("L%d: %s" % row for row in leftovers)))


def test_the_allowlist_is_exactly_the_history_that_remains():
    """The allowlist cannot grow silently, and it cannot rot into a free pass."""
    remaining = [line for _, line in _old_tree_lines(LIVE.read_text(encoding="utf-8"))]
    for mention in HISTORICAL:
        assert any(mention in line for line in remaining), (
            "historical mention vanished from the spec (update the allowlist with "
            "the sentences that actually remain): %r" % mention)
    assert len(remaining) == len(HISTORICAL), (
        "expected exactly %d historical design/spec/ lines, found %d:\n%s"
        % (len(HISTORICAL), len(remaining), "\n".join(remaining)))


def test_the_archive_copy_is_byte_identical():
    """The archive is the same build record as the live spec, stale paths included."""
    assert ARCHIVE.is_file() and LIVE.is_file()
    assert ARCHIVE.read_bytes() == LIVE.read_bytes(), (
        "design/specs/archive/ is not a byte-identical copy of the live spec: "
        "copy it after the resync")
