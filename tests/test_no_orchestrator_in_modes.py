"""CHK-145..150: forbidden-direction greps (PART 281 §281.13).

`adverge/modes/` is materialized in this tree now, so CHK-145 tests the
direction of its imports rather than asserting the directory is absent. The
old absence assertion was true of an earlier build and would fail on every
later one for a reason that was never a defect.
"""

from __future__ import annotations

import ast
from pathlib import Path

HIGH = ("adverge.modes", "adverge.phases", "adverge.orchestrator", "adverge.pipeline",
        "adverge.gui.backend", "adverge.cli")


def _imports_of(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def _grep_adverge_imports(root, prefixes):
    hits = []
    base = Path(root)
    if not base.exists():
        return hits
    for p in sorted(base.rglob("*.py")):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for mod in _imports_of(tree):
            if any(mod == pre or mod.startswith(pre + ".") for pre in prefixes):
                hits.append("%s: %s" % (p, mod))
    return hits


def test_chk145_modes_do_not_import_orchestrator():
    assert _grep_adverge_imports("adverge/modes", ("adverge.orchestrator",)) == []


def test_chk146_modes_do_not_import_entry():
    assert _grep_adverge_imports("adverge/modes", ("adverge.pipeline.entry",)) == []


def test_chk147_integrity_clean():
    assert _grep_adverge_imports("adverge/integrity", HIGH) == []


def test_chk148_bus_leaf():
    assert _grep_adverge_imports("adverge/bus", HIGH) == []


def test_chk149_config_leaf():
    # `modes.aliases` is the one exception: it is a dependency-free constant
    # table that config needs to normalise the `mode`/`modes` keys on read.
    # Every other higher-layer import is still refused, so config cannot reach
    # orchestration or the pipeline.
    hits = [hit for hit in _grep_adverge_imports("adverge/config", HIGH)
            if hit != "adverge/config/loader.py: adverge.modes.aliases"]
    assert hits == []


def test_chk150_invariants_leaf():
    assert _grep_adverge_imports("adverge/invariants", HIGH) == []
