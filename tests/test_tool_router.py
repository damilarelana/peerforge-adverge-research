"""Capability registry + tool portfolio plan (handoff R6/R7 first slice)."""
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

from adverge.retrieval import tool_router


def _config():
    return {"retrieval": {
        "breadth": {"deepseek_search": {"enabled": False,
                                        "api_key_env": "DEEPSEEK_API_KEY"}},
        "precision": {"semantic_scholar": {"enabled": False}},
        "library": {"enabled": True},
    }}


def test_a_broad_route_names_all_applicable_external_tools_but_not_the_shelf():
    plan = tool_router.plan(
        {"source_types": ["web", "academic", "biomedical",
                          "clinical_trials", "regulatory"],
         "coverage": "all", "domain": "general"}, "who is Saitama", _config())
    ids = [row["id"] for row in plan["tools"]]
    assert "library" not in ids
    for expected in ("wikipedia", "openalex", "crossref", "pubmed",
                     "europe_pmc", "clinical_trials", "openfda"):
        assert expected in ids
    unavailable = {row["id"]: row["reason"] for row in plan["unavailable"]}
    assert unavailable["deepseek_search"] == "disabled"
    assert unavailable["semantic_scholar"] == "disabled"
    assert "arxiv" not in unavailable


def test_deepseek_is_optional_and_key_or_config_makes_it_available(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    config = _config()
    config["retrieval"]["breadth"]["deepseek_search"]["enabled"] = True
    row = next(item for item in tool_router.plan(
        {"source_types": ["web", "academic"], "coverage": "all"}, "q",
        config)["tools"] if item["id"] == "deepseek_search")
    assert row["available"] is False and row["reason"] == "key_unset"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    row = next(item for item in tool_router.plan(
        {"source_types": ["web", "academic"], "coverage": "all"}, "q",
        config)["tools"] if item["id"] == "deepseek_search")
    assert row["available"] is True and row["reason"] == ""


def test_a_focused_biomedical_route_does_not_include_every_external_tool():
    plan = tool_router.plan(
        {"source_types": ["web", "academic", "biomedical", "clinical_trials"],
         "coverage": "focused", "domain": "biomedical"},
        "semaglutide trial", _config())
    ids = {row["id"] for row in plan["tools"]}
    assert {"pubmed", "europe_pmc", "clinical_trials"} <= ids
    assert "openfda" not in ids
    assert "library" not in ids
