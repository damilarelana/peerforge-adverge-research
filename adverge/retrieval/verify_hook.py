# adverge/retrieval/verify_hook.py
"""Verify-phase integration. An unsourced claim fails verify.
Additive — the existing verify suite still runs; this adds a gate on top."""
from typing import Dict, List

from .contract import SourceRecord


def verify_unsourced_claims(claims: List[Dict],
                            store: Dict[str, SourceRecord]) -> Dict:
    """Return {'passed': bool, 'unsourced': [...]}. Every claim must classify
    as grounded; anything else is unsourced.

    The epistemic classifier is imported at call time. `adverge.epistemic`
    imports nothing from `adverge.retrieval` (it duck-types the record), so
    there is no cycle, and the module-scope graph keeps the one-way rule.
    """
    from ..epistemic.grounding_filter import classify_objection_grounded

    unsourced = []
    for c in claims:
        # A claim that binding already marked entailed/partial and whose
        # source is in the store is sourced by construction; do not ask the
        # text classifier to re-decide what the deterministic binder decided.
        if (c.get("support") in ("entailed", "partial")
                and c.get("source") in store):
            continue
        objection = dict(c)
        objection.setdefault("evidence", c.get("quote") or c.get("claim")
                             or c.get("text") or "")
        verdict = classify_objection_grounded(objection, store=store)
        if verdict["tier"] != "grounded":
            unsourced.append({"claim": (c.get("claim") or c.get("text") or "")[:200],
                              "tier": verdict["tier"],
                              "reason": verdict["reason"]})
    return {"passed": not unsourced, "unsourced": unsourced}
