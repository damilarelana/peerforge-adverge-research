#!/usr/bin/env python3
"""A deterministic passage scorer for retrieved evidence (GAP-MEM-02).

The retrieval loop ranks *records*; the context assembly (``consume.py``) picks
blocks by evidence level and id. Neither answers "which passage of this record
actually addresses the question". This module does, and it does so without a
model: it splits each record's visible text into sentences, scores every
sentence on question-term coverage plus the same result/measurement markers the
report's sentence picker uses, and keeps the best passage per record.

Three properties make it safe to wire:

* **Default off.** ``retrieval.passage_scorer.enabled`` is absent or false in
  the shipped configuration; ``apply()`` then returns the records it was given
  and ``{"enabled": False}``. A run that never opts in is byte-identical to a
  run before this module existed, and the loop stores no extra key.
* **Bounded.** At most ``MAX_RECORDS`` records are scored, at most
  ``MAX_PASSAGES_PER_RECORD`` passages each, and every stored passage is at
  most ``MAX_PASSAGE_CHARS`` characters. The stored per-record score list is
  capped by ``max_passages``.
* **Fail-closed.** ``apply()`` never raises. A malformed option, a broken
  record or an unexpected scorer defect returns the records unchanged and a
  report with ``reason`` naming the failure; a scorer must never be the reason
  a run fails.

The scorer is called by the loop *before* context assembly and its result is
stored on the session as ``passage_scoring``; ``consume_evidence`` reads that
key when present. No key means the previous ordering, unchanged.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

MAX_RECORDS = 40
MAX_PASSAGES_PER_RECORD = 60
MAX_PASSAGE_CHARS = 600
DEFAULT_MAX_PASSAGES = 12
MAX_STORED_PASSAGES = 40
MIN_PASSAGE_CHARS = 20

_STOPWORDS = frozenset(
    "about above after again against also among because been before being "
    "below between both could does doing down during each from further have "
    "having here into itself more most other over same should some such than "
    "that their them then there these they this those through under until "
    "very were what when where which while with would your the and for are "
    "was were has had not but can may might must shall will".split())

_MARKER = re.compile(
    r"(%|\bCI\b|confidence interval|p\s*[<=>]|hazard ratio|odds ratio|"
    r"reduc|increas|associat|found|showed|demonstrat|conclusion|"
    r"\d+\s*(mg|mcg|g|kg|ml|mmol|days?|weeks?|months?|years?))", re.I)


def _block(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return ((config or {}).get("retrieval") or {}).get("passage_scorer") or {}


def enabled(config: Optional[Dict[str, Any]]) -> bool:
    """The one switch. Anything but a real boolean true keeps the default off."""
    value = _block(config).get("enabled")
    return value is True or (isinstance(value, str)
                             and value.strip().lower() in ("1", "true", "yes", "on"))


def options(config: Optional[Dict[str, Any]]) -> Dict[str, int]:
    """The bounded scorer options. A malformed value falls back, never raises."""
    block = _block(config)

    def number(key: str, default: int, low: int, high: int) -> int:
        try:
            value = int(block.get(key, default))
        except (TypeError, ValueError):
            return default
        return max(low, min(value, high))

    return {"max_passages": number("max_passages", DEFAULT_MAX_PASSAGES, 1,
                                   MAX_STORED_PASSAGES),
            "max_chars": MAX_PASSAGE_CHARS}


def _terms(question: str) -> List[str]:
    """Distinctive question terms, in reading order. Deterministic."""
    out: List[str] = []
    for word in re.findall(r"[a-z0-9][a-z0-9\-]{2,}", str(question or "").lower()):
        if word in _STOPWORDS or word in out:
            continue
        out.append(word)
    return out


def _passages(text: str) -> List[Tuple[str, int, int]]:
    """(passage, start, end) over the record text, bounded and deterministic."""
    out: List[Tuple[str, int, int]] = []
    raw = str(text or "")
    for match in re.finditer(r"[^.!?\n]+(?:[.!?]+|$)", raw):
        chunk = match.group(0)
        body = chunk.strip()
        if len(body) < MIN_PASSAGE_CHARS:
            continue
        start = match.start() + (len(chunk) - len(chunk.lstrip()))
        body = body[:MAX_PASSAGE_CHARS]
        out.append((body, start, start + len(body)))
        if len(out) >= MAX_PASSAGES_PER_RECORD:
            break
    return out


def _record_text(record: Any) -> str:
    """The text a record carries, sections first. Never raises."""
    if isinstance(record, dict):
        sections = record.get("sections")
        text = record.get("text")
    else:
        sections = getattr(record, "sections", None)
        text = getattr(record, "text", None)
    if isinstance(sections, dict):
        for name in ("results", "abstract", "discussion", "conclusion",
                     "methods", "introduction"):
            value = sections.get(name)
            if isinstance(value, str) and value.strip():
                return value
        for value in sections.values():
            if isinstance(value, str) and value.strip():
                return value
    return str(text or "")


def _record_id(record: Any) -> str:
    if isinstance(record, dict):
        return str(record.get("id") or "")
    return str(getattr(record, "id", "") or "")


def _score_passage(terms: Sequence[str], passage: str) -> float:
    """Term coverage plus the report's result/measurement markers. No model."""
    if not terms:
        return 0.0
    lowered = passage.lower()
    coverage = sum(1 for term in terms if term in lowered) / float(len(terms))
    score = coverage * 10.0
    if _MARKER.search(passage):
        score += 2.0
    if re.search(r"\d", passage):
        score += 0.5
    if 80 <= len(passage) <= 320:
        score += 0.5
    return round(score, 6)


def score(question: str, records: Any,
          config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Score the best passage of each record. Never raises.

    Returns ``{"enabled", "scores", "reason", "records_scored", "terms"}``.
    A disabled call returns no scores and the loop stores nothing.
    """
    if not enabled(config):
        return {"enabled": False, "scores": [], "reason": "",
                "records_scored": 0, "terms": []}
    try:
        return _score(question, records, options(config))
    except Exception as exc:  # noqa: BLE001 - a scorer never fails a run
        return {"enabled": True, "scores": [],
                "reason": "scorer_error:%s" % type(exc).__name__,
                "records_scored": 0, "terms": []}


def _score(question: str, records: Any,
           limits: Dict[str, int]) -> Dict[str, Any]:
    terms = _terms(question)
    rows: List[Dict[str, Any]] = []
    for record in list(records or [])[:MAX_RECORDS]:
        record_id = _record_id(record)
        if not record_id:
            continue
        passages = _passages(_record_text(record))
        if not passages:
            continue
        scored = [(_score_passage(terms, body), body, start, end)
                  for body, start, end in passages]
        scored.sort(key=lambda row: (-row[0], row[2]))
        best_score, best_body, best_start, best_end = scored[0]
        if best_score <= 0:
            continue
        rows.append({"source_id": record_id,
                     "score": float(best_score),
                     "passage": best_body,
                     "span": [int(best_start), int(best_end)]})
    rows.sort(key=lambda row: (-row["score"], row["source_id"]))
    rows = rows[:max(1, int(limits.get("max_passages", DEFAULT_MAX_PASSAGES)))]
    return {"enabled": True, "scores": rows, "reason": "",
            "records_scored": len(rows), "terms": terms[:12]}


def apply(question: str, records: Any,
          config: Optional[Dict[str, Any]] = None
          ) -> Tuple[List[Any], Dict[str, Any]]:
    """Order records by best-passage score when enabled; identity otherwise.

    The returned list is always a new list. Disabled (the default) it keeps the
    caller's order exactly, and the report is the two-key ``{"enabled": False}``
    shape the loop uses to decide whether to store anything. Any defect returns
    the caller's records unchanged with a named reason.
    """
    original = list(records or [])
    report = score(question, original, config)
    if not report.get("scores"):
        return original, report
    order = {row["source_id"]: row["score"] for row in report["scores"]}
    position = {id(record): index for index, record in enumerate(original)}
    ordered = sorted(
        original,
        key=lambda record: (
            0 if _record_id(record) in order else 1,
            -order.get(_record_id(record), 0.0),
            position.get(id(record), 0),
        ))
    return ordered, report
