"""PART 353: depth is a fetch budget, and an unknown mode is refused."""
from pathlib import Path
import sys

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT))

from adverge.retrieval.pipeline_hook import fetch_ceiling  # noqa: E402


def _cfg(mode, base=80):
    return {"retrieval": {"budget": {"max_fetches_per_run": base}, "depth": {"mode": mode}}}


def test_t353_01_standard_uses_the_configured_ceiling():
    assert fetch_ceiling(_cfg("standard")) == 80


def test_t353_02_deep_doubles_it():
    assert fetch_ceiling(_cfg("deep")) == 160


def test_t353_03_an_unknown_mode_is_refused_not_downgraded():
    try:
        fetch_ceiling(_cfg("shallow"))
    except ValueError as exc:
        assert "standard" in str(exc) and "deep" in str(exc)
    else:
        raise AssertionError("an unknown depth was silently accepted")


def test_t353_04_the_ceiling_never_goes_below_one():
    assert fetch_ceiling(_cfg("standard", base=0)) == 1


def test_t353_05_the_session_is_built_from_the_ceiling():
    body = (ROOT / "adverge/retrieval/pipeline_hook.py").read_text(encoding="utf-8")
    assert "max_fetches=fetch_ceiling(config)" in body
    assert 'max_fetches=int(budget.get("max_fetches_per_run"' not in body


def test_t353_06_the_status_reports_the_depth_the_engine_would_use():
    body = (ROOT / "gui/backend/research_routes.py").read_text(encoding="utf-8")
    assert 'payload["depth"]' in body
    assert "fetch_ceiling(cfg)" in body


def test_t353_07_the_write_path_refuses_an_unknown_mode():
    body = (ROOT / "gui/backend/research_routes.py").read_text(encoding="utf-8")
    assert "def h_research_depth(body)" in body
    assert 'if mode not in ("standard", "deep"):' in body
    assert '"/api/v3/research/depth"' in body
    assert "pattern.sub(lambda m: m.group(1) + mode + m.group(3)" in body  # one key, one line


def test_t353_08_the_control_reads_and_writes_the_same_route():
    panel = (ROOT / "gui/frontend/research-panel.js").read_text(encoding="utf-8")
    assert 'send("/api/v3/research/depth", { mode: select.value })' in panel
    assert '"data-role", "depth"' in panel
    main = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    assert "def _depth_fact()" in main and 'out["depth"] = _depth_fact()' in main
