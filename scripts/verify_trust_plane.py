#!/usr/bin/env python3
"""Is the control plane writable, and should this host allow it to be?

Absolute path:
    /opt/peerforge

`verify_control_plane()` answers "does every trust file match the sealed
manifest". It also reports `writable`: every trust file *this process* can write.
On a development checkout that list is the whole control plane, which is the
honest state — the gate catches the cheap edit, not the thorough one.

A hardened deployment is the one place where the empty list is a requirement.
This script turns that requirement into a command:

    python3 scripts/verify_trust_plane.py                    # report, exit 0
    python3 scripts/verify_trust_plane.py --require-read-only # exit 1 if writable
    PEERFORGE_TRUST_PLANE_READ_ONLY=1 python3 scripts/verify_trust_plane.py

The exit code is the gate; the JSON is what a runbook pastes into evidence.

Stdlib plus this tree. No network.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, Iterable, Sequence

ROOT = _repo_root(1)


def classify(writable: Iterable[str], blocked: Iterable[str],
             declared: Sequence[str], required: bool) -> Dict[str, Any]:
    """The verdict for one measurement. Pure, so the rule is testable."""
    writable_list = sorted(str(item) for item in writable or ())
    blocked_list = sorted(str(item) for item in blocked or ())
    declared_list = sorted(str(item) for item in declared or ())
    if not required:
        return {"verdict": "report", "ok": True, "required": False,
                "writable": writable_list, "blocked": blocked_list,
                "declared": declared_list,
                "reason": ("the host does not declare a read-only trust plane; "
                           "%d file(s) are writable" % len(writable_list))}
    uncovered = sorted(set(declared_list) - set(writable_list) - set(blocked_list))
    if writable_list:
        return {"verdict": "writable", "ok": False, "required": True,
                "writable": writable_list, "blocked": blocked_list,
                "declared": declared_list, "uncovered": uncovered,
                "reason": ("this host declares a read-only trust plane but %d "
                           "file(s) are writable: %s"
                           % (len(writable_list), ", ".join(writable_list[:4])))}
    if uncovered:
        return {"verdict": "unmeasured", "ok": False, "required": True,
                "writable": [], "blocked": blocked_list,
                "declared": declared_list, "uncovered": uncovered,
                "reason": ("%d declared trust file(s) are neither writable nor "
                           "blocked, so their permission was not measured"
                           % len(uncovered))}
    return {"verdict": "read_only", "ok": True, "required": True,
            "writable": [], "blocked": blocked_list,
            "declared": declared_list, "uncovered": [],
            "reason": "every declared trust file is read-only to this process"}


def measure(root: Path = ROOT) -> Dict[str, Any]:
    sys.path.insert(0, str(root))
    from adverge.integrity import harness_trust

    report = harness_trust.verify_control_plane(root)
    return {"control": report,
            "declared": list(harness_trust.CONTROL_PLANE_CODE),
            "writable": report.get("writable") or [],
            "blocked": report.get("blocked") or []}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--require-read-only", action="store_true",
                        help="exit 1 unless every trust file is read-only")
    parser.add_argument("--json", action="store_true",
                        help="print the whole report")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    required = bool(args.require_read_only
                    or os.environ.get("PEERFORGE_TRUST_PLANE_READ_ONLY") == "1")
    measured = measure(Path(args.root))
    verdict = classify(measured["writable"], measured["blocked"],
                       measured["declared"], required)
    verdict["anchor"] = measured["control"].get("anchor")
    verdict["manifest"] = measured["control"].get("verdict")
    if args.json:
        print(json.dumps({"summary": verdict, "control": measured["control"]},
                         indent=2, sort_keys=True))
    else:
        print("%s: %s" % (verdict["verdict"].upper(), verdict["reason"]))
        print("  anchor: %s  manifest: %s  declared: %d  writable: %d  blocked: %d"
              % (verdict.get("anchor"), verdict.get("manifest"),
                 len(measured["declared"]), len(measured["writable"]),
                 len(measured["blocked"])))
    return 0 if verdict["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
