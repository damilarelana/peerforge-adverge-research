"""Every refusal is a decision with a code, and a decision can be reviewed.

A refusal is the pipeline deciding not to answer. Some of those decisions are
about the *input* (an empty question, a source selection that names nothing) and
cannot be wrong; some are about *content* (no results, no full text) and can be —
the TheoPhysEval finding is exactly this: agents "incorrectly rejected as being
impossible to solve" two problems they could have solved.

Two records make that reviewable:

* `refusals.jsonl` — append-only, one row per refusal, with a code from a **closed
  enum** and `overturnable` derived from the code's kind rather than chosen by the
  caller;
* `refusal_reviews.jsonl` — a later adjudication of one refusal, with the checker
  and the basis. Only a content refusal can be overturned; an input refusal that
  was invalid is not a mistaken decision.

The rate is computed only from reviewed rows. A set with no review is `null` with
`unreviewed` counted — never `0.0`, because "nobody looked" and "none were wrong"
are different facts.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

SCHEMA = "peerforge-refusal/1"
REVIEW_SCHEMA = "peerforge-refusal-review/1"
REFUSALS = "refusals.jsonl"
REVIEWS = "refusal_reviews.jsonl"

#: The closed enum, and the kind each code belongs to. A code outside this map is
#: rejected: an open vocabulary would let a new refusal path appear unrecorded.
CODES: Dict[str, str] = {
    # the input itself was invalid — not a mistaken decision, and not reviewable
    "empty_task": "input",
    "empty_question": "input",
    "source_types_empty": "input",
    "plan_invalid": "input",
    # the run could not operate — a condition, not a judgement about content
    "auto_kill": "operational",
    "internal_error": "operational",
    "locked": "operational",
    "insufficient_budget_for_answer": "operational",
    "all_sources_failed": "operational",
    "blocked": "operational",
    # the run judged the evidence insufficient — a decision that can be wrong
    "no_results": "content",
    "no_full_text": "content",
}

#: The review bases a content refusal can be overturned on.
BASES = ("recovered_by_later_run", "would_have_answered", "criterion_too_strict",
         "source_was_reachable")

#: Only a content refusal is reviewable.
REVIEWABLE = "content"


class RefusalError(ValueError):
    """A refusal or a review this register refuses to write."""


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def kind_of(code: str) -> str:
    kind = CODES.get(str(code or ""))
    if kind is None:
        raise RefusalError("unknown refusal code %r; expected one of %s"
                           % (code, ", ".join(sorted(CODES))))
    return kind


def overturnable(code: str) -> bool:
    """Derived from the code's kind, never passed in by the caller."""
    return kind_of(code) == REVIEWABLE


def record(task_dir: Path | str, code: str, reason: str = "",
           stage: str = "", input_hash: str = "") -> Dict[str, Any]:
    """Append one refusal. The code decides its kind and whether it is reviewable."""
    kind = kind_of(code)
    task_dir = Path(task_dir)
    task_dir.mkdir(parents=True, exist_ok=True)
    at = _now()
    row = {"schema": SCHEMA, "at": at,
           "task_id": task_dir.name or "unknown",
           "stage": str(stage or ""), "code": str(code),
           "reason": str(reason or "")[:400],
           "input_hash": str(input_hash or ""),
           "kind": kind,
           "overturnable": kind == REVIEWABLE}
    row["refusal_id"] = _sha16("|".join([row["task_id"], row["stage"],
                                         row["code"], at]))
    with (task_dir / REFUSALS).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def _read(task_dir: Path, name: str) -> List[Dict[str, Any]]:
    path = Path(task_dir) / name
    if not path.is_file():
        return []
    rows: List[Dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            document = json.loads(line)
        except ValueError as exc:
            raise RefusalError("%s line %d is not JSON: %s"
                               % (path, number, exc))
        if isinstance(document, dict):
            rows.append(document)
    return rows


def read(task_dir: Path | str) -> List[Dict[str, Any]]:
    return _read(Path(task_dir), REFUSALS)


def reviews(task_dir: Path | str) -> List[Dict[str, Any]]:
    return _read(Path(task_dir), REVIEWS)


def adjudicate(task_dir: Path | str, refusal_id: str, verdict: str,
               basis: str, checker: str) -> Dict[str, Any]:
    """Record a review of one refusal.

    A refusal that was not overturnable is refused here: the input was invalid, and
    a review that says so would be reviewing the operator's typo.
    """
    if verdict not in ("correct", "wrong"):
        raise RefusalError("verdict must be 'correct' or 'wrong'")
    if basis not in BASES:
        raise RefusalError("unknown basis %r; expected one of %s"
                           % (basis, ", ".join(BASES)))
    if not str(checker or "").strip():
        raise RefusalError("a review names the checker")
    rows = {row.get("refusal_id"): row for row in read(task_dir)}
    row = rows.get(str(refusal_id))
    if row is None:
        raise RefusalError("no refusal %r in %s" % (refusal_id, task_dir))
    if not row.get("overturnable"):
        raise RefusalError("refusal %s has kind %r and cannot be overturned"
                           % (refusal_id, row.get("kind")))
    document = {"schema": REVIEW_SCHEMA, "at": _now(),
                "task_id": Path(task_dir).name or "unknown",
                "refusal_id": str(refusal_id), "verdict": verdict,
                "basis": basis, "checker": str(checker)}
    with (Path(task_dir) / REVIEWS).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(document, sort_keys=True) + "\n")
    return document


def audit(task_dirs: Iterable[Path | str]) -> Dict[str, Any]:
    """Join refusals to their reviews and report the rate.

    `unjoined` counts refusals nobody reviewed; the rate is `null` when nothing was
    reviewed. A refusal recorded at the `report` stage is post-terminal: the run had
    already produced its artifact, so it is not evidence that the run could not
    answer.
    """
    by_code: Dict[str, int] = {}
    by_kind: Dict[str, int] = {}
    total = reviewed = wrong = unjoined = post_terminal = foreign = 0
    for raw in task_dirs:
        task_dir = Path(raw)
        if not task_dir.is_dir():
            foreign += 1
            continue
        rows = read(task_dir)
        if not rows:
            continue
        verdicts = {review.get("refusal_id"): review.get("verdict")
                    for review in reviews(task_dir)}
        for row in rows:
            total += 1
            by_code[str(row.get("code"))] = by_code.get(str(row.get("code")), 0) + 1
            kind = str(row.get("kind") or "unknown")
            by_kind[kind] = by_kind.get(kind, 0) + 1
            if str(row.get("stage") or "") == "report":
                post_terminal += 1
                continue
            verdict = verdicts.get(row.get("refusal_id"))
            if verdict is None:
                unjoined += 1
                continue
            reviewed += 1
            if verdict == "wrong":
                wrong += 1
    return {"schema": SCHEMA, "refusals": total,
            "reviewed": reviewed, "unreviewed": unjoined,
            "post_terminal": post_terminal, "foreign_ids": foreign,
            "wrong": wrong,
            "false_refusal_rate": (round(wrong / reviewed, 4) if reviewed else None),
            "by_code": dict(sorted(by_code.items())),
            "by_kind": dict(sorted(by_kind.items()))}


__all__ = ["BASES", "CODES", "REFUSALS", "REVIEWS", "REVIEW_SCHEMA", "REVIEWABLE",
           "RefusalError", "SCHEMA", "adjudicate", "audit", "kind_of",
           "overturnable", "read", "record", "reviews"]
