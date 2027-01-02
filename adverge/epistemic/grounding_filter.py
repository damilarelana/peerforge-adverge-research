# adverge/epistemic/grounding_filter.py — v9.6 PART 288 (INV-5011..5020), extended
"""
Epistemic Grounding Filter — extends CVAL-1..4 with an evidence-citation
requirement, and adds a literature-aware tier.

Self-contained. FREEZE-1: read-only wrapper on critique output; never modifies
GENERATE / CRITIQUE / REVISE / VERIFY.

Additive extension (PART 339): a new tier `unverified` and a store-aware
classifier. The legacy tuple surface is preserved for its existing callers, and
the permissive fallback is removed: an objection that matches no marker is no
longer called `grounded`.
"""
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Grounded evidence markers — an objection must cite at least one of these to be
# GROUNDED. This list is the PART 288 list, unchanged; the code-marker test in
# `classify_objection_grounded` uses it plus the invariant/marker additions.
GROUNDED_MARKERS = [
    r"line\s+\d+",                    # line reference (already CVAL-1)
    r"test_[a-zA-Z0-9_]+\s+failed",   # failing test name
    r"FAILED\s+test",                 # pytest output
    r"AssertionError",                # test assertion
    r"CVE-\d{4}-\d+",                 # real CVE
    r"CONST-\d+",                     # constraint ID
    r"INV-\d+",                       # invariant ID
    r"CHK-\d+",                       # check ID
    r"PART\s+\d+",                    # Part reference
    r"task\.md\s+Section\s+\d",       # spec section reference
    r"reproduces\s+with",             # reproduction citation
    r"see\s+file\s+\S+:\d+",          # file:line pointer
    r"§\d+(?:\.\d+)*",                # section pointer
]

# Hypothetical-only markers — if an objection has these and NO grounded markers,
# it is HYPOTHETICAL.
HYPOTHETICAL_MARKERS = [
    r"could\s+(?:happen|fail|break)",
    r"might\s+(?:happen|fail|break)",
    r"should\s+probably",
    r"may\s+lead\s+to",
    r"potentially",
    r"in\s+theory",
    r"it\s+is\s+possible\s+that",
    r"generally\s+speaking",
    r"best\s+practice\s+would\s+suggest",
]

# Over-engineering markers — a REVISE round that adds these without a grounded
# objection is flagged.
OVER_ENGINEERING_MARKERS = [
    r"defensive",
    r"redundant\s+check",
    r"additional\s+validation",
    r"extra\s+guard",
    r"belt\s+and\s+braces",
    r"just\s+in\s+case",
    r"future[-\s]proof",
]

# A literature marker is an identifier or a URL. The tier depends on whether the
# store can resolve it — not on whether the string is well-formed.
_LIT_MARKERS = re.compile(r"(doi:[^\s\"'<>]+|pmid:\d+|pmcid:PMC\d+|arxiv:[\w.\-]+)")
_URL_MARKER = re.compile(r"https?://[^\s\"'<>]+")

TIERS = ("grounded", "unverified", "hypothetical", "malformed")
BLOCKING_TIERS = frozenset({"grounded", "malformed"})  # unverified never blocks


def _extract_identifier(text: str) -> Optional[str]:
    m = _LIT_MARKERS.search(text)
    if m:
        return m.group(1)
    m = _URL_MARKER.search(text)
    return m.group(0) if m else None


def _span_matches(record, evidence: str) -> bool:
    """The claim's evidence must appear in the record's text.

    `evidence` is the string the classifier already resolved from
    `evidence`/`quote`/`claim`/`suggestion`/`text`. Reading `objection["evidence"]`
    a second time inside this helper meant a claim passed as `claim` could
    never be grounded, whatever its span said. `record` is duck-typed (any
    object with `sections` and `text`), so this module imports nothing from
    `adverge.retrieval` (INV-5799)."""
    quote = (evidence or "").strip()
    if not quote:
        return False
    for section in (getattr(record, "sections", {}) or {}).values():
        if quote in section:
            return True
    return quote in (getattr(record, "text", "") or "")


def classify_objection_grounded(
    objection: Dict,
    store: Optional[Dict[str, object]] = None,
) -> Dict:
    """Return {'tier': one of TIERS, 'reason': str, 'blocks': bool}.

    Precedence:
      1. malformed   — not a dict
      2. grounded    — a code marker, OR a citation that resolves AND matches
      3. unverified  — any literature/URL marker that does not resolve, or none
      4. hypothetical— no evidence and hypothetical language
    """
    if not isinstance(objection, dict):
        return {"tier": "malformed", "reason": "not_a_dict",
                "blocks": True}

    evidence = (objection.get("evidence", "")
                or objection.get("quote", "")
                or objection.get("claim", "")
                or objection.get("suggestion", "")
                or objection.get("text", "") or "")

    # 1. code marker — always grounded
    if any(re.search(p, evidence, re.IGNORECASE) for p in GROUNDED_MARKERS):
        return {"tier": "grounded", "reason": "code_marker", "blocks": True}

    # 2. literature citation
    ident = objection.get("source") or _extract_identifier(evidence)
    if ident is not None:
        if store is None:
            return {"tier": "unverified",
                    "reason": f"no_store_to_resolve:{ident}", "blocks": False}
        record = store.get(ident)
        if record is None and ident.startswith("http"):
            record = next((r for r in store.values()
                           if getattr(r, "source_url", "") == ident
                           or getattr(r, "url", "") == ident), None)
        if record is None:
            return {"tier": "unverified",
                    "reason": f"unresolved:{ident}", "blocks": False}
        if getattr(record, "verdict", "ok") != "ok":
            return {"tier": "unverified",
                    "reason": f"record_not_ok:{ident}", "blocks": False}
        if not _span_matches(record, evidence):
            return {"tier": "unverified",
                    "reason": f"span_mismatch:{ident}", "blocks": False}
        return {"tier": "grounded", "reason": "citation_resolved", "blocks": True}

    # 3. hypothetical language with nothing behind it
    if any(re.search(p, evidence, re.IGNORECASE) for p in HYPOTHETICAL_MARKERS):
        return {"tier": "hypothetical", "reason": "no_evidence", "blocks": False}
    # An empty claim is not hypothetical: there is no claim to classify, and
    # the honest tier for "nothing was cited" is `unverified` (E25).
    if not evidence:
        return {"tier": "unverified", "reason": "no_evidence", "blocks": False}

    # 4. no marker, no citation — unverified (the permissive fallback is deleted)
    return {"tier": "unverified", "reason": "no_marker_no_citation",
            "blocks": False}


def classify_objection(obj: Dict) -> Tuple[str, str]:
    """The PART 288 surface, kept: returns (tier, reason).

    The permissive fallback is removed: an unmatched objection is `unverified`,
    which is reported and does not block. `filter_critique` counts it.
    """
    verdict = classify_objection_grounded(obj, store=None)
    tier = verdict["tier"]
    # The legacy vocabulary had three tiers; map the new store-less `unverified`
    # to itself, and keep `grounded`/`hypothetical`/`malformed` as before.
    if not isinstance(obj, dict):
        return "malformed", verdict["reason"]
    if tier in ("grounded", "hypothetical"):
        return tier, verdict["reason"]
    return "unverified", verdict["reason"]


def filter_critique(critique_path: Path, out_path: Path = None) -> Dict:
    """Annotate each objection with its tier and reason.

    INV-5011: grounded objections block convergence; hypothetical and
    unverified do not. INV-5012: every objection is annotated; nothing is
    silently dropped.
    """
    data = json.loads(critique_path.read_text(encoding="utf-8"))
    objections = data.get("objections", [])
    annotated: List[Dict] = []
    counts = {"grounded": 0, "unverified": 0, "hypothetical": 0, "malformed": 0}
    for obj in objections:
        tier, reason = classify_objection(obj)
        counts[tier] = counts.get(tier, 0) + 1
        annotated_obj = dict(obj) if isinstance(obj, dict) else {"evidence": obj}
        annotated_obj["_epistemic_tier"] = tier
        annotated_obj["_epistemic_reason"] = reason
        annotated.append(annotated_obj)
    data["objections"] = annotated
    data["_epistemic_summary"] = counts
    if out_path is None:
        out_path = critique_path
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return counts


def over_engineering_check(revise_diff: str, grounded_count: int) -> Tuple[bool, str]:
    """INV-5013: if a REVISE round adds over-engineering markers and there are
    0 grounded objections, flag for Convergent Review."""
    if grounded_count > 0:
        return False, "grounded objections present; over-engineering check skipped"
    matches = [p for p in OVER_ENGINEERING_MARKERS
               if re.search(p, revise_diff, re.IGNORECASE)]
    if matches:
        return True, f"over-engineering markers without grounded objection: {matches}"
    return False, "no over-engineering signal"
