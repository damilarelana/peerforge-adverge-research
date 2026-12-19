#!/usr/bin/env python3
"""Decision-invariance contract (DEC-INVAR-1).

For a fixed canonical input/evidence/config snapshot, deterministic decisions
(verification, tiebreaker, promotion, routing) must produce the same
fingerprint regardless of worker completion order, dict key order, or agent
enumeration order.

Timestamps are excluded by key name, not by value, because a wall-clock value
is the usual source of spurious drift. Callers that genuinely need a timestamp
inside a decision payload must pass ``exclude_keys=()`` explicitly.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

_MAX_DEPTH = 64
_DEFAULT_EXCLUDE = frozenset(
    {"timestamp", "created_at", "updated_at", "wall_time", "wall_time_s", "now"}
)


def canonicalize(
    obj: Any,
    _depth: int = 0,
    exclude_keys: Iterable[str] = _DEFAULT_EXCLUDE,
) -> Any:
    """Recursively canonicalise a JSON-like value for stable hashing.

    * dict keys are sorted; excluded keys are dropped
    * floats are rounded to 12 decimals
    * depth is bounded so a cyclic/custom object cannot hang the process
    * unknown objects fall back to ``repr`` (stable for the same object type)
    """
    if _depth > _MAX_DEPTH:
        return "<<depth-limit>>"
    excluded: Set[str] = set(exclude_keys)
    if isinstance(obj, dict):
        return {
            str(k): canonicalize(v, _depth + 1, excluded)
            for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))
            if str(k) not in excluded
        }
    if isinstance(obj, (list, tuple)):
        return [canonicalize(v, _depth + 1, excluded) for v in obj]
    if isinstance(obj, float):
        return round(obj, 12)
    if isinstance(obj, (int, str, bool)) or obj is None:
        return obj
    return repr(obj)


def canonical_bytes(obj: Any, exclude_keys: Iterable[str] = _DEFAULT_EXCLUDE) -> bytes:
    return json.dumps(
        canonicalize(obj, exclude_keys=exclude_keys),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def decision_fingerprint(
    kind: str,
    input_snapshot: Dict[str, Any],
    evidence_snapshot: Dict[str, Any],
    config_snapshot: Dict[str, Any],
    exclude_keys: Iterable[str] = _DEFAULT_EXCLUDE,
) -> str:
    payload = {
        "kind": kind,
        "input": input_snapshot,
        "evidence": evidence_snapshot,
        "config": config_snapshot,
    }
    return hashlib.sha256(canonical_bytes(payload, exclude_keys)).hexdigest()


class DecisionRecorder:
    """Append-only fingerprint log for one task directory."""

    def __init__(self, task_dir: Path) -> None:
        self.task_dir = Path(task_dir)
        self.path = self.task_dir / "decision_fingerprints.jsonl"

    def record(
        self,
        kind: str,
        input_snapshot: Dict[str, Any],
        evidence: Dict[str, Any],
        config: Dict[str, Any],
    ) -> str:
        fp = decision_fingerprint(kind, input_snapshot, evidence, config)
        line = json.dumps(
            {
                "kind": kind,
                "fingerprint": fp,
                "input_canonical_hash": hashlib.sha256(
                    canonical_bytes(input_snapshot)
                ).hexdigest(),
                "evidence_canonical_hash": hashlib.sha256(
                    canonical_bytes(evidence)
                ).hexdigest(),
                "config_canonical_hash": hashlib.sha256(
                    canonical_bytes(config)
                ).hexdigest(),
            },
            sort_keys=True,
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return fp

    def fingerprints_for(self, kind: str) -> List[str]:
        if not self.path.exists():
            return []
        out: List[str] = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            try:
                entry = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if entry.get("kind") == kind and isinstance(entry.get("fingerprint"), str):
                out.append(entry["fingerprint"])
        return out

    def verify_consistent(self, kind: str) -> bool:
        """True iff zero or one distinct fingerprint exists for ``kind``."""
        return len(set(self.fingerprints_for(kind))) <= 1


def check_decision_invariance(
    config: Dict[str, Any],
    tasks_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Doctor entry point. Scans ``tasks/*/decision_fingerprints.jsonl``."""
    if not (config or {}).get("anti_bloat", {}).get("decision_invariance", True):
        return {"status": "skipped", "reason": "decision_invariance disabled"}
    root = Path(tasks_dir) if tasks_dir is not None else Path("tasks")
    violations: List[str] = []
    if root.exists():
        for td in sorted(p for p in root.iterdir() if p.is_dir()):
            recorder = DecisionRecorder(td)
            for kind in ("verification", "tiebreaker", "promotion", "routing"):
                if not recorder.verify_consistent(kind):
                    violations.append(f"{td.name}:{kind} non-invariant")
    return {
        "status": "pass" if not violations else "fail",
        "violations": violations[:50],
    }
