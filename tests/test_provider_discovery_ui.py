"""The console surfaces local engine discovery (PART 382), read-only.

The native/CLI discovery is covered elsewhere; this pins the web surface so a
provider page cannot silently lose it.
"""
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


REPO = _repo_root(1)
SETTINGS = REPO / "development" / "code" / "gui" / "frontend" / "settings-page.js"


def test_settings_page_has_the_discovery_panel():
    source = SETTINGS.read_text(encoding="utf-8")
    assert "Local engines" in source
    assert "Discover local engines" in source
    assert 'DISCOVER_ROUTE = "/api/v3/providers/discover"' in source
    assert "localEnginesPanel()" in source
    assert "engines.length" in source
    assert "DISCOVER_USE_ROUTE" in source
    assert '"/api/v3/providers/discover/use"' in source
    assert "Workflow uses" in source
    assert "pf-prov-discover-use-btn" in source
    assert "model_contexts" in source
    assert "context_window" in source


def test_panel_is_read_only_and_honest():
    source = SETTINGS.read_text(encoding="utf-8")
    block = source.split("function localEnginesPanel()", 1)[1].split(
        "function providersTable", 1)[0]
    assert "fetchJSON(DISCOVER_ROUTE)" in block
    assert "GET" not in block.upper().replace("GETJSON", "")  # no write verb in the panel
    assert "unavailable" in block
    assert "telemetry" in block
