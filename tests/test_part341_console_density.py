#!/usr/bin/env python3
"""PART 341 gates: the console's density pass, checked inside the suite.

Two things are worth a test rather than a note in the document:

  1. every console file the specification carries complete is byte-identical to
     the shipped file (INV-5840). This is the check that was missing when two
     copies of `shell.js` had drifted 273 lines apart;
  2. the row builder and the card splitter behave as the browser measured them.
     Those are JavaScript, so the checks run the node harnesses this Part ships.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
SPEC = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"

COMPLETE = {
    # the console
    "gui/frontend/hub.js": ("### 316.2.3 Complete module `gui/frontend/hub.js`", "javascript"),
    "gui/frontend/density.css": ("### 316.4.4 Complete stylesheet `gui/frontend/density.css`", "css"),
    "gui/frontend/shell.js": ("### 323.6.1 The shell, complete", "javascript"),
    "gui/frontend/panels.js": ("## 341.3 Complete module `gui/frontend/panels.js`", "javascript"),
    "gui/frontend/style.css": ("## 341.4 Complete stylesheet `gui/frontend/style.css`", "css"),
    "gui/frontend/theme.css": ("### 341.4.1 Complete stylesheet `gui/frontend/theme.css`", "css"),
    # the CLI and the native window (PART 342)
    "adverge/integrity/heterogeneous_reviewer.py":
        ("### 280.5.3 Full implementation — `adverge/integrity/heterogeneous_reviewer.py`", "python"),
    "adverge/retrieval/cli.py": ("## 339.23 CLI", "python"),
    "adverge/references/cli.py": ("### 342.2.1 Complete module `adverge/references/cli.py`", "python"),
    "native-gui/native_shell.py": ("**File:** `native-gui/native_shell.py`", "python"),
    # complete copies the document had let fall behind the tree (PART 342.10)
    "gui/frontend/rail-tiers.js": ("### 316.3.3 Complete module `gui/frontend/rail-tiers.js`", "javascript"),
    "adverge/references/curated.py": ("### 316.6.3 Complete module `adverge/references/curated.py`", "python"),
    "gui/frontend/boot.js": ("### 316.7.7 Complete module `gui/frontend/boot.js`", "javascript"),
    "gui/frontend/sources-workspace.js":
        ("### 323.1.3 Complete module `gui/frontend/sources-workspace.js`", "javascript"),
    "gui/frontend/settings-map.js": ("### 323.7.2 Complete module `gui/frontend/settings-map.js`", "javascript"),
    "gui/frontend/settings-page.js": ("### 323.7.3 Complete module `gui/frontend/settings-page.js`", "javascript"),
    "gui/backend/providers_routes.py": ("## 324.2 Complete module `gui/backend/providers_routes.py`", "python"),
    # the page itself (§316.7.8)
    "gui/frontend/index.html": ("### 316.7.8 Complete page `gui/frontend/index.html`", "html"),
    # the localisation pass (PART 345)
    "gui/frontend/research-panel.js":
        ("### 351.4 Complete copy `gui/frontend/research-panel.js`", "javascript"),
    "gui/frontend/research-workbench.js":
        ("## 373.24 Complete copy `gui/frontend/research-workbench.js`", "javascript"),
    "gui/frontend/i18n.js": ("## 345.4 Complete module `gui/frontend/i18n.js`", "javascript"),
    "gui/frontend/v96-statusbar.js": ("## 345.5 Complete module `gui/frontend/v96-statusbar.js`", "javascript"),
    "gui/frontend/nav.js": ("### 313.4.3 Complete navigation module", "javascript"),
    "gui/backend/references_routes.py":
        ("### 316.7.3 Complete route module `gui/backend/references_routes.py`", "python"),
    # the checks and the tools (§346.10)
    "tests/test_part292_autoenv.py": ("### 346.10.1 Complete copy `tests/test_part292_autoenv.py`", "python"),
    "tests/test_part294_295_sync_cleanup.py": ("### 346.10.2 Complete copy `tests/test_part294_295_sync_cleanup.py`", "python"),
    "tests/test_part344_metrics.py": ("### 346.10.3 Complete copy `tests/test_part344_metrics.py`", "python"),
    "tests/test_part345_locale.py": ("### 346.10.4 Complete copy `tests/test_part345_locale.py`", "python"),
    "tests/test_part346_docs.py": ("### 346.10.5 Complete copy `tests/test_part346_docs.py`", "python"),
    "tests/spec/test_absent_register.py": ("### 346.10.6 Complete copy `tests/spec/test_absent_register.py`", "python"),
    "tests/spec/test_complete_copies.py": ("### 346.10.7 Complete copy `tests/spec/test_complete_copies.py`", "python"),
    "scripts/spec/audit_complete_copies.py": ("### 346.10.8 Complete copy `scripts/spec/audit_complete_copies.py`", "python"),
    "design/specs/audits/conformance_v99.py": ("### 346.10.9 Complete copy `design/specs/audits/conformance_v99.py`", "python"),
    "design/specs/audits/spec_lint_v992.py":
        ("### 346.10.10 Complete copy `design/specs/audits/spec_lint_v992.py`", "python"),
    # PART 349's own modules, harness and checks
    "adverge/retrieval/eval_rigor.py":
        ("### 349.12 Complete copy `adverge/retrieval/eval_rigor.py`", "python"),
    "adverge/retrieval/microarch_probe.py":
        ("### 349.12 Complete copy `adverge/retrieval/microarch_probe.py`", "python"),
    "design/specs/audits/research_eval_harness.py":
        ("### 349.12 Complete copy `design/specs/audits/research_eval_harness.py`", "python"),
    "tests/test_part349_eval_rigor.py":
        ("### 349.12 Complete copy `tests/test_part349_eval_rigor.py`", "python"),
    "design/specs/audits/microarch_report.py":
        ("### 349.12 Complete copy `design/specs/audits/microarch_report.py`", "python"),
    "tests/test_part349_microarch.py":
        ("### 349.12 Complete copy `tests/test_part349_microarch.py`", "python"),
    # PART 348's own tools and harness
    "design/specs/audits/part348_refimpl/workbench_test.js":
        ("### 348.6 Complete copy `design/specs/audits/part348_refimpl/workbench_test.js`", "javascript"),
    "tests/test_part348_workbench.py":
        ("### 348.6 Complete copy `tests/test_part348_workbench.py`", "python"),
    # PART 347's own tools and harness
    "scripts/spec/resync_complete.py":
        ("### 347.6 Complete copy `scripts/spec/resync_complete.py`", "python"),
    "design/specs/audits/part347_refimpl/inspector_test.js":
        ("### 347.6 Complete copy `design/specs/audits/part347_refimpl/inspector_test.js`", "javascript"),
    "tests/test_part347_inspector.py":
        ("### 347.6 Complete copy `tests/test_part347_inspector.py`", "python"),
    # the documents (PART 346)
    "README.md": ("## 346.4.1 Complete document `README.md`", "markdown"),
    "docs/ARCHITECTURE.md": ("## 346.4.2 Complete document `docs/ARCHITECTURE.md`", "markdown"),
    "docs/observability.md": ("## 346.4.3 Complete document `docs/observability.md`", "markdown"),
    "docs/i18n_sync.md": ("## 346.4.4 Complete document `docs/i18n_sync.md`", "markdown"),
    "docs/architecture_v96.md":
        ("## 346.4.5 Complete document `docs/architecture_v96.md`", "markdown"),
    # the harvest ledger parameter (§292 amendment)
    "adverge/core/skill_harvester.py":
        ("**New leaf module** `adverge/core/skill_harvester.py`", "python"),
    # the Observatory's recorder (PART 344)
    "gui/backend/metrics.py": ("## 344.2 Complete module `gui/backend/metrics.py`", "python"),
    "gui/backend/main.py": ("## 344.4 Complete module `gui/backend/main.py`", "python"),
    # PART 366: ask and run
    "gui/backend/ask_routes.py":
        ("#### 366.9.1 Complete route module `gui/backend/ask_routes.py`", "python"),
    "gui/frontend/ask-composer.js":
        ("#### 366.9.2 Complete module `gui/frontend/ask-composer.js`", "javascript"),
    # the checks the two Parts ship
    "design/specs/audits/part341_refimpl/console_density_test.js":
        ("### 341.6.1 The density harness, complete", "javascript"),
    "design/specs/audits/part340_refimpl/panel_dom_test.js":
        ("### 341.6.2 The panel harness, complete", "javascript"),
    "tests/test_part341_console_density.py":
        ("### 341.6.3 The python gate, complete", "python"),
    "tests/test_part342_cli_surfaces.py":
        ("### 342.6.1 The checks, complete", "python"),
    # PART 356's own modules, harnesses and checks
    "gui/frontend/integrity-panel.js":
        ("### 356.5.1 Complete module `gui/frontend/integrity-panel.js`", "javascript"),
    "gui/frontend/architecture-panel.js":
        ("### 356.5.2 Complete module `gui/frontend/architecture-panel.js`", "javascript"),
    "design/specs/audits/part356_refimpl/closure_test.js":
        ("### 356.7.3 Complete copy `design/specs/audits/part356_refimpl/closure_test.js`",
         "javascript"),
    "design/specs/audits/part356_refimpl/registry_test.js":
        ("### 356.7.4 Complete copy `design/specs/audits/part356_refimpl/registry_test.js`",
         "javascript"),
    "tests/test_part356_closure.py":
        ("### 356.7.5 Complete copy `tests/test_part356_closure.py`", "python"),
    # the hook the research path enters through (PART 356 §356.8)
    "adverge/retrieval/pipeline_hook.py":
        ("### 356.8.4 Complete module `adverge/retrieval/pipeline_hook.py`", "python"),
    # the tree's only compaction function (PART 356 §356.6.4)
    "adverge/core/context_offload.py":
        ("### 356.6.4 Complete module `adverge/core/context_offload.py`", "python"),
    # the two retrieval modules this Part corrected (PART 356 §356.2.2, §356.9.2)
    "adverge/retrieval/merge.py":
        ("### 356.2.2 Complete module `adverge/retrieval/merge.py`", "python"),
    "adverge/retrieval/adapters.py":
        ("### 356.9.2 Complete module `adverge/retrieval/adapters.py`", "python"),
    # the check whose ratchet this Part closed (§356.7.6)
    "tests/test_part352_authority.py":
        ("### 356.7.6 Complete copy `tests/test_part352_authority.py`", "python"),
    # PART 358's own modules, harness and checks (§358.12..§358.16)
    "gui/backend/vitals.py":
        ("## 358.12 Complete module `gui/backend/vitals.py`", "python"),
    "gui/frontend/vitals.js":
        ("## 358.13 Complete module `gui/frontend/vitals.js`", "javascript"),
    "gui/frontend/trace-panel.js":
        ("## 358.14 Complete module `gui/frontend/trace-panel.js`", "javascript"),
    "design/specs/audits/part358_refimpl/render_test.js":
        ("## 358.15 Complete copy `design/specs/audits/part358_refimpl/render_test.js`",
         "javascript"),
    "tests/test_part358_vitals.py":
        ("## 358.16 Complete copy `tests/test_part358_vitals.py`", "python"),
    # PART 358 §358.30: the design system document
    "docs/design_system.md":
        ("## 358.30 Complete document `docs/design_system.md`", "markdown"),
    # PART 358 §358.24: the identity + origin pass and the sweep device
    "scripts/qa/console_sweep.py":
        ("## 358.24 Complete copies the §358.20 closures ship", "python"),
    "peerforge/cli.py":
        ("## 358.24.2 Complete copy `peerforge/cli.py`", "python"),
    "native-gui/window/src/main.rs":
        ("## 358.24.3 Complete copy `native-gui/window/src/main.rs`", "rust"),
    "native-gui/src-tauri/src/lib.rs":
        ("## 358.24.4 Complete copy `native-gui/src-tauri/src/lib.rs`", "rust"),
}


# Keys under these names live at the four-root checkout, not in the application
# tree. Everything else (adverge/, gui/, docs/, scripts/, tests/, native-gui/)
# lives under `development/code`.
_CHECKOUT_KEYS = ("design/", "releases/", "ci/", ".github/", "README.md", "agents.yaml",
                  "agents.example.yaml", "install.sh", ".pre-commit-hooks.yaml")


def _fs(rel: str) -> Path:
    """Map a COMPLETE key to its place on disk, by which root owns it."""
    base = CHECKOUT if rel.startswith(_CHECKOUT_KEYS) else ROOT
    return base / rel


def _fence_body(lines, heading, lang):
    """The block a heading carries, honouring a four-backtick wrapper.

    A code file is carried inside ```<lang>. A document is carried inside
    ````markdown, because a markdown file contains fenced blocks of its own and
    a three-backtick wrapper would end at the first of them.
    """
    try:
        start = next(n for n, line in enumerate(lines) if line.startswith(heading))
    except StopIteration:  # pragma: no cover - a missing heading is the failure
        raise AssertionError("heading not found: %s" % heading)
    opener, marker = None, None
    # The block must belong to this heading: a prose intro of a few paragraphs is
    # normal, another heading before the fence means the fence is not this
    # section's and searching past it is how a copy gets attributed to a heading
    # that only mentions the file.
    for n in range(start, min(start + 40, len(lines))):
        if n > start and lines[n].startswith("## "):
            break
        if lines[n].startswith("````" + lang):
            opener, marker = n, "````"
            break
        if lines[n].startswith("```" + lang):
            opener, marker = n, "```"
            break
    if opener is None:
        raise AssertionError("no ```%s fence after %s" % (lang, heading))
    try:
        closer = next(n for n in range(opener + 1, len(lines))
                      if lines[n].startswith(marker))
    except StopIteration:  # pragma: no cover
        raise AssertionError("fence opened at %d never closes" % (opener + 1))
    return "\n".join(lines[opener + 1:closer]).rstrip("\n")


@pytest.mark.parametrize("rel", sorted(COMPLETE))
def test_t341_09_complete_copy_is_the_shipped_file(rel):
    heading, lang = COMPLETE[rel]
    lines = SPEC.read_text(encoding="utf-8").split("\n")
    carried = _fence_body(lines, heading, lang)
    shipped = _fs(rel).read_text(encoding="utf-8").rstrip("\n")
    assert carried == shipped, (
        "%s in the specification differs from the file it claims to be; "
        "the copy is %d lines, the file is %d" %
        (rel, len(carried.split("\n")), len(shipped.split("\n"))))


def test_t341_09_single_copy_of_each_complete_file():
    text = SPEC.read_text(encoding="utf-8")
    for rel in COMPLETE:
        name = re.escape(rel)
        headings = re.findall(r"^#{2,4} .*Complete (?:module|stylesheet) `%s`.*$" % name,
                              text, re.M)
        assert len(headings) <= 1, "two complete copies of %s: %s" % (rel, headings)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_t341_10_density_harness():
    script = CHECKOUT / "design/specs/audits/part341_refimpl/console_density_test.js"
    run = subprocess.run(["node", str(script), str(ROOT)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    summary = [line for line in run.stdout.splitlines() if line.startswith("SUMMARY")]
    assert summary == ["SUMMARY: 8/8"], summary


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_t341_11_research_panel_harness():
    script = CHECKOUT / "design/specs/audits/part340_refimpl/panel_dom_test.js"
    run = subprocess.run(["node", str(script), str(ROOT)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "SUMMARY: 12/12" in run.stdout
