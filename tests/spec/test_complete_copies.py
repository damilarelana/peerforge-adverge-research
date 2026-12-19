#!/usr/bin/env python3
"""The document-wide copy audit, enforced in the suite.

`scripts/spec/audit_complete_copies.py` walks every heading that claims a
complete copy and compares the fence under it with the file it names. This test
fails when any of them has drifted — the failure mode that let nine copies fall
behind the tree without a single test noticing.

Files the document names but the tree does not have are reported, not failed:
which of the 17 from Parts 151-256 this build still wants is a scope decision,
and a test that failed on them would fail on a decision nobody has made. The
count is asserted instead, so the number cannot grow silently.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT / "scripts/spec"))

import audit_complete_copies as audit  # noqa: E402


def test_complete_copies_have_not_drifted():
    tally = audit.counts(audit.scan())
    assert tally.get("DRIFTED", 0) == 0, (
        "a complete copy no longer matches the file it claims to be; run "
        "scripts/spec/audit_complete_copies.py to see which")
    assert tally.get("identical", 0) >= 20, tally


def test_missing_files_did_not_grow():
    tally = audit.counts(audit.scan())
    # 17 headings from Parts 151-256 name files this POC never had; they are
    # reported in §342.10 rather than deleted. This guard keeps the number from
    # growing while that decision is open.
    assert tally.get("file missing", 0) <= 17, tally


def test_the_audit_script_runs():
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/spec/audit_complete_copies.py")],
                          capture_output=True, text=True)
    assert "headings claiming a complete copy" in proc.stdout
    assert "DRIFTED" not in proc.stdout
