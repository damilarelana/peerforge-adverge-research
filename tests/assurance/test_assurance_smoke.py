"""Real-world smoke test, skipped unless a Lean tree is provided.

Set ``ASSURANCE_LEAN_TREE`` to the root of an extracted Lean project (for
example a Mathlib checkout) to scan it.  The path is never hardcoded; without
the environment variable the test is skipped so the normal suite stays fast
and hermetic.  This test only reads the tree.
"""

from __future__ import annotations

import os

import pytest

from adverge.assurance import proof_manifest

LEAN_TREE = os.environ.get("ASSURANCE_LEAN_TREE")

pytestmark = pytest.mark.skipif(
    not LEAN_TREE,
    reason="ASSURANCE_LEAN_TREE is not set; real-world Lean smoke test skipped")


def test_real_lean_tree_has_no_sorry_or_axiom():
    assert LEAN_TREE
    assert os.path.isdir(LEAN_TREE), "ASSURANCE_LEAN_TREE is not a directory"
    report = proof_manifest.scan(LEAN_TREE)
    assert report["files"] > 0
    assert report["artifact_sha256"]
    tokens = [finding["token"] for finding in report["findings"]]
    assert "sorry" not in tokens, report["findings"][:10]
    assert "axiom" not in tokens, report["findings"][:10]
    # The scan is a source-level check only; this assertion is deliberately
    # not "the artifact is correct".
    assert report["verdict"] == "clean"


def test_real_lean_tree_has_readable_sources():
    assert LEAN_TREE
    report = proof_manifest.scan(LEAN_TREE)
    assert report["files"] >= 1
    assert report["loc"] >= report["files"]
