"""R7: cheap-first coverage controller, budget and hypotheses."""
from __future__ import annotations

import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.retrieval import tool_controller


def _plan(ids):
    return {"tools": [{"id": i, "available": True, "reason": ""} for i in ids]}


def test_broad_route_starts_with_cheap_context_then_domain():
    route = {"coverage": "all", "domain": "general",
             "senses": [{"label": "character", "domain": "humanities"},
                        {"label": "city", "domain": "geography"}]}
    decision = tool_controller.decide(route, _plan([
        "wikipedia", "openalex", "crossref", "pubmed", "europe_pmc",
        "clinical_trials", "deepseek_search"]), max_probes=5)
    ids = [row["tool"] for row in decision["probes"]]
    assert ids[:3] == ["wikipedia", "openalex", "crossref"]
    assert "pubmed" in ids
    assert decision["budget"]["used"] <= 5
    assert decision["uncovered"] == []
    assert decision["stop"] in ("coverage_probe_budget_reached", "probe_list_exhausted")


def test_unavailable_tools_are_named_but_not_selected():
    plan = {"tools": [
        {"id": "wikipedia", "available": True, "reason": ""},
        {"id": "deepseek_search", "available": False, "reason": "key_unset"},
        {"id": "arxiv", "available": False, "reason": "not_implemented"},
    ]}
    decision = tool_controller.decide({"coverage": "all", "domain": "general"}, plan)
    assert [row["tool"] for row in decision["probes"]] == ["wikipedia"]
    assert decision["unavailable"]["deepseek_search"] == "key_unset"
    assert decision["unavailable"]["arxiv"] == "not_implemented"


def test_budget_zero_still_never_selects_the_private_shelf():
    decision = tool_controller.decide({"coverage": "focused", "domain": "general"},
                                      _plan(["library", "wikipedia"]), max_probes=1)
    assert all(row["tool"] != "library" for row in decision["probes"])
