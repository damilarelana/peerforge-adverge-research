#!/usr/bin/env python3
"""Print a run's live runtime surface, replayed from its event log.

The same payload the GUIs poll (`/api/runtime`) and the same quiet line the run
panels draw, for a terminal or a script:

    python3 scripts/runtime_status.py                 # most recent run
    python3 scripts/runtime_status.py --task <id>     # one run
    python3 scripts/runtime_status.py --json          # machine-readable

Exit codes: 0 with a snapshot (possibly empty), 2 when the task id is invalid.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adverge.orchestration.runtime import (snapshot_from_events,  # noqa: E402
                                          status_line_from_events)


def _latest_task(root: Path) -> str:
    logs = sorted(root.glob("*/runtime/events.jsonl"),
                  key=lambda path: path.stat().st_mtime, reverse=True)
    return logs[0].parent.parent.name if logs else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks-root", default="tasks")
    parser.add_argument("--task", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.tasks_root)
    task = str(args.task or "").strip()
    if task and not re.match(r"^[A-Za-z0-9._-]{1,120}$", task):
        print("runtime_status: invalid task id", file=sys.stderr)
        return 2
    chosen = task or _latest_task(root)
    events = root / chosen / "runtime" / "events.jsonl" if chosen else Path("")
    payload = {"task": chosen, "runtime": snapshot_from_events(events),
               "status_line": status_line_from_events(events)}
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print("%s: %s" % (chosen or "(no run)", payload["status_line"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
