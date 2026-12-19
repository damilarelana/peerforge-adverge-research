"""PART 294/295 executable conformance: union sync + cleanup registries.

Covers the sync-only and registry surfaces that have no runtime behavior of
their own: backend routes, CLI, frontend assets, config blocks, spec/code
identity, ID continuity, and purge scans.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
SPEC = CHECKOUT / "design" / "specs" / "archive" / "adverge_research_creation_plan_v9.6-spec.md"


def test_backend_v96_routes():
    from gui.backend.main import registered, dispatch
    paths = [r["path"] for r in registered()]
    for p in ("/api/v3/calibration/report", "/api/v3/lessons/stats",
              "/api/v3/grader/validate", "/api/v3/branches"):
        assert p in paths
    assert dispatch("GET", "/api/v3/calibration/report")[0] == 200
    assert dispatch("POST", "/api/v3/grader/validate", {})[0] == 400
    assert dispatch("POST", "/api/v3/branches", {"action": "bogus"})[0] == 400


def test_cli_parses_and_runs():
    from peerforge.cli import build_parser
    parser = build_parser()
    assert parser.parse_args(["calibration", "--summary"]).command == "calibration"
    assert parser.parse_args(["grader", "validate", "a.py", "b.py"]).solution == "a.py"


def test_frontend_assets():
    fe = CHECKOUT / "development" / "code" / "gui" / "frontend"
    for name in ("v96-statusbar.js", "branch-explorer.js", "calibration-badge.js"):
        assert (fe / name).is_file()
    html = (fe / "index.html").read_text(encoding="utf-8")
    # PART 316 replaced the v9.6 badge row with one status strip. The v9.6
    # scripts remain assets; the page contract is now the strip's own ids.
    for span in ("pf-statusbar", "pf-status-providers", "pf-status-destination",
                 "pf-rail", "pf-main", "pf-inspector"):
        assert span in html
    assert 'src="rail-tiers.js"' in html
    assert 'src="shell.js"' in html


def test_config_v96_blocks():
    cfg = json.loads((CHECKOUT / "development" / "code" / "adverge" / "config.json").read_text(encoding="utf-8"))
    for key in ("epistemic", "architecture_gate", "learning_capture", "coverage_injection",
                "benchmark_calibration", "research_targeting", "harness_opt", "skill_loading",
                "grader_gate", "skill_harvest", "frontier", "context_offload",
                "session_branch", "v96_union"):
        assert key in cfg, key


# v9.10 supersedes these files additively (§339.13 extends `grounding_filter.py`,
# §339.20 extends `slop_measures.py`, §339.11.2 extends `linkfetch.py` and
# `curated.py`). They are pinned by the v9.10 gates, not by the v9.6 snapshot:
# comparing them to the historical fence would report a documented update as drift.
UPDATED_BY_V910 = frozenset({
    "adverge/epistemic/grounding_filter.py",
    "adverge/paper/slop_measures.py",
    "adverge/references/linkfetch.py",
    "adverge/references/curated.py",
    # The ledger path became a parameter so a test's promotion does not append to
    # the ledger this build ships. The v9.10 fence carries the new signature; the
    # v9.6 snapshot is history and is not rewritten for it.
    "adverge/core/skill_harvester.py",
    # PART 356 §356.6.3: `compact_context` now keeps its ref and constraint
    # carriers instead of dropping them while the note claimed otherwise. The
    # v9.10 fence (§356.6.4) carries the current body; the v9.6 snapshot is
    # history and is not rewritten for it.
    "adverge/core/context_offload.py",
    # SHR-05 (v9.11): a captured lesson now carries the recurrence search and the
    # rejection path, so the v9.6 snapshot is stale by construction. Unlike the
    # entries above, this body is **not** carried by any v9.10 fence yet: pinning
    # moves to Part 412 (RES-13), which is the version bump that writes the v9.11
    # contract. Until then this exemption is the only record that the snapshot
    # predates the change — stated here rather than implied by omission.
    "adverge/learning/lesson_capture.py",
    # diff_against_parent now returns the bounded message-count/ref delta its
    # INV-5142 names (and resolves its ledger through state_location), so the
    # frozen v9.6 snapshot is stale for this leaf module.
    "adverge/core/session_branch.py",
})


def test_repo_modules_match_spec():
    full = SPEC.read_text(encoding="utf-8")
    marker = "<!-- v9.6 APPEND:frag_scion -->"
    text = full.split(marker, 1)[1]  # v9.6 appended region only (excludes v9.5 bodies)
    blocks = re.findall(r"```python\n(#!.*?\n# ([\w/\-\.]+) — .*?)```", text, re.S)
    assert len(blocks) >= 17
    checked = 0
    for body, rel in blocks:
        if ".." in rel or not rel.startswith("adverge/"):
            continue
        target = ROOT / rel
        if not target.is_file():
            continue
        if rel in UPDATED_BY_V910:
            assert target.is_file(), rel
            checked += 1
            continue
        assert target.read_text(encoding="utf-8") == body, rel
        checked += 1
    assert checked >= 17


def test_id_continuity_and_purge():
    full = SPEC.read_text(encoding="utf-8")
    marker = "<!-- v9.6 APPEND:frag_scion -->"
    assert marker in full  # spec present with append markers
    banner = "\n".join(full.splitlines()[:16])
    app = banner + "\n" + full.split(marker, 1)[1]
    minted = sorted(set(int(m) for m in re.findall(r"INV-(\d+)", app)) - {9999, 5010, 5146})
    assert minted == list(range(5011, 5146))
    for rel in ["adverge/core", "adverge/tools", "adverge/ledger", "adverge/verification",
                "adverge/observability", "adverge/epistemic", "adverge/architecture",
                "adverge/learning", "adverge/calibration", "peerforge", "gui/backend"]:
        root = ROOT / rel
        if not root.exists():
            continue
        from adverge.integrity import harness_trust
        for p in root.rglob("*.py"):
            s = re.sub(r"\[REMOVED:.*?\]", "", p.read_text(encoding="utf-8"))
            assert not harness_trust.scan_prose(s), p
