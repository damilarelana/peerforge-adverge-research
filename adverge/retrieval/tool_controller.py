# adverge/retrieval/tool_controller.py
"""Cheap-first coverage controller for source tools (R7).

The classifier/source router decides *what kind* of question this is; this
controller decides *which available tools to run first, for which hypothesis,
and when to stop*. It is deliberately policy-only: it does not call a tool and
does not create a second orchestrator.

Inputs: a source-route result, a tool plan from `tool_router`, and a probe budget.
Outputs: ordered probes with a reason, coverage target, stop condition and the
hypotheses still uncovered. A missing/unavailable tool is named but never
selected as if it ran.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence

#: Cheap broad probes first; domain-specific/expensive later. This is a
#: preference order, not a fixed category→tool table: tools are filtered by
#: availability and by the route's source types.
_CHEAP = ("wikipedia", "openalex", "crossref")
_DOMAIN = ("pubmed", "europe_pmc", "arxiv", "biorxiv", "medrxiv",
           "huggingface_papers", "clinical_trials", "openfda")
_EXPENSIVE = ("deepseek_search", "semantic_scholar")


def _hypotheses(route: Mapping[str, Any]) -> List[Dict[str, str]]:
    rows = []
    for sense in route.get("senses") or []:
        if isinstance(sense, Mapping):
            label = str(sense.get("label") or "").strip()
            domain = str(sense.get("domain") or "").strip()
            if label or domain:
                rows.append({"label": label or domain, "domain": domain})
    if not rows:
        rows = [{"label": str(route.get("domain") or "general"),
                 "domain": str(route.get("domain") or "general")}]
    return rows[:6]


def decide(route: Mapping[str, Any], plan: Mapping[str, Any],
           max_probes: int = 6) -> Dict[str, Any]:
    """Order available probes; never select the private shelf."""
    cap = max(1, int(max_probes))
    hypotheses = _hypotheses(route)
    rows = [row for row in (plan.get("tools") or [])
            if isinstance(row, Mapping) and row.get("id") != "library"]
    by_id = {str(row.get("id")): row for row in rows}
    available = [str(row.get("id")) for row in rows if row.get("available")]
    unavailable = {str(row.get("id")): str(row.get("reason") or "unavailable")
                   for row in rows if not row.get("available")}
    chosen: List[Dict[str, Any]] = []
    seen = set()

    def add(tool_id: str, stage: str, reason: str) -> None:
        if tool_id not in available or tool_id in seen or len(chosen) >= cap:
            return
        seen.add(tool_id)
        covered = list(hypotheses) if stage == "broad" else hypotheses[:1]
        chosen.append({"tool": tool_id, "stage": stage, "reason": reason,
                       "covers": [h["label"] for h in covered]})

    # 1. cheap breadth: entity context + metadata probes.
    for tool_id in _CHEAP:
        if tool_id in by_id:
            add(tool_id, "broad",
                "cheap broad probe for every live hypothesis")
    # 2. domain-specific primary literature for the focused/broad route.
    for tool_id in _DOMAIN:
        if tool_id in by_id:
            add(tool_id, "domain",
                "domain literature/trial probe for the routed source types")
    # 3. expensive/optional probes only after cheap+domain coverage.
    for tool_id in _EXPENSIVE:
        if tool_id in by_id:
            add(tool_id, "expand",
                "optional breadth/freshness probe after cheap coverage")
    # 4. any remaining available tool, still bounded.
    for tool_id in available:
        add(tool_id, "expand", "remaining applicable tool")
    uncovered = ([h["label"] for h in hypotheses]
                 if not chosen else [])
    return {
        "hypotheses": hypotheses,
        "probes": chosen,
        "budget": {"max_probes": cap, "used": len(chosen)},
        "uncovered": uncovered,
        "unavailable": unavailable,
        "stop": "coverage_probe_budget_reached" if len(chosen) >= cap else "probe_list_exhausted",
        "coverage": str(route.get("coverage") or "focused"),
        "reason": "cheap-first coverage: broad context, then domain primary, then optional expansion",
    }
