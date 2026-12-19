# adverge/retrieval/source_router.py
"""Dynamic source routing: use every *applicable* source, and never a source
that only exists because the question was ambiguous.

This is a decision layer, not the complete tool portfolio controller: it selects
source *types*, and `tool_router.py` maps those types to tools. The target
design (capability registry, cheap-first cascade, entity/sense probes,
coverage/budget policy, contextual-bandit calibration) is specified in
`docs/handoffs/ADVERGE_MEDIA_CONJECTURE_HANDOFF.md` §3.7 and tasks R6–R12.

It does not write claims and it does not choose a model provider; it answers one
bounded question before retrieval:

    Given this wording, which source domains are plausible, and how wide must
    the search be?

Three outcomes:

* ``focused`` — one domain is clear (e.g. a randomised-drug question): use that
  domain's sources plus the general discovery pair.
* ``broad`` — more than one plausible domain, or the wording identifies an
  entity whose context is unclear: use the discovery pair plus every domain
  whose evidence score is non-zero.
* ``all`` — explicit ambiguity (multiple named senses/domains): every
  *non-medical* source type. A pop-culture or place name must not be answered
  from PubMed merely because the wording could mean several things.

The medical family (`biomedical`, `clinical_trials`, `regulatory`) is a
*positive* selection: it is added only when the wording carries medical
evidence, or the deterministic classifier named the biomedical domain. This is
the rule that stops the system from overfitting every prompt to medicine: an
ambiguous question widens discovery, not the medical literature.

The private shelf is never included automatically: it is an explicit operator
selection, not a public source. Paid/keyed providers are never selected here;
availability is the registry's gate.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

#: Public/external source types. `library`/`user_documents` are deliberately
#: absent: the user's own shelf is opt-in, never an automatic fan-out.
EXTERNAL_SOURCE_TYPES = ("web", "academic", "biomedical", "clinical_trials",
                         "regulatory")

#: The discovery pair every external question may use. A general question is
#: answered from here; it is not a fallback but the correct literature for
#: culture, sport, history, software and consumer questions.
DISCOVERY_TYPES = ("web", "academic")

#: The sources that only make sense when the subject is medicine. Kept as one
#: tuple so "did the route include medicine?" is one test, not three.
MEDICAL_TYPES = ("biomedical", "clinical_trials", "regulatory")

#: Source types that make sense for each domain when the context is clear.
#: `regulatory` is the FDA/EMA label source, so it belongs to biomedical
#: questions only — a legal question is not a drug-label question.
DOMAIN_TYPES: Dict[str, List[str]] = {
    "general": ["web", "academic"],
    "humanities": ["web", "academic"],
    "culture": ["web", "academic"],
    "sports": ["web", "academic"],
    "social_science": ["web", "academic"],
    "business": ["web", "academic"],
    "legal": ["web", "academic"],
    "computer_science": ["web", "academic"],
    "engineering": ["web", "academic"],
    "biomedical": ["web", "academic", "biomedical", "clinical_trials", "regulatory"],
}

#: Wording that makes clinical/regulatory sources applicable inside biomedicine.
_CLINICAL = ("trial", "randomi", "phase", "nct", "patients", "cohort",
             "clinical", "placebo", "efficacy", "safety")
_REGULATORY = ("fda", "ema", "approval", "label", "adverse", "recall",
               "regulat", "guideline", "nice", "who")

#: The deterministic medical floor. This mirrors `plan._BIOMEDICAL` but is kept
#: local so this module can answer "is there medical evidence?" without a second
#: import cycle. It is deliberately narrower than "any word that might appear in
#: a medical paper": "safety" alone, or "treatment of a character", is not
#: evidence that the question is about medicine.
_MEDICAL_EVIDENCE = re.compile(
    r"\b(patient|patients|clinical|trial|randomi[sz]ed|placebo|dose|dosing|"
    r"drug|pharmaco|therapy|treatment\s+(?:of|for)\s+[a-z]|disease|syndrome|"
    r"cancer|tumou?r|cardio|cardiovascular|diabet|obesity|semaglutide|"
    r"metformin|statin|vaccine|cohort|mortality|morbidity|efficacy|"
    r"adverse|diagnos|glp-?1|agonist|heart\s+failure|stroke|mace|insulin|"
    r"hba1c|ldl|blood\s+pressure|hypertension|renal|kidney|biomedical|"
    r"in\s+vivo|in\s+vitro|organoid|protein|enzyme|gene\s+expression|"
    r"covid|sars-cov-2|hiv|influenza|oncology|neurolog|psychiatr|openfda|"
    r"pacemaker|catheter|medical\s+device)\b", re.I)

#: A strong signal is enough on its own; a weak one needs a second hit. The
#: split matters because "protein" appears in a nutrition question and
#: "safety" appears in almost every engineering question.
_STRONG_MEDICAL = re.compile(
    r"\b(clinical\s+trial|randomi[sz]ed|placebo|semaglutide|metformin|statin|"
    r"vaccine|covid|sars-cov-2|hiv|influenza|oncology|chemotherapy|"
    r"in\s+vivo|in\s+vitro|organoid|patients?|diagnosis|prognosis|"
    r"cardiology|oncology|nephrology|hepatology|pharmacokinetics?|"
    r"openfda|pacemaker|catheter)\b", re.I)


def _has_any(text: str, words: Sequence[str]) -> bool:
    # Word boundaries matter: "ema" is a substring of "semaglutide", and "who"
    # appears inside ordinary words. A regulatory source must not be selected
    # merely because a drug name contains a three-letter agency abbreviation.
    return any(re.search(r"\b" + re.escape(word), text) for word in words)


def _unique(values: Iterable[str]) -> List[str]:
    out: List[str] = []
    for value in values:
        if value and value not in out:
            out.append(value)
    return out


def _identity_question(question: str) -> bool:
    text = (question or "").strip().lower()
    return bool(re.match(r"^(who|what|tell me about|biography|meaning of|"
                         r"definition of)\b", text))


def medical_evidence(question: str, category: str = "general") -> Dict[str, Any]:
    """Is there positive evidence this question is about medicine?

    Returns ``{"floor": bool, "strong": bool, "hits": [term, ...]}``. The
    medical *floor* is a category explicitly declared medical, one strong term,
    or two distinct general medical terms. One weak hit is not a floor: that is
    exactly the overfit that sent "Garou versus Saitama" to PubMed.
    """
    text = (question or "").lower()
    hits = _unique(match.group(0).lower()
                   for match in _MEDICAL_EVIDENCE.finditer(text))
    strong = bool(_STRONG_MEDICAL.search(text))
    declared = str(category or "").lower() in (
        "medical", "biomedical", "cardiology", "oncology", "pharma")
    return {"floor": bool(declared or strong or len(hits) >= 2),
            "strong": strong, "declared": declared, "hits": hits}


def _senses_from(answer: Mapping[str, Any], question: str = "") -> List[Dict[str, str]]:
    """A sense is a *distinct* reading, not the question echoed back.

    The local classifier sometimes returns the whole question as each sense's
    label with a different domain. That is not evidence of ambiguity; it is one
    reading mislabelled three times. Accepting it made every such question fan
    out to every source, including medicine. A label equal to the question, to
    another label, or empty is dropped.
    """
    rows = answer.get("senses")
    if not isinstance(rows, list):
        return []
    clean: List[Dict[str, str]] = []
    question_key = re.sub(r"\W+", " ", (question or "").lower()).strip()
    seen = set()
    for row in rows[:6]:
        if isinstance(row, str):
            label, domain = row[:120], ""
        elif isinstance(row, Mapping):
            label = str(row.get("label") or row.get("sense") or "").strip()[:120]
            domain = str(row.get("domain") or "").strip().lower()
        else:
            continue
        key = re.sub(r"\W+", " ", label.lower()).strip()
        if not key or key == question_key or key in seen:
            continue
        seen.add(key)
        clean.append({"label": label, "domain": domain})
    return clean


def route(deterministic: Mapping[str, Any], answer: Optional[Mapping[str, Any]] = None,
          question: str = "",
          medical_floor: Optional[bool] = None) -> Dict[str, Any]:
    """Combine the deterministic floor with the local classifier's answer.

    The model may widen the discovery route and may correctly identify
    ambiguity; it may not add the medical literature without a medical signal,
    and it may not remove the deterministic biomedical/clinical floor. Missing
    model fields are not treated as an ambiguity claim.
    """
    base_types = _unique(str(t) for t in (deterministic.get("source_types") or []))
    domain = str((answer or {}).get("domain") or deterministic.get("domain") or "general")
    confidence = 0.0
    try:
        confidence = float((answer or {}).get("confidence") or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    senses = _senses_from(answer or {}, question)
    model_ambiguous = bool((answer or {}).get("ambiguous"))
    model_coverage = str((answer or {}).get("coverage") or "").strip().lower()
    medical = medical_evidence(question, str(deterministic.get("category") or "general"))
    if medical_floor is None:
        medical_floor = bool(medical["floor"] or
                             str(deterministic.get("domain") or "") == "biomedical")
    # Ambiguity is two *distinct* readings in two *distinct* domains. One label
    # repeated with different domains is one reading, not three.
    sense_domains = {row.get("domain") for row in senses if row.get("domain")}
    distinct_labels = {row["label"].lower() for row in senses}
    genuine_ambiguity = (len(distinct_labels) >= 2 and len(sense_domains) >= 2)
    domains = set(sense_domains)
    if domain:
        domains.add(domain)
    if genuine_ambiguity:
        coverage = "all"
    elif model_ambiguous or model_coverage in ("all", "broad"):
        # The classifier said "unsure" but did not name two distinct readings.
        # Widen discovery rather than claiming a multi-sense ambiguity that the
        # evidence does not support; the medical family still needs evidence.
        coverage = "broad"
    elif _identity_question(question) and confidence and confidence < 0.6:
        coverage = "all"
    elif _identity_question(question) and not answer:
        # No local model: an identity question with no domain keyword has no
        # defensible single literature. Widen discovery rather than guess.
        coverage = "all"
    else:
        coverage = "focused"

    applied: List[str] = []
    if coverage in ("all", "broad"):
        plausible = [d for d in domains if d] or ["general"]
        types: List[str] = []
        for name in plausible:
            types.extend(DOMAIN_TYPES.get(name) or DOMAIN_TYPES["general"])
        # Discovery is always applicable; a domain table that forgot the pair
        # (e.g. a new domain) still gets a usable route.
        types.extend(DISCOVERY_TYPES)
        # Breadth is not a licence to ignore the wording: a clinical type needs
        # a clinical signal and a regulatory type needs a regulator/drug signal,
        # exactly as in the focused branch. An explicit operator selection is
        # re-added below and is never filtered.
        if medical_floor:
            text = (question or "").lower()
            if not _has_any(text, _CLINICAL):
                removed = [t for t in types if t == "clinical_trials"]
                types = [t for t in types if t != "clinical_trials"]
                if removed:
                    applied.append("clinical sources withheld: no trial wording")
            if not _has_any(text, _REGULATORY):
                removed = [t for t in types if t == "regulatory"]
                types = [t for t in types if t != "regulatory"]
                if removed:
                    applied.append("regulatory sources withheld: no regulator wording")
        if not medical_floor:
            removed = [t for t in types if t in MEDICAL_TYPES]
            types = [t for t in types if t not in MEDICAL_TYPES]
            if removed:
                applied.append("medical sources withheld from a non-medical route")
        reason = ("multiple plausible interpretations" if coverage == "all"
                  else "classifier unsure: discovery widened, medical sources "
                       "would need evidence")
    else:
        types = list(DOMAIN_TYPES.get(domain) or DOMAIN_TYPES["general"])
        # Keep the deterministic floor (e.g. clinical/regulatory words) even if
        # the model chose a narrower domain.
        types = _unique(types + base_types)
        text = (question or "").lower()
        if "biomedical" in types:
            if not _has_any(text, _CLINICAL) and "clinical_trials" in types:
                # A clinical type is applicable only when the wording names a
                # clinical/trial signal, not merely because the domain is bio.
                types = [t for t in types if t != "clinical_trials"]
            if not _has_any(text, _REGULATORY) and "regulatory" in types:
                types = [t for t in types if t != "regulatory"]
        reason = "one clear domain: " + domain

    if not medical_floor:
        # One rule for every branch: no positive medical evidence, no medical
        # sources. The model cannot add them by naming a biomedical sense.
        removed = [t for t in types if t in MEDICAL_TYPES]
        types = [t for t in types if t not in MEDICAL_TYPES]
        if removed:
            applied.append("medical sources withheld: no medical evidence in the question")
    # Never silently downgrade an explicit biomedical/clinical/regulatory floor.
    types = _unique(types + [t for t in base_types if t in EXTERNAL_SOURCE_TYPES
                             and (t not in MEDICAL_TYPES or medical_floor)])
    if not types:
        types = list(DISCOVERY_TYPES)
    # The executor the understanding named. It rides the route so the task plan
    # and the console read one value; an older model leaves it at "research".
    # Named `executor`, never `task_kind`: the phases/task_kind module already
    # owns that word for the product's in/out-of-domain gate.
    executor = str((answer or {}).get("executor") or "").strip().lower()
    if executor not in ("research", "simulation", "code", "writing"):
        executor = "research"
    return {
        "domain": domain,
        "coverage": coverage,
        "executor": executor,
        "ambiguous": coverage == "all",
        "senses": senses,
        "confidence": round(max(0.0, min(1.0, confidence)), 3),
        "source_types": sorted(types),
        "reason": reason,
        "method": "local_model" if answer else "keyword",
        "medical_floor": bool(medical_floor),
        "medical_evidence": medical["hits"],
        "applied": applied,
    }
