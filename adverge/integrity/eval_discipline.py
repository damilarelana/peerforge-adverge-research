#!/usr/bin/env python3
# adverge/integrity/eval_discipline.py — v9.2 PART 280 eval discipline
# Enforces canonical-metric use, checkpoint ≠ seed, hypothesis freeze.
# Invariants: INV-4839 (canonical), INV-4840 (seed), INV-4841 (hypothesis freeze)

import hashlib
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


def canonical_metric_for_scoring(verification_result: Dict[str, Any]) -> Optional[float]:
    """Return the canonical metric. Return None if missing → caller must refuse to score."""
    v = verification_result.get("canonical_metric", None)
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def is_independent_sample(record: Dict[str, Any]) -> bool:
    """False if record came from a best-checkpoint selection."""
    return not bool(record.get("from_best_checkpoint", False))


def hypothesis_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def freeze_hypothesis(task_dir, hypothesis_id: str, text: str) -> Dict[str, Any]:
    """Record hypothesis content hash at freeze time."""
    import json
    record = {
        "hypothesis_id": hypothesis_id,
        "hash": hypothesis_hash(text),
        "text": text,
        "frozen_at": time.time(),
    }
    path = task_dir / "ledger" / "hypotheses.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return record


def verify_hypothesis_frozen(task_dir, hypothesis_id: str, current_text: str) -> bool:
    """True if the hypothesis hash has not changed since freeze."""
    import json
    path = task_dir / "ledger" / "hypotheses.jsonl"
    if not path.exists():
        return False
    current_hash = hypothesis_hash(current_text)
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("hypothesis_id") == hypothesis_id:
            return rec.get("hash") == current_hash
    return False
