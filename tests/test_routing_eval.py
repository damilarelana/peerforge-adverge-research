"""R10: offline routing gold set, no model required."""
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

from adverge.retrieval import query_understanding, routing_eval

#: The floor is the deterministic keyword route; no local model is consulted.
FLOOR = {"retrieval": {"query_understanding": {"enabled": False}}}


def _floor(question):
    return query_understanding.understand(question, config=FLOOR)


def test_the_gold_routing_set_passes_on_the_deterministic_route():
    result = routing_eval.evaluate(_floor)
    assert result["total"] == len(routing_eval.GOLD) == 15
    assert result["passed"] == result["total"], result
    assert result["caveat"]


def test_the_observed_prompts_are_in_the_gold_set():
    """The 2026-12-12 live prompts stay measured, not just mentioned."""
    ids = {case["id"] for case in routing_eval.GOLD}
    assert {"algebraic-proof", "lean-theorem", "spaced-repetition",
            "python-vs-lean"} <= ids


def test_the_safety_cases_forbid_the_medical_family():
    medical = {"pubmed", "europe_pmc", "openfda", "clinical_trials"}
    for case in routing_eval.GOLD:
        if case["id"] in ("howto", "safety", "comparison-no-medicine"):
            assert medical <= set(case["forbidden"]), case["id"]


def test_the_regulatory_case_requires_the_regulatory_family():
    case = next(case for case in routing_eval.GOLD
                if case["id"] == "regulatory-openfda")
    assert "regulatory" in case["required"]
    assert case["domain"] == "biomedical"


def test_a_wrong_route_is_measured_not_hidden():
    def always(text):
        return {"source_types": ["web"], "coverage": "focused", "ambiguous": False,
                "controller_plan": {"probes": [{"tool": "wikipedia"}]}}
    result = routing_eval.evaluate(always)
    assert result["ok"] is False
    assert any("openalex" in row["missing"] for row in result["rows"])
