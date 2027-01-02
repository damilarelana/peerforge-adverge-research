"""Gate for PART 424: the shelf-health surface is rendered and wired.

The duplicate report and the trash were service calls with no console surface;
PART 424 renders them under the shelf. The behaviour is JavaScript, so the gate
runs the Node harness; the static half asserts the section is part of `render()`
and that the surface calls the two PART 422 routes rather than a second store.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
SCRIPT = CHECKOUT / "design" / "specs" / "audits" / "part424_refimpl" / "sources_identity_test.js"
SOURCE = CHECKOUT / "development" / "code" / "gui" / "frontend" / "sources-workspace.js"


def test_the_section_is_part_of_the_render():
    text = SOURCE.read_text(encoding="utf-8")
    assert "SourcesWorkspace.prototype.renderIdentity" in text
    assert "this.renderIdentity();" in text
    assert '"/api/v3/references/duplicates"' in text
    assert '"/api/v3/references/trash"' in text
    # The panel renders the server's groups; it does not recompute identity.
    assert "identity.canonical_url" not in text
    assert "sha256" not in text


def _run_harness(tmp_path):
    """Run the spec-fenced refimpl against a root that exposes both trees.

    The fixture predates the four-root split: it resolves
    `../../../../gui/...` from `__dirname` and `../part323_refimpl/dom_stub.js`
    beside itself, so it needs one root holding both the application tree and
    the design tree. Editing it would be a spec-fenced change (OPEN_GAPS §113
    rule 7), so it runs from a scratch directory: a copy of itself (a symlink
    would make node resolve `__dirname` back to the real tree), the sibling
    refimpl linked beside it, and the application root linked as `gui`.
    """
    import shutil

    here = SCRIPT.parent
    scratch = Path(tmp_path) / "root"
    target = scratch / "design" / "specs" / "audits" / SCRIPT.parent.name
    target.mkdir(parents=True)
    shutil.copy2(SCRIPT, target / SCRIPT.name)
    (target.parent / "part323_refimpl").symlink_to(here.parent / "part323_refimpl")
    for entry in ROOT.iterdir():
        if entry.name == "design":
            continue
        try:
            (scratch / entry.name).symlink_to(entry)
        except OSError:
            continue
    return subprocess.run(["node", str(target / SCRIPT.name)],
                          capture_output=True, text=True, timeout=120)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_shelf_health_surface_passes_its_harness(tmp_path):
    run = _run_harness(tmp_path)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "SUMMARY: 33/33" in run.stdout, run.stdout
