"""Every research HTML screen and shipped guide has a keyboard bypass link."""
from __future__ import annotations

import re

from adverge.paths import app_root

_ROOT = app_root()
_PAGES = [
    _ROOT / "gui" / "frontend" / "connections.html",
    _ROOT / "docs" / "user-guide" / "index.html",
    _ROOT / "docs" / "user-guide" / "index.fr.html",
    _ROOT / "docs" / "user-guide" / "reference.html",
]


def _has_skip_target(html: str) -> bool:
    match = re.search(r'<a class="pf-skip-link" href="#([^"]+)">Skip to main content</a>', html)
    if not match:
        return False
    target = match.group(1)
    return re.search(
        rf'<main[^>]*\bid="{re.escape(target)}"[^>]*tabindex="-1"',
        html,
    ) is not None


def test_pages_have_a_skip_link_targeting_a_focusable_main():
    for page in _PAGES:
        assert _has_skip_target(page.read_text(encoding="utf-8")), page


def test_shared_skip_link_style_is_present():
    css = (_ROOT / "gui" / "frontend" / "style.css").read_text(encoding="utf-8")
    assert ".pf-skip-link" in css
    assert ".pf-skip-link:focus" in css


def test_workbench_tabs_expose_tablist_tabpanel_and_arrow_keys():
    js = (_ROOT / "gui" / "frontend" / "research-workbench.js").read_text(encoding="utf-8")
    assert 'tabs.setAttribute("role", "tablist")' in js
    assert 'button.setAttribute("role", "tab")' in js
    assert 'button.setAttribute("aria-controls", "pf-workbench-reading")' in js
    assert 'reading.setAttribute("role", "tabpanel")' in js
    assert 'tabs.addEventListener("keydown"' in js
    for key in ("ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown", "Home", "End"):
        assert key in js, key
    assert 'button.setAttribute("tabindex", active ? "0" : "-1")' in js


def test_model_tick_checkboxes_have_accessible_names():
    js = (_ROOT / "gui" / "frontend" / "settings-page.js").read_text(encoding="utf-8")
    assert 'tickBox.setAttribute("aria-label", "Include " + id' in js
    assert 'save.setAttribute("aria-label", "Save route for " + harness)' in js
    assert 'unbind.setAttribute("aria-label", "Unbind " + harness)' in js


def test_settings_dynamic_controls_have_accessible_names():
    js = (_ROOT / "gui" / "frontend" / "settings-page.js").read_text(encoding="utf-8")
    assert 'picker.setAttribute("aria-label", "Model for " + row.engine)' in js
    assert 'useBtn.setAttribute("aria-label", "Use " + row.engine + " for the workflow")' in js
    assert 'bind.setAttribute("aria-label", "Bind " + (record.id || "this record"))' in js
    assert 'filter.setAttribute("aria-label", "Filter provider models")' in js
    assert 'search.setAttribute("aria-label", "Filter settings by key or label")' in js


def test_research_depth_select_has_accessible_name():
    js = (_ROOT / "gui" / "frontend" / "research-panel.js").read_text(encoding="utf-8")
    assert 'select.setAttribute("aria-label", t("research.facts.depth"))' in js


def test_dynamic_research_controls_have_accessible_names():
    matrix = (_ROOT / "gui" / "frontend" / "matrix-editor.js").read_text(encoding="utf-8")
    workbench = (_ROOT / "gui" / "frontend" / "research-workbench.js").read_text(encoding="utf-8")
    connections = (_ROOT / "gui" / "frontend" / "connections.js").read_text(encoding="utf-8")
    assert '"aria-label": "Enable " + row.harness + " cell"' in matrix
    assert '"aria-pressed": row.switch_on ? "true" : "false"' in matrix
    assert 'aria-label", "Open " + (alt || kind) + " in the artifact viewer"' in workbench
    assert 'aria-label", "Open " + item.title + " in the artifact viewer"' in workbench
    assert 'aria-label", "Show source ["' in workbench
    assert 'viewer.setAttribute("aria-label", "Open viewer for run " + run.id)' in connections
    assert 'handoff.setAttribute("aria-label", "Write run " + run.id' in connections


def test_settings_sections_expose_arrow_keys_and_roving_tabindex():
    js = (_ROOT / "gui" / "frontend" / "settings-page.js").read_text(encoding="utf-8")
    assert 'tabs.addEventListener("keydown"' in js
    for key in ("ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown", "Home", "End"):
        assert key in js, key
    assert 'node.setAttribute("tabindex", on ? "0" : "-1")' in js
