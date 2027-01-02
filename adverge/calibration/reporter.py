#!/usr/bin/env python3
# adverge/calibration/reporter.py — v9.8 PART 290 (INV-5062..5067)
"""
Calibration reporter. Pure function over the ledger. Self-contained.
INV-5066: information content = binary entropy, peaks at pass_rate=0.5.
"""
import math, json, time
from pathlib import Path
from typing import Dict, List
from .tracker import load_history

BAND_LOW, BAND_HIGH = 0.25, 0.75
STALE_THRESHOLD, NOISE_THRESHOLD = 0.95, 0.05
MIN_RUNS = 5

def compute_report() -> Dict:
    """INV-5062: deterministic. INV-5063: band. INV-5064/5065: stale/noise flags."""
    history = load_history()
    tasks: List[Dict] = []
    for tid, runs in history.items():
        if len(runs) < MIN_RUNS:
            continue
        recent = runs[-MIN_RUNS:]
        pass_rate = sum(1 for r in recent if r["passed"]) / len(recent)
        category = recent[-1].get("category", "unknown")
        flag = None
        if pass_rate > STALE_THRESHOLD:
            flag = "stale"
        elif pass_rate < NOISE_THRESHOLD:
            flag = "noise"
        tasks.append({
            "task_id": tid,
            "category": category,
            "pass_rate": round(pass_rate, 3),
            "runs": len(runs),
            "information_content": round(_info(pass_rate), 3),
            "flag": flag,
        })
    tasks.sort(key=lambda t: t["information_content"])
    return {
        "tasks": tasks,
        "stale_count": sum(1 for t in tasks if t["flag"] == "stale"),
        "noise_count": sum(1 for t in tasks if t["flag"] == "noise"),
        "informative_count": sum(1 for t in tasks if t["flag"] is None),
        "generated_at": time.time(),
    }

def _info(p: float) -> float:
    """INV-5066: binary entropy H(p), 0 at p∈{0,1}, 1 at p=0.5."""
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -p * math.log2(p) - (1 - p) * math.log2(1 - p)

def format_report_text(report: Dict) -> str:
    """Human-readable summary for release-gate output."""
    lines = [
        "## Benchmark Calibration",
        f"  Informative tasks: {report['informative_count']}",
        f"  Stale (pass rate >0.95): {report['stale_count']}",
        f"  Noise (pass rate <0.05): {report['noise_count']}",
    ]
    for t in report["tasks"]:
        if t["flag"]:
            lines.append(f"    [{t['flag']}] {t['task_id']} (pass_rate={t['pass_rate']}, info={t['information_content']})")
    return "\n".join(lines)
