"""Maintenance entry points for the local storage layer.

Usage:
    python -m adverge.storage.maintenance gc [--state DIR] [--dry-run]
    python -m adverge.storage.maintenance recover [--state DIR]
    python -m adverge.storage.maintenance index [--state DIR]

`gc` keeps every CAS blob named by a live generation or artifact manifest and
removes unreferenced blobs older than the grace period. `recover` heals task
generations and stale leases. `index` rebuilds the SQLite projection from the
task directories when the database is missing or stale.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from . import cas, generations, index, leases, paths


def _state_base(state_base: Path | str) -> Path:
    """Accept either the state root or its ``tasks/`` directory."""
    base = Path(state_base)
    if base.name == "tasks":
        return base.parent
    return base


def _tasks_root(state_base: Path | str) -> Path:
    return _state_base(state_base) / "tasks"


def _task_dirs(state_base: Path | str) -> List[Path]:
    root = _tasks_root(state_base)
    if root.is_dir():
        return [p for p in sorted(root.iterdir()) if p.is_dir()]
    return []


def gc_state(state_base: Path | str, *, min_age_seconds: float = 0.0,
             dry_run: bool = False, prune_keep: int | None = None) -> Dict[str, Any]:
    base = _state_base(state_base)
    referenced = generations.collect_referenced(base)
    pruned: List[str] = []
    if prune_keep is not None:
        for task in _task_dirs(base):
            pruned.extend(generations.prune(task, keep=int(prune_keep)))
    result = cas.gc(paths.cas_root_for(base), referenced,
                    min_age_seconds=min_age_seconds, dry_run=dry_run)
    result["referenced"] = len(referenced)
    result["pruned_generations"] = pruned
    return result


def recover_state(state_base: Path | str) -> Dict[str, Any]:
    base = _state_base(state_base)
    tasks = _task_dirs(base)
    leases_removed = leases.recover_stale(base)
    generations_report: Dict[str, Any] = {}
    for task in tasks:
        report = generations.recover(task)
        if report.get("cleaned_temp") or any(
                isinstance(v, dict) and v.get("materialized")
                for v in (report.get("kinds") or {}).values()):
            generations_report[task.name] = report
    index_report = index.recover(base)
    return {"leases_removed": leases_removed,
            "generations": generations_report,
            "index": index_report}


def rebuild_index(state_base: Path | str) -> Dict[str, Any]:
    base = _state_base(state_base)
    index.reset(base)
    indexed = []
    for task in _task_dirs(base):
        manifest = generations.current_manifest(task, "report")
        if manifest:
            index.record_generation(task, manifest)
        manuscript = generations.current_manifest(task, "manuscript")
        if manuscript:
            index.record_generation(task, manuscript)
        artifact_manifest = task / "final_artifacts" / "manifest.json"
        if artifact_manifest.is_file():
            try:
                build_manifest = json.loads(artifact_manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                build_manifest = None
            if isinstance(build_manifest, dict):
                index.record_artifact_manifest(task, build_manifest)
        state_path = task / "research_session.json"
        if state_path.is_file():
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
            if isinstance(state, dict):
                index.record_task_state(task, state)
        indexed.append(task.name)
    return {"indexed_tasks": indexed, **index.stats(base)}


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="adverge.storage.maintenance")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("gc", "recover", "index"):
        p = sub.add_parser(name)
        p.add_argument("--state", default="", help="state root (ADVERGE_STATE_DIR default)")
        if name == "gc":
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--min-age-seconds", type=float, default=0.0)
            p.add_argument("--prune-keep", type=int, default=None)
    args = parser.parse_args(argv)
    if args.state:
        base = Path(args.state)
    else:
        from adverge.paths import state_root
        base = state_root()
    if args.command == "gc":
        result = gc_state(base, min_age_seconds=args.min_age_seconds,
                          dry_run=args.dry_run, prune_keep=args.prune_keep)
    elif args.command == "recover":
        result = recover_state(base)
    else:
        result = rebuild_index(base)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
