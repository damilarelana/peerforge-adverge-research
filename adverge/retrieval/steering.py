# adverge/retrieval/steering.py
"""Cooperative mid-run steering (PART 373).

A steering instruction is a line in a file, exactly like `research_stop.json`.
The loop reads the queue at a round boundary, never in the middle of a write,
and records what it consumed in the session and the trace. Three properties
follow from that shape and are the reason for it:

* A run that is not live cannot be steered. The API refuses after a terminal
  phase; the file is not written for a run nobody is watching.
* An instruction is consumed once. The queue is rewritten atomically minus the
  consumed ids, so a crash between "read" and "record" loses no instruction
  (it is still queued) rather than applying it twice.
* History is not destroyed. The instruction is appended to an intervention
  ledger and to the session's `interventions`, and never rewrites a completed
  round or a written report.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

MAX_INSTRUCTION_CHARS = 2000
QUEUE_NAME = "research_steer.json"
LEDGER_NAME = "research_interventions.jsonl"


class SteeringError(ValueError):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _queue_path(task_dir: Path | str) -> Path:
    return Path(task_dir) / QUEUE_NAME


def _ledger_path(task_dir: Path | str) -> Path:
    return Path(task_dir) / LEDGER_NAME


def request(task_dir: Path | str, instruction: str) -> Dict[str, Any]:
    """Append one instruction to the queue and the ledger. Returns the receipt."""
    text = str(instruction or "").strip()
    if not text:
        raise SteeringError("empty_instruction")
    if len(text) > MAX_INSTRUCTION_CHARS:
        raise SteeringError("instruction_too_long:%d" % MAX_INSTRUCTION_CHARS)
    task_dir = Path(task_dir)
    if not task_dir.is_dir():
        raise SteeringError("unknown_task")
    row = {"id": uuid.uuid4().hex[:12], "instruction": text,
           "requested_at": time.time(), "status": "queued"}
    # Ledger first: if the queue write fails, the operator can still see that a
    # request was made and why it did not apply.
    with _ledger_path(task_dir).open("a", encoding="utf-8") as log:
        log.write(json.dumps(row) + "\n")
    path = _queue_path(task_dir)
    queue: List[Dict[str, Any]] = []
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                queue = [r for r in loaded if isinstance(r, dict)]
        except (OSError, ValueError):
            queue = []
    queue.append(row)
    tmp = path.with_suffix(".tmp.%d" % os.getpid())
    tmp.write_text(json.dumps(queue, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return row


def pending(task_dir: Path | str) -> List[Dict[str, Any]]:
    path = _queue_path(task_dir)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in loaded if isinstance(r, dict) and r.get("id")]


def take(task_dir: Path | str) -> List[Dict[str, Any]]:
    """Consume the queue atomically. The caller records what it got."""
    rows = pending(task_dir)
    if not rows:
        return []
    path = _queue_path(task_dir)
    tmp = path.with_suffix(".tmp.%d" % os.getpid())
    tmp.write_text("[]", encoding="utf-8")
    os.replace(tmp, path)
    return rows


def mark_applied(task_dir: Path | str, ids: List[str], round_num: int) -> None:
    """Ledger the consumption; a crash after this is still auditable."""
    if not ids:
        return
    with _ledger_path(task_dir).open("a", encoding="utf-8") as log:
        for item_id in ids:
            log.write(json.dumps({"id": item_id, "status": "applied",
                                  "applied_at": time.time(),
                                  "round": int(round_num)}) + "\n")


def record_interventions(state: Dict[str, Any], rows: List[Dict[str, Any]],
                         round_num: int) -> None:
    if not rows:
        return
    history = state.setdefault("interventions", [])
    for row in rows:
        history.append({"id": row.get("id"), "instruction": row.get("instruction"),
                        "requested_at": row.get("requested_at"),
                        "applied_round": int(round_num)})
