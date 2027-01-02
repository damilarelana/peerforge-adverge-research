"""First-user defaults: the composer's source set matches the server's."""
from pathlib import Path

from adverge.paths import app_root

ROOT = app_root()
HTML = ROOT / "gui" / "frontend" / "index.html"
SHELL = ROOT / "gui" / "frontend" / "shell.js"
PANEL = ROOT / "gui" / "frontend" / "research-panel.js"


def _checkbox(html, value):
    start = html.index(f'name="source_types" value="{value}"')
    return html[start:start + 80]


def test_source_defaults_match_the_server_default():
    # adverge.retrieval.source_types.DEFAULT_SOURCE_TYPES == ("web", "academic")
    html = HTML.read_text(encoding="utf-8")
    assert "checked>" in _checkbox(html, "web")
    assert "checked>" in _checkbox(html, "academic")
    for widened in ("biomedical", "clinical_trials", "regulatory"):
        assert "checked>" not in _checkbox(html, widened), widened


def test_the_options_summary_states_the_defaults():
    html = HTML.read_text(encoding="utf-8")
    assert "Where to look" in html
    assert '<summary data-i18n="research.ask.options" title="Web + Academic · prose · live">Options</summary>' in html


def test_inspector_architecture_facts_are_collapsed():
    js = SHELL.read_text(encoding="utf-8")
    assert 'diag.className = "pf-inspector-diag"' in js
    assert 'diagSummary.textContent = "Diagnostics"' in js
    # Status rows are painted before the disclosure is created.
    assert js.index('row(host, "destination", destination)') < \
        js.index('diag.className = "pf-inspector-diag"')


def test_research_advanced_block_is_collapsed_and_owns_its_actions():
    js = PANEL.read_text(encoding="utf-8")
    assert 'el("details", "pf-research-advanced")' in js
    assert "research.advanced.summary" in js
    assert "research.advanced.note" in js
    # Automatic tuning/measurements sit inside a second closed disclosure.
    assert 'el("details", "pf-research-diagnostics")' in js
    assert "research.advanced.diagnostics" in js
    # Readings, measurements and the server-state controls all render inside it.
    assert "renderReadings(advanced, state)" in js
    assert "renderFacts(advanced, state.facts, context)" in js
    assert "renderActions(advanced, state, root, context)" in js
    assert "loadFacts(advanced, root)" in js
