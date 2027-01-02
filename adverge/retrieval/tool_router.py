# adverge/retrieval/tool_router.py
"""Capability registry + a first portfolio plan for source tools.

This is the bridge between PART 431's source-type route and the target
capability/coverage controller (handoff §3.7, tasks R6–R7). It does **not** call
a tool and it does not contain a category→tool table keyed by a closed prompt
taxonomy. It maps the routed source types to tools by capability and returns an
ordered, auditable plan with unavailable entries for tools that are configured
but cannot run (missing key, disabled, out of scope).

The full controller still has to add belief/coverage updates, entity probes,
cost-based stopping and offline evaluation (R7/R9/R10). This module makes the
first half explicit and testable without pretending the loop is adaptive yet.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Sequence

#: External capabilities are deliberately open strings: a future tool can add a
#: capability without editing a prompt-category enum.
FREE = "free"
KEYED_OPTIONAL = "keyed_optional"


@dataclass(frozen=True)
class Tool:
    id: str
    capabilities: Sequence[str]
    source_types: Sequence[str]
    auth: str = FREE
    cost: str = "none"
    latency: str = "seconds"
    evidence_quality: str = "primary"
    can_disambiguate: bool = False
    implemented: bool = True
    note: str = ""


TOOLS: Dict[str, Tool] = {
    "wikipedia": Tool("wikipedia", ("web_discovery", "entity_context",
                                    "disambiguation"), ("web",),
                      can_disambiguate=True),
    "openalex": Tool("openalex", ("academic_metadata", "citation_graph",
                                  "fulltext_search"), ("academic",)),
    "crossref": Tool("crossref", ("academic_metadata", "doi_resolution"),
                     ("academic",)),
    "semantic_scholar": Tool("semantic_scholar", ("academic_metadata",
                                                  "citation_graph"),
                             ("academic",), auth=KEYED_OPTIONAL,
                             note="measured HTTP 429 without a key; off by default"),
    "pubmed": Tool("pubmed", ("biomedical_literature",), ("biomedical",)),
    "europe_pmc": Tool("europe_pmc", ("biomedical_literature", "fulltext"),
                       ("biomedical",)),
    "clinical_trials": Tool("clinical_trials", ("clinical_trials",),
                            ("clinical_trials",)),
    "openfda": Tool("openfda", ("regulatory_labels", "drug_safety"),
                    ("regulatory",)),
    "arxiv": Tool("arxiv", ("preprint", "academic_metadata"), ("academic",),
                  note="S1; public Atom API, no key"),
    "biorxiv": Tool("biorxiv", ("preprint", "biomedical_literature"),
                    ("biomedical",), evidence_quality="discovery_only",
                    note="S2; recent-feed window + local filter, non-exhaustive"),
    "medrxiv": Tool("medrxiv", ("preprint", "biomedical_literature"),
                    ("biomedical",), evidence_quality="discovery_only",
                    note="S2; recent-feed window + local filter, non-exhaustive"),
    "huggingface_papers": Tool("huggingface_papers", ("ml_papers", "code_links",
                                                      "trending"),
                                ("academic",), note="S3; discovery only"),
    "deepseek_search": Tool("deepseek_search", ("web_discovery", "current_events",
                                                "entity_context"), ("web",),
                            auth=KEYED_OPTIONAL, cost="provider",
                            note="optional; key_unset means unavailable"),
    "deepseek_fetch": Tool("deepseek_fetch", ("web_fetch",), ("web",),
                           auth=KEYED_OPTIONAL, cost="provider"),
    "library": Tool("library", ("user_documents",), ("library", "user_documents")),
}


def _configured(block: Mapping[str, Any]) -> bool:
    return bool(block.get("enabled", True))


def _key_present(block: Mapping[str, Any]) -> bool:
    env = str(block.get("api_key_env") or "")
    if not env:
        return False
    from adverge.security import secrets_store

    return bool(secrets_store.retrieval_secret(env))


def available(config: Mapping[str, Any] | None, tool_id: str) -> Dict[str, Any]:
    """Availability from config only; no network call and no secret output."""
    retrieval = (config or {}).get("retrieval") if isinstance(config, Mapping) else None
    retrieval = retrieval if isinstance(retrieval, Mapping) else {}
    tool = TOOLS.get(tool_id)
    if tool is not None and not tool.implemented:
        return {"available": False, "reason": "not_implemented"}
    if tool_id == "library":
        return {"available": bool((retrieval.get("library") or {}).get("enabled", True)),
                "reason": ""}
    if tool_id.startswith("deepseek"):
        block = (retrieval.get("breadth") or {}).get(tool_id) or {}
        if not _configured(block):
            return {"available": False, "reason": "disabled"}
        if not _key_present(block):
            return {"available": False, "reason": "key_unset"}
        return {"available": True, "reason": ""}
    if tool_id == "semantic_scholar":
        block = (retrieval.get("precision") or {}).get("semantic_scholar") or {}
        if not _configured(block):
            return {"available": False, "reason": "disabled"}
        return {"available": True, "reason": ""}
    block = (retrieval.get("precision") or {}).get(tool_id)
    if isinstance(block, Mapping) and "enabled" in block and not block.get("enabled"):
        return {"available": False, "reason": "disabled"}
    return {"available": True, "reason": ""}


_ML_WORDS = ("machine learning", "deep learning", "neural", "transformer",
             "llm", "model", "arxiv", "hugging face", "benchmark", "dataset")


def plan(route: Mapping[str, Any], question: str = "",
         config: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """Order tools for a routed question; preserve every external type when broad.

    The plan is advisory until R7/R11 wires the loop; the tools themselves are
    real adapters. Unavailable configured tools remain named so the UI can say
    why they did not run.
    """
    source_types = [str(t) for t in (route.get("source_types") or [])]
    coverage = str(route.get("coverage") or "focused")
    selected: List[str] = []
    # General discovery first (cheap, broad); then primary literature.
    order = ["wikipedia", "openalex", "crossref", "arxiv", "huggingface_papers",
             "pubmed", "europe_pmc", "biorxiv", "medrxiv", "clinical_trials",
             "openfda", "semantic_scholar", "deepseek_search", "library"]
    for tool_id in order:
        tool = TOOLS.get(tool_id)
        if not tool:
            continue
        if "library" in tool.source_types:
            continue  # never automatic
        if tool_id == "huggingface_papers":
            domain = str(route.get("domain") or "")
            text = (question or "").lower()
            if domain != "computer_science" and not any(w in text for w in _ML_WORDS):
                continue
        if any(t in source_types for t in tool.source_types):
            selected.append(tool_id)
    # An ambiguous route must not silently lose an external type just because a
    # tool's source-type tag is narrower today.
    if coverage in ("all", "broad"):
        for tool_id in order:
            if tool_id not in selected and tool_id not in ("library",):
                selected.append(tool_id)
    rows: List[Dict[str, Any]] = []
    for tool_id in selected:
        tool = TOOLS[tool_id]
        state = available(config, tool_id)
        rows.append({
            "id": tool.id,
            "capabilities": list(tool.capabilities),
            "available": state["available"],
            "reason": state["reason"],
            "cost": tool.cost,
            "latency": tool.latency,
            "evidence_quality": tool.evidence_quality,
            "can_disambiguate": tool.can_disambiguate,
        })
    unavailable = [row for row in rows if not row["available"]]
    return {
        "coverage": coverage,
        "domain": route.get("domain") or "",
        "tools": rows,
        "unavailable": unavailable,
        "reason": ("every applicable external tool" if coverage in ("all", "broad")
                   else "tools for the focused domain"),
        "budget": {"max_requests": "retrieval.budget.max_requests_per_run"},
    }
