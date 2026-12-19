# adverge/phases/route_plan.py
"""The task route (applicability plan) for the research product.

This is the research edition of the coding route. It records, before the run
spends anything: what kind of task this is, which of *this product's* declared
sources apply, and which work-pattern stages should run. It calls no model and
nothing leaves the repository.

Research is **open-domain**: the product exists to answer questions from the
operator's library and the declared public sources, so an unrecognised subject
is not a mismatch. Only a prompt that matches a declared out-of-domain keyword
(the ``task_kind.out_of_domain_keywords`` block) withholds the product's
sources; ``unknown`` is in-domain. This is the one deliberate difference from
the coding edition, where a product is expected to make code and an unrelated
prompt is outside its domain.

The record is advisory. Refusal is ``task_kind.preflight``'s config choice and
is not made here.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Sequence

PRODUCT = "research"

#: The declared source table. Ids are the closed retrieval vocabulary in
#: ``adverge/retrieval/source_types.py``; ``*`` means the source applies to any
#: intent. Library, web and user documents are the general discovery set.
SOURCES: Sequence[Mapping[str, Any]] = (
    {"id": "library", "label": "The operator's library", "intents": "*", "free": True},
    {"id": "web", "label": "The open web", "intents": "*", "free": True},
    {"id": "user_documents", "label": "The operator's own documents", "intents": "*", "free": True},
    {"id": "academic", "label": "Academic literature", "intents": ("factoid", "comparison", "definition", "explanation", "review", "medical"), "free": True},
    {"id": "biomedical", "label": "Biomedical literature", "intents": ("medical", "review", "comparison", "factoid"), "free": True},
    {"id": "clinical_trials", "label": "Clinical trial registries", "intents": ("medical", "review", "comparison"), "free": True},
    {"id": "regulatory", "label": "Regulatory sources", "intents": ("medical", "definition", "howto"), "free": True},
)

#: The closed intent vocabulary, matching ``retrieval.query_understanding``.
INTENTS = ("factoid", "comparison", "definition", "howto", "explanation",
           "list", "opinion", "creative", "calculation", "code", "medical",
           "review", "navigation")

_INTENT_SIGNALS = (
    ("comparison", r"\b(vs\.?|versus|compare|difference between|better than)\b"),
    ("definition", r"^(what is|what are|define|meaning of|definition of)\b"),
    ("howto", r"^(how (do|does|to|can)|steps to|guide to)\b"),
    ("calculation", r"\b(calculate|compute|how many|how much|convert)\b"),
    ("code", r"\b(code|function|implement|debug|stack trace|refactor|api)\b"),
    ("review", r"\b(literature review|systematic review|meta-?analysis|state of the art|survey)\b"),
    ("list", r"^(list|name|give me \d+|top \d+|examples of)\b"),
    ("opinion", r"\b(should i|is it better|do you think|recommend)\b"),
    ("creative", r"\b(write a|story|poem|screenplay|imagine|premise)\b"),
    ("navigation", r"\b(open|download|install|where is|how do i find)\b"),
    ("medical", r"\b(medical|clinical|patient|diagnosis|therapy|drug|trial|biomedical)\b"),
    ("factoid", r"^(who|when|where|which|whose|whom)\b"),
)


def classify_intent(text: Any) -> str:
    """One bounded intent word, or ``explanation`` when no signal is present."""
    value = str(text or "").lower()
    for name, pattern in _INTENT_SIGNALS:
        if re.search(pattern, value):
            return name
    return "explanation"


def _declared(task_description: Any, config: Any = None) -> Dict[str, Any]:
    from . import task_kind
    return task_kind.classify(task_description, config if config is not None
                              else load_config())


def load_config() -> Dict[str, Any]:
    """This repository's declared config, read once per call.

    A config that cannot be read yields an empty mapping, so the route says
    "unknown" rather than inventing a domain. The route is advisory.
    """
    import json
    import pathlib
    path = pathlib.Path(__file__).resolve().parents[1] / "config.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


#: The clinical/biomedical family is added only on positive medical evidence:
#: a generic comparison must not be answered from PubMed merely because the
#: product can search it (``retrieval/source_types.py`` makes the same rule).
_MEDICAL = re.compile(
    r"\b(medical|clinical|patient|diagnosis|therapy|drug|trial|biomedical|"
    r"disease|health|pubmed)\b", re.I)
_MEDICAL_SOURCES = frozenset(("biomedical", "clinical_trials", "regulatory"))


def _sources(intent: str, in_domain: bool,
             medical: bool = False) -> List[Dict[str, Any]]:
    if not in_domain:
        return []
    rows: List[Dict[str, Any]] = []
    for row in SOURCES:
        source_id = str(row.get("id") or "")
        if source_id in _MEDICAL_SOURCES:
            # Positive medical evidence applies the whole clinical family; the
            # intent only decides the non-medical sources.
            if medical:
                rows.append(dict(row))
            continue
        intents = row.get("intents") or ()
        if intents == "*" or intent in intents or not intents:
            rows.append(dict(row))
    return rows


def _stages(text: Any) -> List[Dict[str, str]]:
    """The work pattern's steps, in order. A catalogue fault is an empty list."""
    try:
        from adverge.orchestration import patterns
        work = patterns.classify_work(text)
        shape = patterns.pattern(work.get("pattern") or work.get("kind"))
        return [{"id": step.id, "label": step.name,
                 "mode": getattr(step, "kind", "")} for step in shape.steps]
    except Exception:  # noqa: BLE001 - a route is evidence, never a gate
        return []


def plan(task_description: Any, config: Any = None,
         intent_hint: str = "", subject_hint: str = "") -> Dict[str, Any]:
    """The route record for one prompt. Pure and total.

    ``intent_hint`` and ``subject_hint`` are the classifier's reading. They may
    narrow the sources and stages; they never turn an out-of-domain prompt into
    an in-domain one.
    """
    declared = _declared(task_description, config)
    domain = str(declared.get("domain") or "")
    kind = str(declared.get("kind") or "unknown")
    out_of_domain = kind == "out_of_domain"
    # Research is open-domain: only the declared out-of-domain set withholds
    # the product's sources. `unknown` still gets the general discovery set.
    in_domain = not out_of_domain
    intent = (intent_hint if intent_hint in INTENTS
              else classify_intent(task_description))
    try:
        from adverge.orchestration import patterns
        work = patterns.classify_work(task_description)
    except Exception:  # noqa: BLE001
        work = {"kind": "general", "pattern": "general", "confidence": 0.0}
    medical = (intent == "medical"
               or bool(_MEDICAL.search(str(task_description or ""))))
    sources = _sources(intent, in_domain, medical)
    stages = _stages(task_description)
    if out_of_domain:
        note = ("This prompt is outside %s's declared domain; no declared source "
                "is applicable. The answer must name that mismatch rather than "
                "dress another domain's sources as evidence." % (PRODUCT,))
    elif not sources:
        note = "No declared source matches this intent; the run records that fact."
    else:
        note = ("%d declared source(s) apply to a %s task in %s."
                % (len(sources), intent, PRODUCT))
    return {
        "domain": domain,
        "product": PRODUCT,
        "kind": kind,
        "in_domain": in_domain,
        "out_of_domain": out_of_domain,
        "confidence": declared.get("confidence") or "low",
        "matched": list(declared.get("matched") or []),
        "intent": intent,
        "subject": str(subject_hint or "general")[:40],
        "work_kind": work.get("kind"),
        "pattern": work.get("pattern"),
        "pattern_confidence": work.get("confidence"),
        "sources": [str(row.get("id")) for row in sources],
        "source_detail": sources,
        "stages": stages,
        "note": note,
    }


__all__ = ["PRODUCT", "SOURCES", "INTENTS", "classify_intent", "load_config",
           "plan"]
