#!/usr/bin/env python3
# adverge/v96_wiring.py — v9.6 live-pipeline attachment points (PART 288/290/291).
# Thin, guarded, additive. Never raises into the caller: the gate fails closed
# with a structured dict (INV-5029), observability fails open (INV-5070/5106).
# Anything without a live host in this repo (prompt injection, VERIFY gate,
# background scheduler) is exposed via peerforge/cli.py and gui/backend routes.

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional


def _v96_enabled(config: Dict[str, Any], *path: str, default: bool = True) -> bool:
    node: Any = config or {}
    for key in path:
        if not isinstance(node, dict):
            return default
        node = node.get(key, default if key == path[-1] else {})
    return bool(node) if isinstance(node, bool) else default


def pre_dispatch_gate(task_dir: Path, config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """PART 288 invariant gate. None => dispatch proceeds; dict => blocked."""
    try:
        if not _v96_enabled(config, "architecture_gate"):
            return None
        from adverge.architecture.invariant_gate import InvariantGate
        manifest = config.get("architecture_gate", {}).get(
            "manifest", "adverge/architecture/invariants.yaml")
        gate = InvariantGate(Path(manifest), Path(task_dir))
        ok, violations = gate.check()
        if ok:
            return None
        return {"status": "blocked_invariant", "violations": violations}
    except Exception as exc:  # INV-5029: never fail open
        return {"status": "blocked_invariant",
                "violations": [{"id": "GATE-ERROR", "text": "gate exception", "detail": str(exc)}]}


def post_task_observe(task_id: str, session_config: Optional[Dict[str, Any]],
                      result: Dict[str, Any], config: Dict[str, Any]) -> None:
    """PART 290 calibration record (observability only; never alters verdicts)."""
    try:
        if not _v96_enabled(config, "benchmark_calibration"):
            return
        verification = (result or {}).get("verification")
        if not isinstance(verification, dict):
            return  # no measurement payload: record nothing (never fabricate)
        from adverge.calibration.tracker import record_run
        category = (session_config or {}).get("category", "unknown")
        record_run(task_id, category, verification)
    except Exception:
        pass
