#!/usr/bin/env python3
"""The latest run record, read from `tasks/<id>/result.json` (PART 333 §333.2).

The hub asks the console what the last run did. Until PART 333 nothing answered:
`/api/v3/observability/status` returned a static service banner, so the Runs
destination's `last_run` was always absent and the page said "cannot read". This
module is the answer, and it keeps the same rule everything else in this tree
keeps — a file that cannot be read is reported, never rendered as "no runs".

No caching: the caller asks when it needs a fresh fact, and a run's result file
is small.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

RESULT_NAME = "result.json"
#: The recent-runs list the Runs view renders is bounded; the total `runs`
#: count still reports every readable result found under the root.
RECENT_LIMIT = 50


def _read_result(path: Path) -> tuple[Optional[dict], str]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, "cannot read %s: %s" % (path.name, exc)
    try:
        data = json.loads(raw)
    except (ValueError, TypeError) as exc:
        return None, "%s is not valid JSON: %s" % (path.name, exc)
    if not isinstance(data, dict):
        return None, "%s is not an object" % path.name
    return data, ""


def compact(task_id: str, result: dict, updated_at: float) -> dict:
    """The fields a console needs, and nothing that needs a second read."""
    usage = result.get("usage")
    budget = result.get("budget")
    members = result.get("members")
    agent_count = len(members) if isinstance(members, list) else 0
    if not agent_count:
        roles = result.get("roles") if isinstance(result.get("roles"), dict) else {}
        if roles:
            agent_count = len({str(name) for name in roles.values() if name})
        elif isinstance(result.get("agents"), list):
            agent_count = len(result.get("agents"))
        else:
            helpers = result.get("helpers") if isinstance(result.get("helpers"), list) else []
            if helpers or result.get("lead"):
                agent_count = len(helpers) + (1 if result.get("lead") else 0)
            elif isinstance(result.get("steps"), list):
                agent_count = len(result.get("steps"))
            else:
                phased = result.get("phased") if isinstance(result.get("phased"), dict) else {}
                phase_calls = result.get("phase_calls") or phased.get("phase_calls")
                groups = (phase_calls.values() if isinstance(phase_calls, dict)
                          else [phase_calls] if isinstance(phase_calls, list) else [])
                names = set()
                for group in groups:
                    if not isinstance(group, list):
                        continue
                    for call in group:
                        if isinstance(call, dict):
                            name = call.get("role") or call.get("agent") or call.get("harness")
                            if name:
                                names.add(str(name))
                agent_count = len(names)
    row = {
        "task_id": str(result.get("task_id") or task_id),
        "status": str(result.get("status") or ""),
        "verdict": str(result.get("verdict") or ""),
        "run_class": str(result.get("run_class") or ""),
        "rounds": int(result.get("rounds") or 0),
        "agent_count": agent_count,
        "updated_at": float(updated_at),
        "error": str(result.get("error") or ""),
        "halted_reason": str(result.get("halted_reason") or ""),
        "usage": usage if isinstance(usage, dict) else None,
        "budget": budget if isinstance(budget, dict) else None,
        "cost_usd": (usage.get("cost_usd")
                     if isinstance(usage, dict) and isinstance(usage.get("cost_usd"), (int, float))
                     else None),
    }
    mode = str(result.get("mode") or "")
    if mode:
        row["mode"] = mode
    return row


def latest_run(tasks_root: Path | str) -> dict:
    """The most recently written result under ``tasks_root``.

    Returns ``{"last_run": {...}|None, "runs": n, "recent": [...],
    "recent_limit": 50, "unreadable": [...]}``. ``unreadable`` is not
    cosmetic: a task directory whose result cannot be parsed is a run the
    console cannot describe, and saying "no runs" instead would be the failure
    PART 329 spent a whole section removing.

    Rows are ordered newest-first by ``(mtime, task_id)`` descending so ties
    are deterministic. Only the compact rows are bounded to ``RECENT_LIMIT``;
    every readable result still counts toward ``runs`` and every unreadable
    result is still named.
    """
    root = Path(tasks_root)
    candidates: list[tuple[float, str, Path]] = []
    unreadable: list[dict] = []
    if not root.is_dir():
        return {"last_run": None, "runs": 0, "recent": [],
                "recent_limit": RECENT_LIMIT, "unreadable": [],
                "root": str(root), "detail": "no task directory at %s" % root}

    # Stat before reading: the prefilter keeps ordering cheap and deterministic
    # without opening every result file.
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        path = entry / RESULT_NAME
        if not path.is_file():
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = 0.0
        candidates.append((mtime, entry.name, path))

    candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
    rows: list[dict] = []
    for mtime, task_id, path in candidates:
        data, error = _read_result(path)
        if data is None:
            unreadable.append({"task_id": task_id, "reason": error})
            continue
        rows.append(compact(task_id, data, mtime))

    return {"last_run": rows[0] if rows else None,
            "runs": len(rows), "recent": rows[:RECENT_LIMIT],
            "recent_limit": RECENT_LIMIT, "unreadable": unreadable,
            "root": str(root), "detail": ""}


def find_tasks_root(start: Path | str | None = None) -> Path:
    """The nearest ``tasks/`` directory, walking up from ``start`` (cwd default).

    ``ADVERGE_TASKS_DIR`` names the persistent task root explicitly. The
    packaged launcher sets it so a CLI run does not scatter tasks in the
    operator's current working directory; the system service keeps its own
    ``/var/lib/peerforge/tasks`` root.
    """
    override = os.environ.get("ADVERGE_TASKS_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    here = Path(start or Path.cwd()).resolve()
    for candidate in (here, *here.parents):
        if (candidate / "tasks").is_dir():
            return candidate / "tasks"
    return here / "tasks"
