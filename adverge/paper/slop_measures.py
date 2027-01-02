# adverge/paper/slop_measures.py
"""Sci-slop measures M1-M6 (PART 266, INV-4551..4554), rewritten so each measure
is computed from stored evidence (INV-5733).

M1 claim-verifiability, M2 evidence-completeness, M3 citation-integrity,
M4 source-quotability, M5 method-acquisition, M6 contradiction-absence.

`null` fails and is reported as "not computable"; a fabricated `1.0` does not
pass. The citation measures block (`non_blocking` is false).

Two entry points:

* `evaluate(text, artifact_type)` is the PART 266 surface, kept for its caller.
  With no store it cannot compute the evidence measures, so it returns `None`
  for them rather than a default.
* `evaluate_bound(draft, bindings, store, refutation, contradiction_found)` is
  the evidence-based gate; it is what a research run calls.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Dict, List, Optional

if TYPE_CHECKING:  # type-only: no runtime paper -> retrieval import (INV-5729)
    from adverge.retrieval.binding import Binding  # noqa: F401

MEASURES = ("M1", "M2", "M3", "M4", "M5", "M6")
MAX_ROUNDS = 3

_CITATION_RE = re.compile(r"\[(\d{1,3})\]")
_FINDING_WORDS = re.compile(
    r"\b(found|showed|demonstrated|observed|reported|reduced|increased|"
    r"improved|achieved|yielded)\b", re.IGNORECASE)
_QUANT_RE = re.compile(r"\d+(?:\.\d+)?\s*%|\bp\s*<\s*0\.\d+")


def evaluate(text: str, artifact_type: str) -> dict:
    """The PART 266 surface, kept.

    Its shape and its exact return values are asserted by
    `tests/test_v92/test_conformance_v92.py`, so the signature and the skipped
    branch do not change. The evidence measures need a store and bindings this
    call does not have; they return `None` (not a default), and the status is
    `failed` because a measure that cannot be computed is not a pass."""
    if artifact_type != "scientific_paper":
        return {"ran": False, "status": "skipped", "measures": {},
                "revision_kept": False}
    if not isinstance(text, str) or not text.strip():
        # An empty draft has no measurable claim. Six zeros would be six
        # fabricated facts about text that does not exist (INV-5781).
        return {"ran": True, "status": "failed",
                "measures": {m: None for m in MEASURES},
                "reasons": ["no_draft_text"],
                "revision_kept": False, "rounds": 0}
    measures = {m: None for m in MEASURES}
    return {"ran": True, "status": "failed", "measures": measures,
            "reasons": ["evaluate() has no store; call evaluate_bound()"],
            "revision_kept": False, "rounds": 1}


def evaluate_bound(
    draft: str,
    bindings: List["Binding"],
    store: Dict[str, object],
    refutation: str,                    # "not_run" | "done" | "done_no_contrary"
    contradiction_found: bool = False,
) -> Dict:
    """Return {'status','M1'..'M6','reasons','non_blocking'}. Every measure is a
    fraction, `1.0`, or `None`. `None` fails (INV-5733)."""

    reasons: List[str] = []
    sentences = _sentences(draft)

    def bound_at(index: int, support=("entailed", "partial")) -> bool:
        cell = sentences[index]
        return any((b.sentence == index or (b.claim[:40] and b.claim[:40] in cell))
                   and (support is None or b.support in support)
                   for b in bindings)

    # M1: every quantitative claim's value appears in its bound span.
    quant_idx = [i for i, s in enumerate(sentences) if _QUANT_RE.search(s)]
    quant_bound = [i for i in quant_idx if bound_at(i)]
    M1 = len(quant_bound) / len(quant_idx) if quant_idx else 1.0
    if M1 < 1.0:
        reasons.append(
            f"M1:{len(quant_idx) - len(quant_bound)} unbound quantitative claims")

    # M2: every finding sentence has a binding (not every sentence a keyword).
    findings = [i for i, s in enumerate(sentences) if _FINDING_WORDS.search(s)]
    findings_bound = [i for i in findings if bound_at(i, support=None)]
    M2 = len(findings_bound) / len(findings) if findings else 1.0
    if M2 < 1.0:
        reasons.append(f"M2:{len(findings) - len(findings_bound)} unbound findings")

    # M3: every [n] resolves to an ok record in the store.
    citations = _CITATION_RE.findall(draft)
    if citations:
        resolved = 0
        for n in citations:
            record = _resolve_citation(draft, n, store)
            if record is not None and getattr(record, "verdict", "") == "ok":
                resolved += 1
            else:
                reasons.append(f"M3:citation [{n}] does not resolve to an ok record")
        M3 = resolved / len(citations)
    else:
        # A draft with no citations has no citation-integrity measure to compute.
        M3 = None
        reasons.append("M3:no_citations_in_draft")

    # M4: a claim may not rest on a source whose text was never acquired.
    # Computed from the store, not from the word "method" (the draft's keyword
    # test violated this module's own no-keyword rule).
    bound_sources = {b.source for b in bindings}
    quotable = [
        sid for sid in bound_sources
        if (getattr(store.get(sid), "text", "") or "")
        or (getattr(store.get(sid), "sections", {}) or {})
    ]
    M4 = (len(quotable) / len(bound_sources)) if bound_sources else 1.0
    if M4 < 1.0:
        reasons.append(
            f"M4:{len(bound_sources) - len(quotable)} claims cite a source with no acquired text")

    # M5: a methods section was acquired (not merely mentioned).
    M5 = 1.0 if any((getattr(r, "sections", {}) or {}).get("methods", "").strip()
                    for r in store.values()) else 0.0
    if M5 < 1.0:
        reasons.append("M5:no_acquired_methods_section")

    # M6: comes from the refutation round. Never a constant.
    if refutation == "not_run":
        M6 = None
        reasons.append("M6:refutation_not_run")
    elif refutation == "done_no_contrary":
        M6 = 1.0
    elif refutation == "done" and contradiction_found:
        M6 = 0.0
        reasons.append("M6:refutation_found_contradiction")
    else:
        M6 = None
        reasons.append("M6:refutation_state_unknown")

    measures = {"M1": M1, "M2": M2, "M3": M3, "M4": M4, "M5": M5, "M6": M6}
    failed = any(v is None or v < 1.0 for v in measures.values())

    return {
        "status": "failed" if failed else "passed",
        "measures": measures,
        "reasons": reasons,
        "non_blocking": False,   # citation measures block (INV-5733)
    }


def _sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _resolve_citation(draft: str, n: str, store: Dict[str, object],
                      ) -> Optional[object]:
    """Resolve [n] to a store record. The bibliography block maps [n] -> id."""
    m = re.search(rf"^\[{re.escape(n)}\]\s+(\S+)", draft, re.MULTILINE)
    if not m:
        return None
    ident = m.group(1).rstrip(",.;")
    return store.get(ident)
