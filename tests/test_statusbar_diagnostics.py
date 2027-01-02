"""Operator diagnostics sit behind one disclosure in the status strip."""
from pathlib import Path

from adverge.paths import app_root

ROOT = app_root()
JS = ROOT / "gui" / "frontend" / "v96-statusbar.js"
CSS = ROOT / "gui" / "frontend" / "theme.css"


def test_badges_are_created_inside_the_disclosure():
    js = JS.read_text(encoding="utf-8")
    assert "function diagHost()" in js
    assert 'document.createElement("details")' in js
    assert 'id = "pf-status-diag"' in js
    # Every diagnostic badge is attached to the disclosure, never the strip.
    assert "diagHost().appendChild(el)" in js
    assert "bar().appendChild(el)" not in js


def test_the_disclosure_is_styled_and_does_not_break_the_one_line_strip():
    css = CSS.read_text(encoding="utf-8")
    assert ".pf-statusbar > .pf-status-diag" in css
    assert ".pf-status-diag > summary" in css
    assert ".pf-status-diag[open]" in css
    # The strip itself keeps its measured no-wrap contract.
    statusbar = css[css.index(".pf-statusbar {"):]
    statusbar = statusbar[:statusbar.index("}")]
    assert "flex-wrap: nowrap" in statusbar
    assert "overflow-x: auto" in statusbar
