#!/usr/bin/env python3
"""Retention for research: delete what past runs left behind, on purpose.

Same contract as the coding repo's PART 377: a dry run shares its plan with the
deletion, --keep protects the newest N of everything, and a tombstone line records
what went, when and why.

    derived     regenerable: caches, run logs, per-attempt task dirs, seed copies,
                event streams, build artefacts. Deleting them loses no answer.
    provenance  the record that something happened, or content you wrote. Untouched
                unless --include-provenance is passed, and even then the same
                age/keep rules apply.

    python scripts/retention.py --dry-run                        # plan only (the default)
    python scripts/retention.py --older-than 7 --keep 3 --yes    # remove derived
    python scripts/retention.py --include-provenance --yes       # also remove the record
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]

ROOT = Path(os.environ.get("DATA_CLEAN_RETENTION_ROOT") or _repo_root(1)).expanduser().resolve()
TOMBSTONE = ".retention_log.jsonl"

DERIVED_DIRS = ['build', 'gui/events', 'logs', '.cache']
DERIVED_FILES = []
PROVENANCE_DIRS = ['design/specs', 'artifacts']
PROVENANCE_FILES = []


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _size(path):
    try:
        if path.is_file():
            return path.stat().st_size
        return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    except OSError:
        return 0


def _sweep(names, cut, keep, found):
    for name in names:
        root = ROOT / name
        if root.is_file():
            if _mtime(root) <= cut:
                found.append(root)
            continue
        if not root.is_dir():
            continue
        entries = sorted(root.iterdir(), key=_mtime, reverse=True)
        for index, path in enumerate(entries):
            if index < keep:
                continue
            if _mtime(path) <= cut:
                found.append(path)


def collect(older_than_days, keep, include_provenance=False):
    cut = time.time() - older_than_days * 86400
    found = []
    _sweep(DERIVED_DIRS + DERIVED_FILES, cut, keep, found)
    if include_provenance:
        _sweep(PROVENANCE_DIRS + PROVENANCE_FILES, cut, keep, found)
    return found


def plan(paths):
    return {"targets": len(paths), "bytes": sum(_size(p) for p in paths),
             "paths": [str(p.relative_to(ROOT)) for p in paths]}


def prune(paths, reason, apply, include_provenance=False):
    result = plan(paths)
    if not apply:
        return dict(result, applied=False, provenance=include_provenance)
    removed = []
    for path in paths:
        size = _size(path)
        try:
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        except OSError:
            continue
        removed.append({"path": str(path.relative_to(ROOT)), "bytes": size})
    if removed:
        line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "repo": "research", "provenance": include_provenance,
                "removed": removed, "reason": reason}
        try:
            with (ROOT / TOMBSTONE).open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(line, sort_keys=True) + "\n")
        except OSError:
            pass
    return dict(result, applied=True, removed=len(removed), provenance=include_provenance)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Delete what past runs left behind.")
    parser.add_argument("--older-than", type=float, default=7.0, metavar="DAYS")
    parser.add_argument("--keep", type=int, default=3)
    parser.add_argument("--include-provenance", action="store_true",
                        help="also remove the run's own record: task dirs, receipts, deliverables")
    parser.add_argument("--yes", action="store_true", help="apply; without it nothing is removed")
    parser.add_argument("--reason", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    paths = collect(args.older_than, max(0, args.keep), args.include_provenance)
    result = prune(paths, args.reason, args.yes, args.include_provenance)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    if not result["targets"]:
        print("Nothing to prune (older than %g days, keeping %d)." % (args.older_than, args.keep))
        return 0
    label = "Removed" if args.yes else "Would remove"
    print("%s: %d target(s), %.1f MB%s" % (label, result["targets"],
                                           result["bytes"] / 1048576.0,
                                           " (including the run's own record)" if args.include_provenance else ""))
    for name in result["paths"][:8]:
        print("  - " + name)
    if len(result["paths"]) > 8:
        print("  … and %d more" % (len(result["paths"]) - 8))
    if not args.yes:
        print("\nNothing was deleted. Re-run with --yes to apply.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
