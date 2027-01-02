#!/usr/bin/env python3
"""Show the task plan a run recorded: steps, registries, coverage, tracking.

    python3 scripts/task_plan.py show tasks/<id>
    python3 scripts/task_plan.py show tasks/<id> --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge import task_plan  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show")
    show.add_argument("task_dir")
    show.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    plan = task_plan.load(args.task_dir)
    if not plan:
        print("no task_plan.json in %s" % args.task_dir, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(plan, indent=2, sort_keys=True))
        return 0
    task = plan.get("task") or {}
    print("%s · %s · %s · %s" % (plan.get("product") or "product",
                                 task.get("domain") or "unknown",
                                 task.get("intent") or "unknown",
                                 task.get("mode") or "unknown"))
    for step in plan.get("steps") or []:
        needs = (step.get("skills") or []) + (step.get("tools") or []) + (step.get("services") or [])
        print("  %-10s %-9s %s%s" % (step.get("id"), step.get("status"),
                                     step.get("label"),
                                     (" · " + ", ".join(needs)) if needs else ""))
    coverage = plan.get("coverage") or {}
    print("coverage: %s" % coverage.get("ratio"))
    for kind in ("skills", "tools", "services"):
        row = coverage.get(kind) or {}
        if row.get("missing"):
            print("%s missing: %s" % (kind, ", ".join(row["missing"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
