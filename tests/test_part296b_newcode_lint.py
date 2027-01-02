"""R-13: new-code security lint (exec / innerHTML-interpolation / subprocess timeout)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
NEW_PY = [
    "adverge/core/skill_registry.py", "adverge/core/skill_harvester.py",
    "adverge/core/micro_correct.py", "adverge/core/context_offload.py",
    "adverge/core/session_branch.py", "adverge/tools/code_act.py",
    "adverge/ledger/state_manager.py", "adverge/verification/grader_validator.py",
    "adverge/observability/frontier_generator.py",
    "adverge/epistemic/grounding_filter.py", "adverge/epistemic/changesets.py",
    "adverge/architecture/invariant_gate.py", "adverge/learning/lesson_capture.py",
    "adverge/learning/coverage_injection.py", "adverge/calibration/tracker.py",
    "adverge/calibration/reporter.py", "adverge/calibration/research_bridge.py",
    "adverge/v96_wiring.py", "adverge/config/loader.py", "peerforge/cli.py",
]
NEW_JS = [
    "gui/frontend/v96-statusbar.js", "gui/frontend/branch-explorer.js",
    "gui/frontend/calibration-badge.js",
]


def test_no_exec_in_new_code():
    pat = re.compile(r"(?<![A-Za-z0-9_])exec\s*\(")
    bad = [f for f in NEW_PY if pat.search((ROOT / f).read_text(encoding="utf-8"))]
    assert bad == []


def test_no_innerhtml_interpolation_in_new_js():
    bad = []
    for f in NEW_JS:
        for i, line in enumerate((ROOT / f).read_text(encoding="utf-8").splitlines(), 1):
            if "innerHTML" in line and "${" in line:
                bad.append("%s:%d" % (f, i))
    assert bad == []


def test_subprocess_always_timeout_in_new_code():
    bad = []
    for f in NEW_PY:
        tree = ast.parse((ROOT / f).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr in ("run", "Popen", "call", "check_output"):
                keys = [k.arg for k in node.keywords]
                if "timeout" not in keys:
                    bad.append("%s:%d" % (f, node.lineno))
    assert bad == []
