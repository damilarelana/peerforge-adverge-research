"""Bridge a grounded research report into the PART 266 M1-M6 paper gate.

The legacy gate (`adverge/paper/slop_measures.py`) expects a draft, claim
bindings, a record store, the refutation state and whether a contradiction was
found. A research report already carries the exact source sentences, source
numbers and source ids; `write_report` still has the session state with the
retrieved record objects. This module is the one adapter between those two
shapes. It never invents a measure: when the store is absent, M3/M4/M5 report
`None`/`0` through the existing gate instead of passing.
"""
from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any, Dict, List, Mapping, Optional, Tuple

from . import slop_measures

_SPLIT = re.compile(r"(?<=[.!?])\s+")
_CLAIM_MARK = re.compile(r"\[(c\d{4})\]")


def _sentence_parts(text: Any) -> List[str]:
    value = str(text or "").strip()
    if not value:
        return []
    if not value.endswith((".", "!", "?")):
        value += "."
    return [part.strip() for part in _SPLIT.split(value) if part.strip()]


def _with_citations(part: str, numbers: List[int]) -> str:
    if not numbers:
        return part
    cites = " ".join("[%d]" % number for number in numbers)
    if part.endswith((".", "!", "?")):
        return "%s %s%s" % (part[:-1].rstrip(), cites, part[-1])
    return "%s %s." % (part.rstrip(), cites)


def _store_from_state(state: Mapping[str, Any]) -> Dict[str, Any]:
    store: Dict[str, Any] = {}
    for record in state.get("records") or []:
        if not isinstance(record, Mapping) or not record.get("id"):
            continue
        ident = str(record.get("id"))
        sections = record.get("sections")
        store[ident] = SimpleNamespace(
            id=ident,
            verdict=str(record.get("verdict") or ""),
            text=str(record.get("text") or ""),
            sections=dict(sections) if isinstance(sections, Mapping) else {},
            url=str(record.get("url") or record.get("source_url") or ""),
            source_url=str(record.get("source_url") or ""),
        )
    return store


def _claim_support(claim: Mapping[str, Any]) -> str:
    status = str(claim.get("verification_status") or "unverified").lower()
    if status in ("grounded", "contradicted"):
        # The report stores exact source spans; `contradicted` means the span
        # exists but the source is retracted (M6 carries that fact).
        return "entailed"
    if status == "partial":
        return "partial"
    return "unsupported"


def evaluate(report: Optional[Mapping[str, Any]],
             state: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Return the M1-M6 gate record for one report.

    The draft is the report's exact `claim_source_map` sentences with `[n]`
    citations plus a bibliography line per cited source id. Synthesis paragraphs
    are validated separately by `synthesize.validate` (known claims, numbers
    present in cited claims, entailment); this gate measures the evidence
    surface and the run's acquisition/refutation facts. Every result names its
    `draft_source` and unresolved numbers stay `None`.
    """
    report = report if isinstance(report, Mapping) else {}
    state = state if isinstance(state, Mapping) else {}
    claims = [row for row in (report.get("claim_source_map") or [])
              if isinstance(row, Mapping)]
    sources = [row for row in (report.get("sources") or [])
               if isinstance(row, Mapping)]
    source_by_number: Dict[int, Mapping[str, Any]] = {}
    for source in sources:
        try:
            number = int(source.get("number"))
        except (TypeError, ValueError):
            continue
        if number > 0:
            source_by_number[number] = source

    claim_by_id: Dict[str, Mapping[str, Any]] = {}
    for claim in claims:
        claim_id = str(claim.get("claim_id") or "")
        if claim_id:
            claim_by_id[claim_id] = claim

    # A culture/sports/business/legal answer is not a scientific paper. Running
    # the M1-M6 manuscript gate against it produces a misleading `failed`
    # verdict for missing methods/refutation fields that do not apply. The
    # default (no domain recorded, as in older reports and tests) keeps the
    # scientific-paper contract unchanged.
    understanding = state.get("query_understanding")
    domain = ""
    if isinstance(understanding, Mapping):
        domain = str(understanding.get("domain") or "").strip().lower()
    domain = domain or str(state.get("domain") or "").strip().lower()
    if domain in {"culture", "sports", "business", "legal", "creative"}:
        return {
            "ran": False,
            "status": "not_applicable",
            "artifact_type": "non_scientific",
            "draft_source": "claim_source_map+bibliography",
            "claims": len(claims),
            "bindings": 0,
            "sources_in_store": 0,
            "refutation": str(state.get("refutation") or "not_run"),
            "contradiction_found": False,
            "paper_ready": False,
            "non_blocking": True,
            "measures": {},
            "reasons": ["not a scientific-paper task (domain: %s)" % domain],
        }

    sentence_parts: List[str] = []
    bindings: List[Any] = []
    for claim in claims:
        numbers: List[int] = []
        try:
            number = int(claim.get("source_number"))
            if number > 0:
                numbers.append(number)
        except (TypeError, ValueError):
            pass
        for marker in _CLAIM_MARK.findall(str(claim.get("text") or "")):
            other = claim_by_id.get(marker)
            try:
                other_number = int((other or {}).get("source_number"))
            except (TypeError, ValueError):
                other_number = 0
            if other_number > 0 and other_number not in numbers:
                numbers.append(other_number)
        numbers.sort()
        source_id = str(claim.get("source_id") or "")
        if not source_id:
            source = source_by_number.get(numbers[0] if numbers else 0) or {}
            source_id = str(source.get("source_id") or "")
        for part in _sentence_parts(claim.get("text")):
            sentence = _with_citations(part, numbers)
            index = len(sentence_parts)
            sentence_parts.append(sentence)
            bindings.append(SimpleNamespace(
                sentence=index,
                claim=part[:200],
                source=source_id,
                section=str(claim.get("section") or "full_text"),
                span=list(claim.get("text_span") or [0, 0])
                if isinstance(claim.get("text_span"), (list, tuple)) else [0, 0],
                support=_claim_support(claim),
            ))

    bibliography = []
    for number in sorted(source_by_number):
        source_id = str(source_by_number[number].get("source_id") or "")
        if source_id:
            bibliography.append("[%d] %s." % (number, source_id))
    # `_resolve_citation` matches each bibliography line at `^[n] identifier`;
    # the lines therefore stay on separate lines after the claim sentences.
    draft = " ".join(sentence_parts)
    if bibliography:
        draft = draft + ("\n" if draft else "") + "\n".join(bibliography)
    store = _store_from_state(state)
    refutation = str(state.get("refutation") or "not_run")
    conflict_found = any(
        isinstance(row, Mapping) and row.get("kind") != "identity"
        for row in (report.get("conflicts") or []))
    contradiction_found = conflict_found or any(
        str(row.get("verification_status") or "").lower() == "contradicted"
        for row in claims)
    result = dict(slop_measures.evaluate_bound(
        draft, bindings, store, refutation, contradiction_found))
    result.update({
        "ran": True,
        "artifact_type": "scientific_paper",
        "draft_source": "claim_source_map+bibliography",
        "claims": len(claims),
        "bindings": len(bindings),
        "sources_in_store": len(store),
        "refutation": refutation,
        "contradiction_found": bool(contradiction_found),
        "paper_ready": result.get("status") == "passed",
    })
    return result


__all__ = ["evaluate"]
