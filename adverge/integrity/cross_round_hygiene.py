#!/usr/bin/env python3
# adverge/integrity/cross_round_hygiene.py — v9.2 PART 280 Gap 3
# Cross-round contamination gate. Advisory by default; promotable to fail-closed.
# Invariants: INV-4827 (gate exists, default ON advisory), INV-4828 (enforce flag promotes to fail-closed),
#             INV-4829 (drift logged to hygiene_drift.jsonl)

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set


EXCLUDE_FILENAMES: Set[str] = {
    "workspace_receipts.jsonl",
    "config_receipts.jsonl",
    "decision_trace.jsonl",
}

EXCLUDE_DIRS: Set[str] = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}

EXCLUDE_ENV_PREFIXES = ("PEERFORGE_ROUND", "PEERFORGE_AGENT_ID", "PEERFORGE_CRITIQUE_TARGET",
                        "PEERFORGE_REVISE_ROUND", "PEERFORGE_MEMORY")


def _hash_file(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def _excluded(path: Path) -> bool:
    if path.name in EXCLUDE_FILENAMES:
        return True
    if path.name.startswith("test_canary_"):
        return True
    for part in path.parts:
        if part in EXCLUDE_DIRS:
            return True
    return False


def compute_workspace_snapshot(workspace: Path) -> Dict[str, Any]:
    """Deterministic snapshot of a workspace: content hashes + mtimes."""
    files: List[str] = []
    content: Dict[str, str] = {}
    mtimes: Dict[str, float] = {}
    if workspace.exists():
        for p in sorted(workspace.rglob("*")):
            if not p.is_file():
                continue
            if _excluded(p.relative_to(workspace)):
                continue
            rel = str(p.relative_to(workspace))
            files.append(rel)
            content[rel] = _hash_file(p)
            try:
                mtimes[rel] = p.stat().st_mtime
            except OSError:
                mtimes[rel] = 0.0
    return {"files": files, "content": content, "mtimes": mtimes}


def env_fingerprint() -> str:
    """Stable fingerprint of environment, excluding per-agent volatile keys."""
    items = []
    for k, v in sorted(os.environ.items()):
        if any(k.startswith(p) for p in EXCLUDE_ENV_PREFIXES):
            continue
        items.append(f"{k}={v}")
    h = hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()
    return h


def list_child_processes(pid: int) -> List[int]:
    """List PIDs whose parent is `pid`. Uses `ps -o pid= --ppid` (POSIX). Fails to []."""
    try:
        out = subprocess.run(["ps", "-o", "pid=", "--ppid", str(pid)],
                             capture_output=True, text=True, timeout=5)
        if out.returncode != 0:
            return []
        pids: List[int] = []
        for line in out.stdout.splitlines():
            line = line.strip()
            if line.isdigit():
                pids.append(int(line))
        return pids
    except Exception:
        return []


def write_manifest(task_dir: Path, round_num: int, workspace: Path) -> Path:
    """Write the round-N manifest. Returns the manifest path."""
    manifest_dir = task_dir / "hygiene"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    path = manifest_dir / f"manifest_round_{round_num}.json"
    payload = {
        "round": round_num,
        "timestamp": time.time(),
        "workspace": compute_workspace_snapshot(workspace),
        "env_fingerprint": env_fingerprint(),
        "child_pids": list_child_processes(os.getpid()),
    }
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return path


def diff_manifests(prev: Dict[str, Any], curr: Dict[str, Any]) -> Dict[str, Any]:
    """Compute drift between two manifests. Returns a structured diff."""
    prev_ws = prev.get("workspace", {}) or {}
    curr_ws = curr.get("workspace", {}) or {}
    prev_content = prev_ws.get("content", {}) or {}
    curr_content = curr_ws.get("content", {}) or {}

    added = sorted(set(curr_content.keys()) - set(prev_content.keys()))
    removed = sorted(set(prev_content.keys()) - set(curr_content.keys()))
    changed = sorted(k for k in set(prev_content.keys()) & set(curr_content.keys())
                     if prev_content.get(k) != curr_content.get(k))

    env_drift = prev.get("env_fingerprint") != curr.get("env_fingerprint")

    prev_pids = set(prev.get("child_pids", []) or [])
    curr_pids = set(curr.get("child_pids", []) or [])
    orphaned = sorted(prev_pids - curr_pids) if prev_pids else []

    drift = bool(added or removed or changed or env_drift or orphaned)
    return {
        "drift": drift,
        "added": added,
        "removed": removed,
        "changed": changed,
        "env_drift": env_drift,
        "orphaned_pids": orphaned,
    }


def hygiene_gate(
    task_dir: Path,
    workspace: Path,
    prev_round: Optional[int],
    curr_round: int,
    enforce: bool = False,
) -> Dict[str, Any]:
    """
    Compare manifest from prev_round against freshly computed current state.
    Returns {"drift": bool, "diff": {...}, "blocked": bool}.
    """
    if prev_round is None:
        write_manifest(task_dir, curr_round, workspace)
        return {"drift": False, "diff": {}, "blocked": False, "reason": "no previous round"}

    prev_path = task_dir / "hygiene" / f"manifest_round_{prev_round}.json"
    if not prev_path.exists():
        write_manifest(task_dir, curr_round, workspace)
        return {"drift": False, "diff": {}, "blocked": False, "reason": "previous manifest missing"}

    try:
        prev = json.loads(prev_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        write_manifest(task_dir, curr_round, workspace)
        return {"drift": False, "diff": {}, "blocked": False, "reason": "previous manifest unreadable"}

    curr = {
        "round": curr_round,
        "timestamp": time.time(),
        "workspace": compute_workspace_snapshot(workspace),
        "env_fingerprint": env_fingerprint(),
        "child_pids": list_child_processes(os.getpid()),
    }

    diff = diff_manifests(prev, curr)

    if diff["drift"]:
        ledger_path = task_dir.parent.parent / "ledger" / "hygiene_drift.jsonl"
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with ledger_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "timestamp": time.time(),
                "task_id": task_dir.name,
                "prev_round": prev_round,
                "curr_round": curr_round,
                "diff": diff,
            }, sort_keys=True) + "\n")
        try:
            from adverge.gui.sse_bus import publish
            publish("hygiene_drift_detected", {
                "task_id": task_dir.name, "prev_round": prev_round,
                "curr_round": curr_round, "diff": diff,
            })
        except Exception:
            pass

    write_manifest(task_dir, curr_round, workspace)
    blocked = bool(enforce and diff["drift"])
    return {"drift": diff["drift"], "diff": diff, "blocked": blocked}
