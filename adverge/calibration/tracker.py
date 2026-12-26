#!/usr/bin/env python3
# adverge/calibration/tracker.py — v9.8 PART 290 (INV-5061..5070)
"""
Benchmark calibration ledger. Append-only. Self-contained.
FREEZE-1: pure observability; never modifies verification verdicts or release gate verdicts.
Deterministic: verification scores only; no LLM.
"""
import json, time
from pathlib import Path
from typing import Dict, List

LEDGER = Path("adverge/ledger/calibration.jsonl")
READ_WINDOW = 100  # last N runs per task considered

def _passed(verification: Dict) -> bool:
    """INV-5062: pass = 6-check pass count > 0. Same predicate as verification suite."""
    if not verification:
        return False
    return (
        verification.get("pytest", 1) == 0
        and verification.get("coverage_line", 0) >= 0.8
        and verification.get("coverage_branch", 0) >= 0.7
        and verification.get("canary_all_failed", False)
        and verification.get("mypy_exit", 1) == 0
        and verification.get("ruff_exit", 1) == 0
    )

def record_run(task_id: str, category: str, verification: Dict) -> Dict:
    """INV-5061: append-only. INV-5069: ledger path fixed."""
    entry = {
        "task_id": task_id,
        "category": category,
        "passed": _passed(verification),
        "timestamp": time.time(),
    }
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry

def load_history() -> Dict[str, List[Dict]]:
    """INV-5075: reader bounded to last READ_WINDOW runs per task."""
    if not LEDGER.exists():
        return {}
    out: Dict[str, List[Dict]] = {}
    with LEDGER.open() as f:
        for line in f:
            try: rec = json.loads(line)
            except json.JSONDecodeError: continue
            out.setdefault(rec["task_id"], []).append(rec)
    for tid in out:
        out[tid] = out[tid][-READ_WINDOW:]
    return out
