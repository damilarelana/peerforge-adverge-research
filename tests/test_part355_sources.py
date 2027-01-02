"""PART 355: spend accumulates per adapter, and a call that names none is not a bucket."""
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT))

from adverge.retrieval.session import RequestAccountant  # noqa: E402


def test_t355_01_a_named_call_lands_in_its_adapter():
    a = RequestAccountant(max_requests=10, max_fetches=10, max_usd=1.0)
    assert a.before_request(0.01, source="openalex")
    assert a.before_request(0.02, source="openalex")
    assert a.before_request(0.03, source="europepmc")
    sources = a.snapshot()["sources"]
    assert sources["openalex"] == {"requests": 2, "usd": 0.03}
    assert sources["europepmc"] == {"requests": 1, "usd": 0.03}


def test_t355_02_an_unnamed_call_is_in_the_totals_but_not_in_a_bucket():
    a = RequestAccountant(max_requests=10, max_fetches=10, max_usd=1.0)
    a.before_request(0.05)
    snap = a.snapshot()
    assert snap["requests"] == 1 and snap["usd"] == 0.05
    assert snap["sources"] == {}          # no "unknown" adapter invented


def test_t355_03_a_refused_call_is_not_counted_for_its_adapter():
    a = RequestAccountant(max_requests=1, max_fetches=10, max_usd=1.0)
    assert a.before_request(0.0, source="openalex")
    assert not a.before_request(0.0, source="crossref")
    assert "crossref" not in a.snapshot()["sources"]


def test_t355_04_the_snapshot_is_a_copy():
    a = RequestAccountant(max_requests=10, max_fetches=10, max_usd=1.0)
    a.before_request(0.01, source="openalex")
    a.snapshot()["sources"]["openalex"]["requests"] = 999
    assert a.snapshot()["sources"]["openalex"]["requests"] == 1


def test_t355_05_the_loop_names_the_adapter_it_charges():
    body = (ROOT / "adverge/retrieval/loop.py").read_text(encoding="utf-8")
    assert "before_request(price, source=adapter_id)" in body


def test_t355_06_the_state_carries_the_block_on_every_save():
    body = (ROOT / "adverge/retrieval/session.py").read_text(encoding="utf-8")
    assert '"sources": {name: dict(value) for name, value in sorted(self.sources.items())}' in body
    assert 'self.state["budget"] = self.accountant.snapshot()' in body


def test_t355_07_the_route_reports_the_block_from_the_session():
    main = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    assert "def _source_spend()" in main
    assert 'out["sources"] = _source_spend()' in main
    assert '"status": "not_measured"' in main


def test_t355_08_the_meter_renders_rows_not_zero_bars():
    panel = (ROOT / "gui/frontend/research-panel.js").read_text(encoding="utf-8")
    assert "renderSources(section, facts.sources)" in panel
    assert 'sources.status !== "measured"' in panel
    assert "pf-source-bar" in panel and "pf-source-usd" in panel
    css = (ROOT / "gui/frontend/density.css").read_text(encoding="utf-8")
    assert ".pf-source-track" in css and ".pf-source-bar" in css
