# adverge/retrieval/direct_answer.py
"""The naked-model floor for a run whose sources did not answer the question.

Research's contract is that every published paragraph is grounded in a retrieved
record. That contract is right, and it is also why a run that retrieved the
wrong records used to publish "No relevant material" (or worse, a paragraph
about the wrong subject) instead of an answer. The operator's rule for this pass
is narrower and useful:

    The worst answer the workflow gives must be no worse than sending the
    question directly to the model it would have used.

So when the grounded answer is empty, or when the question's own terms do not
appear in the claims the run selected, this module asks the routed model
directly and labels the result for what it is: **ungrounded**. It never writes a
claim, it never touches the report's claim table, and it is cached beside the
session so the same run pays for it once.

The overlap test is deterministic: the question's content words and named
entities are looked up in the selected claims and their source titles. A run
whose claims share no term with the question is not a grounded answer, however
well-formed its paragraphs are.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

SCHEMA_VERSION = 1
ARTIFACT = "direct_answer.json"
MAX_CLAIMS = 40
MIN_OVERLAP = 0.34
STOP = frozenset("""
a about above after again against all also am an and any are aren't as at be
because been before being below between both but by can cannot could did do does
doing down during each few for from further had has have having he her here hers
himself his how i if in into is it its itself just me more most my myself no nor
not now of off on once only or other ought our ours ourselves out over own same
she should so some such than that the their theirs them themselves then there
these they this those through to too under until up very was we were what when
where which while who whom why will with would you your yours yourself
yourselves summary overview explanation describe tell give please
""".split())

SYSTEM = (
    "You answer the question directly for a general reader. You have no retrieved "
    "sources for this answer: say what you are confident about, and name what is "
    "uncertain or needs a source. Do not invent citations, statistics or quotes. "
    "Be concise; the reader may see this as the fallback answer."
)


def _words(text: Any) -> List[str]:
    out: List[str] = []
    for word in re.findall(r"[A-Za-z][A-Za-z0-9'’-]{2,}", str(text or "").lower()):
        if word in STOP or word in out:
            continue
        out.append(word)
    return out


def _entities(question: str) -> List[str]:
    found: List[str] = []
    for match in re.finditer(r"\b([A-Z][A-Za-z0-9'’-]+(?:\s+[A-Z][A-Za-z0-9'’-]+)*)",
                             str(question or "")):
        value = match.group(1).strip().lower()
        if value and value not in found:
            found.append(value)
    return found


def overlap(question: str, claims: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """How much of the question's own vocabulary the selected claims contain."""
    terms = _entities(question) + [word for word in _words(question)
                                   if word not in _entities(question)]
    if not terms:
        return {"score": 1.0, "matched": [], "terms": []}
    blob = " ".join(
        str(row.get("text") or "") + " " + str(row.get("source_title") or "")
        for row in claims[:MAX_CLAIMS]).lower()
    matched = [term for term in terms if term in blob]
    return {"score": round(len(matched) / len(terms), 3),
            "matched": matched, "terms": terms}


def needed(question: str, claims: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """``{needed, reason, overlap}``. A run with no claims always needs the floor."""
    if not list(claims):
        return {"needed": True, "reason": "no_claims",
                "overlap": {"score": 0.0, "matched": [], "terms": _words(question)}}
    measured = overlap(question, claims)
    if measured["score"] < MIN_OVERLAP:
        return {"needed": True, "reason": "claims_do_not_share_the_question",
                "overlap": measured}
    # A shared adjective ("cosmic") is not coverage of the named subject. When
    # the question names entities, the claims must name most of their content
    # tokens too, or the grounded report is about something else and the
    # labelled direct answer is the honest floor.
    entity_terms = []
    for phrase in _entities(question):
        for word in re.findall(r"[A-Za-z][A-Za-z0-9'’-]{2,}", phrase):
            lowered = word.lower()
            if lowered not in STOP and lowered not in entity_terms:
                entity_terms.append(lowered)
    if entity_terms:
        blob = " ".join(
            str(row.get("text") or "") + " " + str(row.get("source_title") or "")
            for row in list(claims)[:MAX_CLAIMS]).lower()
        covered = [term for term in entity_terms if term in blob]
        if len(covered) / float(len(entity_terms)) < 0.5:
            return {"needed": True,
                    "reason": "claims_do_not_cover_question_entities",
                    "overlap": measured,
                    "entity_terms": entity_terms,
                    "entity_covered": covered}
    return {"needed": False, "reason": "", "overlap": measured}


def _route(config: Optional[Mapping[str, Any]]):
    from . import synthesize
    record, provider_id, model = synthesize.route_for(config or {})
    return record, provider_id, model


def build(task_dir: Optional[Path], question: str,
          config: Optional[Mapping[str, Any]] = None, *,
          force: bool = False, client=None) -> Optional[Dict[str, Any]]:
    """Ask the routed model directly; cache beside the session. Never raises.

    Returns the record (``grounded: false``) or ``None`` with no route. The
    record names the provider and model so the console can say who answered and
    that no source backs it.
    """
    from adverge.inference import chat

    directory = Path(task_dir) if task_dir else None
    path = (directory / ARTIFACT) if directory else None
    if path is not None and path.is_file() and not force:
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("text"):
                return cached
        except (OSError, ValueError):
            pass
    record, provider_id, model = _route(config)
    if record is None:
        return None
    from . import synthesize as synthesis

    api_key = synthesis.synthesis_key_for(record)
    if record.get("key_required", True) and not api_key:
        return None
    sink = client or chat.complete
    started = time.monotonic()
    try:
        completion = sink(
            record,
            "Question: %s\n\nAnswer it directly. Name anything you are not "
            "confident about; do not invent citations." % str(question or "")[:4000],
            system=SYSTEM, model=model, api_key=api_key, max_tokens=1500,
            temperature=0.2,
            timeout=float(((config or {}).get("retrieval") or {})
                          .get("direct_answer", {}).get("timeout_seconds", 90)),
            json_object=False)
    except Exception as exc:  # noqa: BLE001 - a fallback that fails is recorded
        payload = {"schema_version": SCHEMA_VERSION, "status": "failed",
                   "reason": "%s: %s" % (type(exc).__name__, exc),
                   "provider_id": provider_id, "model": model,
                   "grounded": False, "text": "", "built_at": time.time()}
        _write(path, payload)
        return None
    text = str((completion or {}).get("text") or "").strip()
    if not text:
        return None
    payload = {
        "schema_version": SCHEMA_VERSION,
        "status": "ok",
        "grounded": False,
        "basis": "direct_model",
        "question": str(question or "")[:4000],
        "text": text,
        "provider_id": provider_id,
        "model": str((completion or {}).get("model") or model),
        "duration_ms": round((time.monotonic() - started) * 1000),
        "note": ("This answer is not grounded in the run's retrieved sources. "
                 "It is the direct-model floor: the same answer a naked model "
                 "call would give, labelled as such."),
        "built_at": time.time(),
    }
    _write(path, payload)
    return payload


def _write(path: Optional[Path], payload: Mapping[str, Any]) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(dict(payload), indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        return


def maybe(task_dir: Optional[Path], question: str,
          report: Optional[Mapping[str, Any]],
          config: Optional[Mapping[str, Any]] = None, *,
          client=None) -> Dict[str, Any]:
    """``{needed, reason, overlap, answer}`` for a report; cached when built."""
    claims = list((report or {}).get("claim_source_map") or [])
    decision = needed(question, claims)
    decision["answer"] = None
    if not decision["needed"]:
        return decision
    cached = (Path(task_dir) / ARTIFACT) if task_dir else None
    if cached is not None and cached.is_file():
        try:
            payload = json.loads(cached.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                decision["answer"] = payload if payload.get("text") else None
                return decision
        except (OSError, ValueError):
            pass
    decision["answer"] = build(task_dir, question, config, client=client)
    return decision


__all__ = ["ARTIFACT", "MIN_OVERLAP", "overlap", "needed", "build", "maybe"]
