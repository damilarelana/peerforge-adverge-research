# adverge/decision/bakeoff.py
"""Small, explicit artifact-QA bake-off/calibration harness (Q19).

It does not invent labels: every case carries the expected answer. The report is
accuracy, abstain coverage, Brier/ECE for binary questions and a threshold sweep.
Small samples stay labelled as small; this is not a general model benchmark.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence

from .artifact_qa import review_artifact
from .contract import TypedDecisionBackend
from .policy import DecisionCache


def _binary_rows(results: Sequence[Mapping[str, Any]]) -> List[tuple]:
    """Calibration rows use P(yes), not confidence in the chosen answer."""
    rows = []
    for row in results:
        answer = str(row.get("answer") or "").lower()
        status = str(row.get("status") or "")
        if answer not in ("yes", "no"):
            continue
        probs = row.get("probs") or {}
        try:
            p_yes = float(probs["yes"]) if "yes" in probs else None
        except (TypeError, ValueError):
            p_yes = None
        if p_yes is None:
            confidence = row.get("confidence")
            if confidence is None:
                continue
            p_yes = float(confidence) if answer == "yes" else 1.0 - float(confidence)
        rows.append((max(0.0, min(1.0, p_yes)),
                     1.0 if answer == "yes" else 0.0, status))
    return rows


def _calibration(rows: Sequence[tuple], threshold: float) -> Dict[str, Any]:
    usable = [(p, y) for p, y, _ in rows]
    decided = [(p, y) for p, y, _ in rows if p >= threshold]
    if not usable:
        return {"ok": False, "reason": "no_binary_rows"}
    brier = sum((p - y) ** 2 for p, y in usable) / len(usable)
    bins: List[List[tuple]] = [[] for _ in range(10)]
    for p, y in usable:
        bins[min(9, int(p * 10))].append((p, y))
    ece = 0.0
    for bucket in bins:
        if bucket:
            avg_p = sum(p for p, _ in bucket) / len(bucket)
            avg_y = sum(y for _, y in bucket) / len(bucket)
            ece += (len(bucket) / len(usable)) * abs(avg_p - avg_y)
    accuracy = (sum(1 for p, y in decided if (p >= 0.5) == (y == 1.0)) /
                len(decided)) if decided else None
    return {"ok": True, "threshold": threshold, "n": len(usable),
            "coverage": round(len(decided) / len(usable), 3),
            "accuracy_at_threshold": (round(accuracy, 3)
                                      if accuracy is not None else None),
            "brier": round(brier, 4), "ece": round(ece, 4)}


def run(backend: TypedDecisionBackend,
        cases: Iterable[Mapping[str, Any]], *,
        subject: str = "the requested subject",
        thresholds: Sequence[float] = (0.5, 0.6, 0.7, 0.75, 0.8, 0.9),
        min_confidence: float = 0.0,
        cache: DecisionCache | None = None) -> Dict[str, Any]:
    evaluated = []
    for index, case in enumerate(cases):
        image = Path(str(case.get("image") or ""))
        expected = str(case.get("expected") or "").lower()
        if expected not in ("yes", "no"):
            evaluated.append({"index": index, "ok": False, "reason": "label_required"})
            continue
        review = review_artifact(backend, image, subject,
                                 min_confidence=min_confidence, cache=cache)
        decisions = review.get("results") or []
        binary = [row for row in decisions if row.get("kind") == "yesno"]
        if not binary:
            # A backend failure is not a model abstention. Keep the reason the
            # review already produced (for example ``backend_error:HTTPError``)
            # so a broken engine is diagnosable instead of twenty identical
            # "no decision" rows.
            evaluated.append({"index": index, "ok": False,
                              "reason": review.get("reason") or "no_binary_decision"})
            continue
        row = binary[0]
        evaluated.append({"index": index, "ok": True, "expected": expected,
                          "answer": str(row.get("answer") or "").lower(),
                          "confidence": row.get("confidence"),
                          "probs": dict(row.get("probs") or {}),
                          "status": row.get("status"),
                          "image_sha256": review.get("image_sha256")})
    results = [row for row in evaluated if row.get("ok")]
    binary_rows = _binary_rows([{"answer": row["answer"],
                                 "confidence": row["confidence"],
                                 "probs": row.get("probs") or {},
                                 "status": row["status"]} for row in results])
    correct = sum(1 for row, (p, y, _) in zip(
        [r for r in results if str(r["answer"]) in ("yes", "no")], binary_rows)
        if (row["answer"] == "yes") == (row["expected"] == "yes"))
    sweeps = [_calibration(binary_rows, threshold) for threshold in thresholds]
    return {"ok": bool(results), "cases": len(evaluated),
            "scored": len(results), "correct": correct,
            "accuracy": round(correct / len(results), 3) if results else None,
            "abstained": sum(1 for row in results if row["status"] == "abstain"),
            "thresholds": sweeps,
            "per_case": evaluated,
            "caveat": "small explicit set; binary yes/no only; not a general benchmark",
            "sample_sha256": hashlib.sha256(
                repr([(row.get("image"), row.get("expected"))
                      for row in evaluated]).encode("utf-8")).hexdigest()}
