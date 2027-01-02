# adverge/retrieval/prompt_optimizer.py
"""The post-literature scope review (PART 385).

The operator's request is written before the run knows what the literature
actually contains. This step reads the records the run acquired and writes a
bounded, deterministic review of the scope, the evidence depth and the terms
the sources agree on. It is not a model call: every field is a count or a token
taken from a retrieved record, so the artifact can be reproduced from the
session bytes alone.

The review does not silently rewrite the question or change the fetch budget of
the run that produced it. It records what a *next* run should widen, narrow or
re-ask, and the console prints that recommendation beside the stage that made
it. An operator who accepts it starts a new run with the stated depth; a report
that claims the old run used the new setting would be false.

`adverge/retrieval/loop.py` calls `optimize()` after assessment and before
binding, writes `prompt_optimization.json` beside the session, and stores the
same object under `session["prompt_optimization"]`. The module performs no I/O
beyond one atomic JSON write.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SCHEMA_VERSION = 1
ARTIFACT_NAME = "prompt_optimization.json"
MAX_FOCUS_TERMS = 12
MAX_TERM_CHARS = 40

_STOPWORDS = frozenset("""
a about above after again against all also am an and any are aren't as at be
because been before being below between both but by can cannot could did do does
doing down during each few for from further had has have having he her here hers
herself him himself his how i if in into is it its itself just me more most my
myself no nor not now of off on once only or other ought our ours ourselves out
over own same she should so some such than that the their theirs them themselves
then there these they this those through to too under until up very was we were
what when where which while who whom why will with would you your yours yourself
yourselves however therefore thus result results study studies patients group
groups data analysis trial trials showed show found using used among between
""".split())

_WORD = re.compile(r"[A-Za-z][A-Za-z0-9-]{3,}")


def _text(value: Any, limit: int = 4000) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _terms(record: Dict[str, Any]) -> List[str]:
    sections = record.get("sections")
    body = []
    if isinstance(sections, dict):
        body.extend(str(value) for value in sections.values())
    body.append(str(record.get("title") or ""))
    body.append(str(record.get("text") or ""))
    blob = " ".join(body).lower()
    terms: List[str] = []
    for match in _WORD.findall(blob):
        term = match.strip("-")[:MAX_TERM_CHARS]
        if len(term) < 4 or term in _STOPWORDS:
            continue
        if term.isdigit():
            continue
        terms.append(term)
    return terms


def _focus_terms(records: List[Dict[str, Any]], question: str) -> List[str]:
    counts: Dict[str, int] = {}
    for record in records:
        seen = set(_terms(record))
        for term in seen:
            counts[term] = counts.get(term, 0) + 1
    asked = set(_WORD.findall(_text(question).lower()))
    ranked = sorted(
        ((count, term) for term, count in counts.items() if term not in asked),
        key=lambda row: (-row[0], row[1]))
    return [term for count, term in ranked if count > 1][:MAX_FOCUS_TERMS]


def _source_counts(records: List[Dict[str, Any]]) -> Dict[str, int]:
    ok = [row for row in records if str(row.get("verdict") or "") == "ok"]
    return {
        "ok": len(ok),
        "full_text": sum(1 for row in ok if row.get("sections") or row.get("text")),
        "abstract_only": sum(1 for row in ok if not (row.get("sections") or row.get("text"))),
        "retracted": sum(1 for row in ok if row.get("retracted") is True),
        "citation_counts": sum(1 for row in ok if isinstance(row.get("citation_count"), int)),
        "adapters": len({str(row.get("retrieved_by") or "") for row in ok
                         if row.get("retrieved_by")}),
    }


def _unresolved(counts: Dict[str, int], plan: Dict[str, Any]) -> List[str]:
    rows: List[str] = []
    if counts["ok"] == 0:
        rows.append("no_source_survived")
    if counts["full_text"] == 0 and counts["ok"]:
        rows.append("abstract_only")
    if counts["retracted"]:
        rows.append("retractions")
    if counts["citation_counts"] == 0 and counts["ok"]:
        rows.append("citation_count_not_reported")
    if counts["adapters"] <= 1:
        rows.append("single_adapter")
    answers = plan.get("answers") if isinstance(plan.get("answers"), dict) else {}
    if str(answers.get("population") or "any") == "any":
        rows.append("population_not_scoped")
    return rows


def optimize(question: str, plan: Optional[Dict[str, Any]],
             records: Iterable[Any], depth: str = "standard") -> Dict[str, Any]:
    """One bounded review of the scope after the literature was read.

    `records` is the session's stored list (dicts) or `SourceRecord` objects.
    A record that cannot be read is skipped; it never invents a source count.
    """
    rows: List[Dict[str, Any]] = []
    for raw in records or []:
        if isinstance(raw, dict):
            rows.append(raw)
        elif is_dataclass(raw):
            rows.append(asdict(raw))
    plan = plan if isinstance(plan, dict) else {}
    answers = plan.get("answers") if isinstance(plan.get("answers"), dict) else {}
    counts = _source_counts(rows)
    focus = _focus_terms(rows, question)
    current_depth = str(depth or answers.get("depth") or "standard")
    recommended = "deep" if counts["ok"] and counts["full_text"] < 3 else current_depth
    status = "completed" if counts["ok"] else "insufficient_evidence"
    note = (
        "Deterministic review of the records this run acquired. It does not "
        "change this run's budget or question; recommended_depth applies to a "
        "new run if the operator accepts it.")
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": time.time(),
        "question": _text(question),
        "scope": _text(answers.get("scope") or question),
        "plan_version": plan.get("version"),
        "status": status,
        "source_counts": counts,
        "focus_terms": focus,
        "recommended_depth": recommended,
        "recommended_source_types": sorted(
            {str(row.get("retrieved_by") or "") for row in rows
             if row.get("retrieved_by") and str(row.get("verdict") or "") == "ok"}),
        "unresolved": _unresolved(counts, plan),
        "note": note,
    }


def write(task_dir: Path | str, document: Dict[str, Any]) -> Path:
    """Write the review beside the session, atomically."""
    path = Path(task_dir) / ARTIFACT_NAME
    tmp = path.with_suffix(path.suffix + ".tmp.%d" % os.getpid())
    tmp.write_text(json.dumps(document, indent=2, sort_keys=True),
                   encoding="utf-8")
    os.replace(tmp, path)
    return path


def load(task_dir: Path | str) -> Optional[Dict[str, Any]]:
    try:
        value = json.loads((Path(task_dir) / ARTIFACT_NAME).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None
