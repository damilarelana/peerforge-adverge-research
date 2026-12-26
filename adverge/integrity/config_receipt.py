#!/usr/bin/env python3
# adverge/integrity/config_receipt.py — v9.2 PART 280 Gap 2
# Config-applied receipts. Post-hoc detection of declared-but-unread keys.
# Invariants: INV-4824 (receipts emitted per phase), INV-4825 (doctor diffs declared vs consumed),
#             INV-4826 (non-blocking, post-hoc only)

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


RECEIPT_FILENAME = "config_receipts.jsonl"


def _flatten(obj: Any, prefix: str = "") -> Dict[str, Any]:
    """Flatten nested dict to dotted-key form. Lists are treated as leaves."""
    out: Dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_prefix = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                out.update(_flatten(v, new_prefix))
            else:
                out[new_prefix] = v
    else:
        out[prefix] = obj
    return out


def _canonical(value: Any) -> str:
    """Deterministic canonical JSON, sorted keys, no whitespace."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def emit_receipt(
    task_dir: Path,
    phase: str,
    config: Dict[str, Any],
    keys_read: Iterable[str],
) -> Dict[str, Any]:
    """
    Emit a single receipt at phase entry. Returns the record written.
    Idempotent per (phase, sha256(config)) within a task run.
    """
    flat = _flatten(config or {})
    keys_read = sorted(set(keys_read))
    resolved = {k: flat.get(k) for k in keys_read}
    canonical = _canonical({"phase": phase, "keys_read": keys_read, "resolved": resolved})
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    record = {
        "timestamp": time.time(),
        "phase": phase,
        "config_keys_read": keys_read,
        "resolved_values": resolved,
        "hash": digest,
    }

    path = task_dir / RECEIPT_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)

    # Idempotency: skip if an identical (phase, hash) pair already exists.
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    existing = json.loads(line)
                    if existing.get("phase") == phase and existing.get("hash") == digest:
                        return existing
        except (OSError, json.JSONDecodeError):
            pass

    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return record


def read_receipts(task_dir: Path) -> List[Dict[str, Any]]:
    """Read all receipts for a task. Fail-open on corrupt lines."""
    path = task_dir / RECEIPT_FILENAME
    if not path.exists():
        return []
    records: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def diff_declared_vs_consumed(
    declared: Dict[str, Any],
    receipts: List[Dict[str, Any]],
    required_at_phase: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """
    Compute declared-minus-consumed. When required_at_phase is provided, only
    keys listed there are failures; the rest are advisories.
    """
    declared_flat = _flatten(declared or {})
    consumed = set()
    for r in receipts:
        consumed.update(r.get("config_keys_read", []))

    declared_keys = set(declared_flat.keys())
    unconsumed = sorted(declared_keys - consumed)

    failures: List[str] = []
    advisories: List[str] = []
    if required_at_phase:
        required_set = set()
        for keys in required_at_phase.values():
            required_set.update(keys)
        for k in unconsumed:
            (failures if k in required_set else advisories).append(k)
    else:
        advisories = list(unconsumed)

    return {
        "declared_count": len(declared_keys),
        "consumed_count": len(consumed),
        "unconsumed": unconsumed,
        "failures": failures,
        "advisories": advisories,
    }
