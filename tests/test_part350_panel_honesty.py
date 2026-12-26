"""PART 350 §350.3: an absent compounding count is a dash, never a zero.

The panel harness in `design/specs/audits/part350_refimpl/` loads the real
`gui/frontend/research-panel.js` against a DOM shim and asks its exported
reading helper seven questions. These tests run that harness and guard the
source against the two patterns that caused the defect.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
SCRIPT = CHECKOUT / "design/specs/audits/part350_refimpl/panel_honesty_test.js"
PANEL = ROOT / "gui/frontend/research-panel.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_t350_01_panel_honesty_harness_passes():
    proc = subprocess.run(["node", str(SCRIPT), str(ROOT)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "SUMMARY: 7/7" in proc.stdout


def test_t350_02_readings_do_not_default_to_zero():
    source = PANEL.read_text(encoding="utf-8")
    reading = source.split("function readingValue", 1)[1].split("function renderReadings", 1)[0]
    for banned in ("patterns || 0", "(data.regions || []).length",
                   "sessions_since_rotate || 0", '|| "blind"'):
        assert banned not in reading, banned


def test_t350_03_missing_record_count_is_a_dash():
    source = PANEL.read_text(encoding="utf-8")
    assert '"\\u2014" : state.records' in source
    assert "? 0 : state.records" not in source


def test_t350_04_the_reading_helper_is_exported_for_the_harness():
    source = PANEL.read_text(encoding="utf-8")
    assert "readingValue: readingValue" in source


def test_t350_05_the_three_facts_are_rendered_with_states():
    body = PANEL.read_text(encoding="utf-8")
    assert "renderFacts" in body and "state.facts" in body
    assert "point_only" in body          # a dash, not an interval it cannot support
    assert "not_measured" in body        # a skipped measurement is a sentence
    for key in ("research.facts.title", "research.facts.target",
                "research.facts.microarch", "research.facts.column.ci"):
        assert key in (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")


def test_t350_06_the_facts_route_is_the_endpoint_the_panel_needs():
    """The route is built and verified 200; the panel's fetch of it is the one link
    still missing, so this guards the endpoint rather than claiming the wiring."""
    main = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    assert '"/api/v3/research/facts"' in main
    assert "def h_research_facts" in main
    assert "not_measured" in main and "unreadable" in main


def test_t350_07_the_panel_fetches_the_facts_route_once_per_mount():
    body = PANEL.read_text(encoding="utf-8")
    assert 'global.fetch("/api/v3/research/facts"' in body
    assert "__pfFactsPending" in body      # a re-render does not stampede the route
    assert "loadFacts(body, root)" in body  # called from render, after the sync paint
    assert "reply.payload.facts" in body    # reads the envelope, not a guess


def test_t350_08_a_reply_without_facts_leaves_the_panel_alone():
    body = PANEL.read_text(encoding="utf-8")
    start = body.index("function loadFacts(")
    end = body.index("function render(", start)
    block = body[start:end]
    assert "if (!facts) { return; }" in block
    assert ".catch(" in block               # a failed route cannot throw into render
