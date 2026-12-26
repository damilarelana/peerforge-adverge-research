#!/usr/bin/env python3
# adverge/integrity/protocol_conformance.py — v9.2 PART 280 Gap 1
# Protocol conformance check. Read-only over ExecuGraph.
# Invariants: INV-4821 (check exists, default ON), INV-4822 (read-only), INV-4823 (block on violation)

from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict, Any
import json
import time
from pathlib import Path


# Declared protocols per mode. Defined inline; self-contained.
DECLARED_PROTOCOLS: Dict[str, List[str]] = {
    "swarm_convergence": ["INGESTION", "GENERATE", "CRITIQUE", "REVISE", "VERIFY", "CONVERGENCE", "FINAL_OUTPUT"],
    "swarm_relay": ["INGESTION", "GENERATE", "CRITIQUE", "REVISE", "VERIFY", "FINAL_OUTPUT"],
    "swarm_sidekick": ["INGESTION", "EXPLORE_PLAN", "IMPLEMENT", "REVIEW", "RESPOND_REVISE", "FINALIZE", "VERIFY", "FINAL_OUTPUT"],
}


@dataclass
class ConformanceResult:
    passed: bool
    mode: str
    filtered_sequence: List[str] = field(default_factory=list)
    declared_sequence: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    order_violation: Optional[Tuple[int, int]] = None
    detail: str = ""
    checked_at: float = 0.0


def _node_type(node: Any) -> str:
    """Extract a phase name from an ExecuGraph node. Tolerates dict or attribute shape."""
    if isinstance(node, dict):
        return str(node.get("type") or node.get("node_type") or "")
    return str(getattr(node, "type", None) or getattr(node, "node_type", "") or "")


def _traversal_order(graph: Any) -> List[Any]:
    """Return nodes in insertion/transition order. Tolerates several graph shapes."""
    for attr in ("traversal_order", "get_path", "get_nodes_ordered", "nodes_in_order"):
        fn = getattr(graph, attr, None)
        if callable(fn):
            try:
                out = fn()
                if isinstance(out, list):
                    return out
            except Exception:
                continue
    # Fallback: nodes dict preserves insertion order in Python 3.7+
    nodes = getattr(graph, "nodes", None)
    if isinstance(nodes, dict):
        return list(nodes.values())
    if isinstance(nodes, list):
        return nodes
    return []


def protocol_conformance_check(graph: Any, mode: str) -> ConformanceResult:
    """
    Verify the traversed node sequence is a subsequence of the declared protocol.

    Returns ConformanceResult. Never raises. Fail-open on missing mode.
    """
    if mode not in DECLARED_PROTOCOLS:
        return ConformanceResult(passed=True, mode=mode, detail="no declared protocol; check skipped",
                                 checked_at=time.time())

    declared = DECLARED_PROTOCOLS[mode]
    declared_set = set(declared)

    raw_nodes = _traversal_order(graph)
    if not raw_nodes:
        return ConformanceResult(passed=False, mode=mode, declared_sequence=declared,
                                 detail="empty traversal", checked_at=time.time())

    filtered = [_node_type(n) for n in raw_nodes]
    filtered = [t for t in filtered if t in declared_set]

    # Subsequence check.
    declared_index = {name: i for i, name in enumerate(declared)}
    last_i = -1
    order_violation: Optional[Tuple[int, int]] = None
    for pos, name in enumerate(filtered):
        cur = declared_index[name]
        if cur < last_i:
            order_violation = (pos - 1, pos)
            break
        last_i = cur

    present = set(filtered)
    missing = [name for name in declared if name not in present and name != "FINAL_OUTPUT"]

    passed = (order_violation is None) and (len(missing) == 0)

    detail = ""
    if not passed and order_violation is not None:
        detail = f"order violation at filtered positions {order_violation}"
    elif not passed and missing:
        detail = f"missing phases: {', '.join(missing)}"

    return ConformanceResult(
        passed=passed, mode=mode,
        filtered_sequence=filtered, declared_sequence=declared,
        missing=missing, order_violation=order_violation,
        detail=detail, checked_at=time.time(),
    )


def append_to_decision_trace(task_dir: Path, result: ConformanceResult) -> None:
    """Append a single JSONL record to decision_trace.jsonl. Atomic-enough for ledger append."""
    path = task_dir / "decision_trace.jsonl"
    record = {
        "timestamp": time.time(),
        "kind": "protocol_conformance",
        "passed": result.passed,
        "mode": result.mode,
        "missing": result.missing,
        "order_violation": list(result.order_violation) if result.order_violation else None,
        "detail": result.detail,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
