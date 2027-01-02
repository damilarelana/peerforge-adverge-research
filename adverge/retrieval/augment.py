# adverge/retrieval/augment.py
from typing import Dict, List


BASE_ROUND1_WEIGHTS: Dict[str, float] = {
    "europe_pmc": 1.0, "pubmed": 1.0, "openalex": 0.6, "crossref": 0.2,
    "clinical_trials": 0.5, "openfda": 0.3, "deepseek_search": 1.0,
    "wikipedia": 1.0,
    "library": 1.0,
}

ROUND3_AUGMENT: Dict[str, List[str]] = {
    "refutation_empty": ["no effect", "failed to replicate", "non-significant"],
    "grounding_blocked": ["retraction", "erratum", "correction"],
    "budget_halted": [],          # budget does not change the query
    "timeout": [],
    "corrupt_session": [],
    "locked": [],
    "blind_spot": ["no effect", "failed to replicate"],
    "no_viable_path": [],
}


def round1_weights(category: str, magero_phase: str, observatory) -> Dict[str, float]:
    w = dict(BASE_ROUND1_WEIGHTS)
    if magero_phase != "informed":
        return w
    if not getattr(observatory, "enabled", True):
        # A disabled Observatory contributes no pattern; base weights stand.
        return w
    top = observatory.patterns_for(category=category, k=3)
    for entry in top:
        adapter = entry["adapter"]
        if adapter not in w:
            continue
        # boost by ratio of high-quality hits to total hits, capped at +100%
        boost = min(1.0, entry.get("high_quality", 0) / max(1, entry.get("count", 1)))
        w[adapter] *= (1.0 + boost)
    m = max(w.values()) or 1.0
    return {k: v / m for k, v in w.items()}


def _failure_type(blind_spot_warning) -> str:
    """The warning is a region dict, a list of regions, or the human message.

    `pre_generate` used to store the message string while `round3_queries`
    indexed it as a list of dicts, which raised `AttributeError` on the first
    run that actually had a blind spot. One normaliser removes the mismatch.
    """
    if isinstance(blind_spot_warning, dict):
        return str(blind_spot_warning.get("failure_type", "") or "")
    if isinstance(blind_spot_warning, list) and blind_spot_warning:
        first = blind_spot_warning[0]
        if isinstance(first, dict):
            return str(first.get("failure_type", "") or "")
    if isinstance(blind_spot_warning, str):
        for key in ROUND3_AUGMENT:
            if key in blind_spot_warning:
                return key
    return ""


def round3_queries(base_queries: List[str],
                   blind_spot_warning) -> List[str]:
    """Refutation queries for round 3 — always different from round 1.

    The earlier draft returned the round-1 queries unchanged when there was no
    blind-spot warning. The cache then answered every round-3 request with the
    round-1 result, so the "mandatory refutation round" searched for the same
    thing twice and reported `done_no_contrary` about evidence it had never
    looked for. Every round 3 now carries the disconfirming terms; a blind-spot
    region adds its own on top.
    """
    terms = list(ROUND3_AUGMENT["refutation_empty"])
    for term in ROUND3_AUGMENT.get(_failure_type(blind_spot_warning), []):
        if term not in terms:
            terms.append(term)
    suffix = " OR " + " OR ".join(terms)
    return [q + suffix for q in base_queries]
