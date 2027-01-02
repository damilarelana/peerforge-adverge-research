# adverge/decision/calibration.py
"""Calibration summary for binary decisions; no claim beyond the supplied rows."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List


def binary_summary(rows: Iterable[Dict[str, Any]], bins: int = 10) -> Dict[str, Any]:
    usable = []
    for row in rows:
        try:
            p = float(row["confidence"])
            y = 1.0 if row["answer"] in (True, "yes", "accept") else 0.0
        except (KeyError, TypeError, ValueError):
            continue
        usable.append((max(0.0, min(1.0, p)), y))
    if not usable:
        return {"ok": False, "reason": "no_rows", "n": 0}
    brier = sum((p - y) ** 2 for p, y in usable) / len(usable)
    buckets: List[List[tuple]] = [[] for _ in range(max(1, int(bins)))]
    for p, y in usable:
        buckets[min(len(buckets) - 1, int(p * len(buckets)))].append((p, y))
    ece = 0.0
    for bucket in buckets:
        if not bucket:
            continue
        avg_p = sum(p for p, _ in bucket) / len(bucket)
        avg_y = sum(y for _, y in bucket) / len(bucket)
        ece += (len(bucket) / len(usable)) * abs(avg_p - avg_y)
    return {"ok": True, "n": len(usable), "brier": round(brier, 4),
            "ece": round(ece, 4), "bins": bins,
            "caveat": "in-distribution sample only; recalibrate on your data"}
