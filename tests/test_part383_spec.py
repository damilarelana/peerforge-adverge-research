"""PART 383 structural gate: three runnable engines and one shared selection."""
from __future__ import annotations

import json
import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/

def _sibling(repo: str, *parts: str) -> Path:
    """A path inside a sibling checkout, in whichever layout that repo uses.

    coding and study are four-root (``development/code/...``); job-search and
    supervisor-prep keep the application tree at their checkout root until their
    own migration lands. The first existing base wins, so the same read is
    correct in both and needs no revisit when they move.
    """
    base = SIBLINGS / repo
    app = base / "development" / "code"
    return (app if app.is_dir() else base).joinpath(*parts)

SPEC = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
SIBLINGS = CHECKOUT.parent
STUDY = _sibling("exam-prep/study-prep")


def _text() -> str:
    return SPEC.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 383 —")
    after = text.find("# PART 384 —", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_383_is_historical_and_the_marker_precedes_its_heading():
    first = _text().splitlines()[0]
    assert re.search(r"PART \d+ TERMINAL", first)
    assert "# PART 383 —" in _text()
    text = _text()
    marker = text.index("# END-SPEC ADDENDUM — PART 383")
    heading = text.index("# PART 383 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 383") == 1
    assert "# END-SPEC ADDENDUM — PART 382" in text


def test_the_banner_states_the_allocation_and_the_next_free_cursor():
    part = _part()
    assert "PART 383; INV-6296..6309 (14)" in part
    assert "PART 384; INV-6310; CHK-1643" in part
    assert "**Next free:** PART 384 · INV-6310 · CHK-1643." in part


def test_every_invariant_is_defined_once_and_contiguous():
    part = _part()
    ids = re.findall(r"^\| (INV-\d+) \|", part, re.M)
    expected = ["INV-%d" % n for n in range(6296, 6310)]
    assert ids == expected, (len(ids), ids[:2], ids[-2:])


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part
    assert "..." not in part


def test_archive_is_byte_identical():
    assert SPEC.read_bytes() == ARCHIVE.read_bytes()


def test_the_probe_set_is_the_shipped_set():
    from adverge.routing import local_discovery
    engines = [target["engine"] for target in local_discovery.ENGINE_TARGETS]
    assert engines == ["ollama", "llamacpp", "vllm", "magnitude", "strata"]
    source = (ROOT / "adverge/routing/local_discovery.py").read_text()
    assert "lmstudio" not in source


def test_the_catalog_local_rows_and_cloud_order():
    from adverge.routing import provider_catalog
    rows = provider_catalog.catalog_rows()
    local = [(row["id"], row["base_url"]) for row in rows if row.get("local")]
    assert local == [
        ("ollama", "http://127.0.0.1:11434/v1"),
        ("llamacpp", "http://127.0.0.1:8081/v1"),
        ("vllm", "http://127.0.0.1:8000/v1"),
        ("magnitude", "http://127.0.0.1:10100/inference/v1"),
        ("strata", "http://127.0.0.1:8080/v1"),
    ]
    ids = [row["id"] for row in rows]
    assert ids[:20] == [
        "deepseek", "openai", "openrouter", "nvidia", "amd",
        "token-habour", "cline", "google", "groq", "mistral", "xai", "together",
        "fireworks", "cerebras", "deepinfra", "nebius", "moonshot", "zai",
        "alibaba", "minimax",
    ]
    assert "lmstudio" not in ids and "strata" in ids


def test_the_selection_route_and_the_panel_use_action_are_shipped():
    routes = (ROOT / "gui/backend/providers_routes.py").read_text()
    assert "providers/discover/use" in routes
    assert "h_providers_discover_use" in routes
    page = (ROOT / "gui/frontend/settings-page.js").read_text()
    assert "DISCOVER_USE_ROUTE" in page
    assert "Workflow uses" in page
    assert "pf-prov-discover-use-btn" in page


def test_the_shared_selector_exists_in_all_five_repositories():
    repos = [
        "peerforge-adverge-research", "peerforge-adverge-coding", "supervisor-prep",
        "job-search", "exam-prep/study-prep",
    ]
    for repo in repos:
        script = next((c for c in (SIBLINGS / repo / "development" / "code" / "scripts" / "local_engine_selection.py", SIBLINGS / repo / "scripts" / "local_engine_selection.py") if c.is_file()), SIBLINGS / repo / "development" / "code" / "scripts" / "local_engine_selection.py")
        assert script.is_file(), repo


def test_the_study_stack_ships_its_starters_and_uses_the_shared_selection():
    app = (STUDY / "native_gui/app.py").read_text()
    assert "backend.start_local_engines" in app and "root.after(250, on_start)" in app
    backend = (STUDY / "native_gui/backend.py").read_text()
    assert "def _start_log_path" in backend and "http://localhost:5000" in backend
    build = (STUDY / "scripts/build_deb.sh").read_text()
    assert "start.sh" in build
    assert 'cp -a "$ROOT/scripts"' in build
    assert (STUDY / "scripts/start_local_engines.sh").is_file()
    config = json.loads((STUDY / "config/llm_providers.json").read_text())
    assert "strata" in config["providers"]
    assert "llamacpp" in config["providers"]
    assert "strata" in config["chains"]["extraction"]


def test_the_job_and_study_workflows_honour_the_selection():
    routing = (STUDY / "scripts/llm_routing.py").read_text()
    assert "_apply_shared_local_selection" in routing
    overlay = (_sibling("job-search", "adverge/routing/provider_overlay.py")).read_text()
    assert "_apply_shared_local_selection" in overlay
    html = (ROOT / "gui/frontend/settings-page.js").read_text()
    assert "selection" in html
