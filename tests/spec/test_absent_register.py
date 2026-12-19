#!/usr/bin/env python3
"""PART 343 — the absent-file register, checked against the tree.

Three claims, each one a way the register could quietly stop being true:

  T343-01  its rows are exactly the files the audit finds missing
  T343-02  no module of this build imports a carried-not-landed path
  T343-03  every row has its **Build status:** marker under the section heading
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT / "scripts/spec"))

import audit_complete_copies as audit  # noqa: E402

SPEC = audit.SPEC
BUILD_DIRS = ("adverge", "gui", "peerforge", "native-gui", "tests", "scripts")


def register_rows():
    text = SPEC.read_text(encoding="utf-8")
    block = text.split("## 343.2 The register", 1)[1].split("## 343.3", 1)[0]
    rows = []
    for line in block.splitlines():
        match = re.match(r"^\|\s*(\d+)\s*\|\s*`([^`]+)`\s*\|\s*§([^\s|]+)\s*\|\s*(\d+)\s*\|"
                         r"\s*(\d+) lines\s*\|\s*(.+?)\s*\|\s*$", line)
        if match:
            rows.append({"n": int(match.group(1)), "file": match.group(2),
                         "section": match.group(3), "part": int(match.group(4)),
                         "fence": int(match.group(5)), "status": match.group(6)})
    return rows


def missing_files():
    """Files the audit finds absent.

    PART 343.2 rows are declared-not-built sources: the audit reports them as
    ``declared-not-built`` (they are listed in the declared-not-built register
    that ships beside the spec) or as ``file missing`` when a declared copy has
    no on-disk file.  Both mean "not in the tree"; drift is a separate status
    and must never satisfy this check.
    """
    return {row[2][0] for row in audit.scan()
            if row[3] in ("file missing", "declared-not-built")}


def test_t343_01_register_equals_audit():
    rows = register_rows()
    listed = {row["file"] for row in rows}
    found = missing_files()
    assert len(rows) == 16, "the register should hold 16 rows, holds %d" % len(rows)
    assert listed == found, (
        "register and audit disagree. only in register: %s; only in audit: %s"
        % (sorted(listed - found), sorted(found - listed)))


def test_t343_02_no_module_imports_a_carried_not_landed_file():
    carried = [row["file"] for row in register_rows()
               if row["status"].startswith("carried, not landed") and row["file"].endswith(".py")]
    assert carried, "no carried-not-landed python rows to check"
    offenders = []
    for path in ROOT.rglob("*.py"):
        if "__pycache__" in path.parts or path.relative_to(ROOT).parts[0] not in BUILD_DIRS:
            continue
        if str(path.relative_to(ROOT)) in carried:
            continue
        body = path.read_text(encoding="utf-8", errors="replace")
        for rel in carried:
            module = rel[:-3].replace("/", ".")
            if re.search(r"^\s*(?:from|import)\s+%s\b" % re.escape(module), body, re.M):
                offenders.append((str(path.relative_to(ROOT)), module))
    assert not offenders, "modules import a carried-not-landed file: %s" % offenders


def test_t343_03_every_row_has_its_marker():
    lines = SPEC.read_text(encoding="utf-8").split("\n")
    missing = []
    for row in register_rows():
        name = row["file"]
        marker = "§343.2 row %d." % row["n"]
        hits = [n for n, line in enumerate(lines)
                if line.startswith("**Build status:**") and marker in line]
        if not hits:
            missing.append((name, marker))
    assert not missing, "rows without a Build status marker: %s" % missing
