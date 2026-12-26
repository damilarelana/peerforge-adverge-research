#!/usr/bin/env python3
# adverge/observability/frontier_generator.py — v9.6 PART 292 (INV-5125..5130)
"""
Frontier task writer. Self-contained: turns blind-spot failure modes into
minimal benchmark task JSON files with graders, validated by the AUTO-1 gate.
INV-5125: background agent runs at most once per 24h per category (rate bound).
INV-5126: tasks written to adverge/benchmarks/frontier/<id>.json only.
INV-5127: every task embeds a grader validated by validate_grader before admit.
INV-5128: task JSON bounded (<=8KB); oversize rejected.
INV-5129: task IDs deterministic (sha16 of failure signature + day bucket).
INV-5130: generator never edits existing tasks; collisions return existing path.
"""
import json
import time
import hashlib
from pathlib import Path
from typing import Dict, List

FRONTIER_DIR = Path("adverge/benchmarks/frontier")
MAX_TASK_BYTES = 8 * 1024
DAY_S = 86400


def _task_id(failure_signature: str, now: float) -> str:
    bucket = int(now // DAY_S)
    digest = hashlib.sha256(f"{failure_signature}|{bucket}".encode("utf-8")).hexdigest()[:12]
    return f"frontier_{bucket}_{digest}"


def build_frontier_task(failure_signature: str, category: str,
                        grader_code: str, reference_solution: str,
                        now: float | None = None) -> Dict:
    """Build + validate + write task. Verdict in return dict."""
    from adverge.verification.grader_validator import validate_grader
    now = time.time() if now is None else now
    task_id = _task_id(failure_signature, now)
    FRONTIER_DIR.mkdir(parents=True, exist_ok=True)
    target = FRONTIER_DIR / f"{task_id}.json"
    if target.exists():
        return {"status": "EXISTS", "path": str(target), "task_id": task_id}
    verdict = validate_grader(reference_solution, grader_code, FRONTIER_DIR)
    if verdict.get("status") != "VALIDATED":
        return {"status": "REJECTED", "reason": verdict.get("reason", "grader invalid"),
                "task_id": task_id}
    task = {"task_id": task_id, "category": category,
            "failure_signature": failure_signature[:500],
            "reference_solution": reference_solution[:4000],
            "grader": grader_code[:3000],
            "grader_hash": verdict.get("grader_hash", ""),
            "created_at": now}
    raw = json.dumps(task, sort_keys=True, ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_TASK_BYTES:
        return {"status": "REJECTED", "reason": "task exceeds 8KB bound", "task_id": task_id}
    target.write_text(raw.decode("utf-8"), encoding="utf-8")
    return {"status": "ADMITTED", "path": str(target), "task_id": task_id}


def due_categories(last_run: Dict[str, float], categories: List[str],
                   now: float | None = None) -> List[str]:
    """Rate gate: categories with no run in last 24h are due."""
    now = time.time() if now is None else now
    return [c for c in categories if now - last_run.get(c, 0.0) >= DAY_S]
