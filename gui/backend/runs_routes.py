#!/usr/bin/env python3
"""Run status surface (PART 333 §333.2).

`GET /api/v3/runs/status` answers the question the Runs destination asks: what
did the last run do, and what did it cost. The payload is the compact record
from `adverge/observability/run_record.py`; this module only picks the root and
shapes the envelope the router expects.

Contract notes:

* the root is discovered by walking up from this file, so the route answers the
  same way whether the server was started from the repository or from elsewhere;
* a task whose `result.json` cannot be parsed is listed in `unreadable` and never
  dropped silently — "no runs" is a claim, and it must be true;
* the handler never raises: a missing `tasks/` directory is a valid answer.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from adverge.observability.run_record import find_tasks_root, latest_run
from adverge.observability.swarm_activity import build_swarm_activity
from adverge.observability.swarm_map import build_swarm_map

ROOT = Path(__file__).resolve().parents[2]

#: The §6.12 run-record keys a `swarm_sequential` chain writes and the console
#: must show. `run_record.compact` is the shared reader for every run; these are
#: the chain's own facts, read from the same `result.json` rather than from a
#: second poller (plan §6.12: `runs/status` reads `result.json`).
CHAIN_RUN_KEYS = ("mode", "status", "stop_reason", "steps", "winner", "promoted",
                  "spawned_harnesses", "skipped_harnesses", "pool_size",
                  "sequence_length", "sequence", "branch", "contract_sha256",
                  "applied_commit", "error")


def _ok(payload: dict) -> tuple[int, dict]:
    return 200, {"status": 200, "payload": payload}


def _tasks_root():
    """The server's working directory first, the repository second.

    A run writes `tasks/<id>/` beside the process that started it, so the
    working directory is where the console's runs actually are. The module root
    is the fallback for a server started from a subdirectory of the repository.
    """
    from_cwd = find_tasks_root()
    if from_cwd.is_dir():
        return from_cwd
    return find_tasks_root(ROOT)


def _chain_fields(tasks_root: Path, task_id: Any) -> Dict[str, Any]:
    """The chain facts for one task, or {} for a non-chain run.

    A reader that dropped these would leave the console's Runs destination and
    the sequence strip unable to show a chain's status, step list or winner —
    the plan's "a chain that runs but is invisible is not done".
    """
    try:
        data = json.loads((Path(tasks_root) / str(task_id) / "result.json")
                          .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("mode") != "swarm_sequential":
        return {}
    fields = {key: data[key] for key in CHAIN_RUN_KEYS if key in data}
    fields["failed_step"] = _failed_step(data)
    return fields


def _failed_step(result: Dict[str, Any]) -> Dict[str, Any] | None:
    """The step whose decision is `failed`, or None (§6.6.1 refusal display)."""
    steps = result.get("steps")
    if not isinstance(steps, list):
        return None
    for step in steps:
        if isinstance(step, dict) and step.get("decision") == "failed":
            return step
    return None


def h_runs_status(_body):
    root = _tasks_root()
    payload = latest_run(root)
    last = payload.get("last_run")
    if isinstance(last, dict):
        last.update(_chain_fields(root, last.get("task_id")))
    return _ok(payload)


def h_swarm_map(_body):
    """The bounded read-only map projection for the Runs view."""
    return _ok(build_swarm_map(_tasks_root()))


def h_swarm_activity(_body):
    """Bounded per-agent and system-wide activity projection for Runs."""
    return _ok(build_swarm_activity(_tasks_root()))


ROUTES_EXTENSION = {
    "runs/status": {"method": "GET", "path": "/api/v3/runs/status",
                    "handler": h_runs_status},
    "runs/swarm-map": {"method": "GET", "path": "/api/v3/runs/swarm-map",
                       "handler": h_swarm_map},
    "runs/swarm-activity": {"method": "GET",
                            "path": "/api/v3/runs/swarm-activity",
                            "handler": h_swarm_activity},
}
