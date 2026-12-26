#!/usr/bin/env python3
# adverge/integrity/do_not_repropose.py — v9.2 PART 280 do-not-repropose
# Records silent-defect patterns and blocks their re-proposal in later phases.
# Invariants: INV-4847 (signal written on critical defect), INV-4848 (proposer consults signal)

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


def _pattern_id(config: Dict, patch_location: str, defect_type: str) -> str:
    canonical = json.dumps({
        "config": config, "patch_location": patch_location, "defect_type": defect_type,
    }, sort_keys=True, separators=(",", ":"))
    return "DNR-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def record_signal(
    task_dir: Path,
    config: Dict,
    patch_location: str,
    defect_type: str,
    detail: str,
) -> str:
    """Append a do-not-repropose signal. Idempotent per pattern_id."""
    pattern_id = _pattern_id(config, patch_location, defect_type)
    path = task_dir / "ledger" / "do_not_repropose.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                if json.loads(line).get("pattern_id") == pattern_id:
                    return pattern_id
            except Exception:
                continue

    record = {
        "timestamp": time.time(),
        "pattern_id": pattern_id,
        "config_hash": hashlib.sha256(
            json.dumps(config, sort_keys=True).encode("utf-8")
        ).hexdigest()[:16],
        "patch_location": patch_location,
        "defect_type": defect_type,
        "detail": detail,
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return pattern_id


def consult_signal(task_dir: Path, config: Dict, patch_location: str, defect_type: str) -> bool:
    """Return True if the (config, patch_location, defect_type) triple is a known dead end."""
    pattern_id = _pattern_id(config, patch_location, defect_type)
    path = task_dir / "ledger" / "do_not_repropose.jsonl"
    if not path.exists():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            if json.loads(line).get("pattern_id") == pattern_id:
                return True
        except Exception:
            continue
    return False
