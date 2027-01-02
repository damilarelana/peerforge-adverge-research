"""Batch orchestration (Part 133, W5): the integral BatchRunner, not an AC mode.

``plan()`` is the original bounded planner, unchanged. ``BatchRunner`` is the
layer W5 adds: it runs independent items, each in its own invocation scope, and
aggregates the artifacts that were actually accepted. The rules it enforces:

* one item never sees another item's transcript — the handoff is per item;
* an item is retried, then quarantined, never silently dropped;
* partial success is normal: the summary names accepted, failed and quarantined
  items separately;
* the aggregate reads accepted artifacts, not transcripts.

The runner takes a ``run_one`` callable. The mode that uses it (``swarm_batch``)
supplies the AC-stage call; the tests supply fakes. ``INTEGRAL`` is the measured
fact the capability contract reads: it is true only where this layer exists.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from adverge.orchestration.runtime import ActivityRegistry, snapshot_from

#: The capability contract reads this. A repo without this module reports
#: ``integral: false``; a script wrapper does not get to set it.
INTEGRAL = True

DEFAULT_ATTEMPTS = 2


def plan(items: Iterable[Any], *, size: int) -> Dict[str, Any]:
    """Split items into bounded batches. An empty input yields no batches."""
    if size < 1:
        raise ValueError("size must be >= 1")
    rows = list(items)
    batches = [rows[index:index + size] for index in range(0, len(rows), size)]
    return {"batches": batches, "count": len(batches), "items": len(rows)}


@dataclass(frozen=True)
class BatchItem:
    """One independent work item."""

    index: int
    text: str


@dataclass
class BatchItemResult:
    index: int
    status: str              # accepted / failed / quarantined
    attempts: int
    artifact: str = ""
    error: str = ""
    invocation: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"index": self.index, "status": self.status,
                "attempts": self.attempts, "artifact": self.artifact,
                "error": self.error, "invocation": self.invocation}


class BatchRunner:
    """Run independent items with a per-item scope, retries and aggregation."""

    def __init__(self, *, task_id: str, task_dir: Path | str, mode: str,
                 run_one: Callable[[BatchItem, int, Any], tuple],
                 max_attempts: int = DEFAULT_ATTEMPTS, goal: str = "",
                 runtime: Optional[ActivityRegistry] = None) -> None:
        self.task_id = str(task_id)
        self.task_dir = Path(task_dir)
        self.mode = str(mode)
        self.run_one = run_one
        self.max_attempts = max(1, int(max_attempts))
        self.goal = str(goal or "")
        self.runtime = runtime

    def run(self, items: Iterable[BatchItem]) -> Dict[str, Any]:
        """Run every item; return the summary and write it under ``batch/``."""
        from adverge.runner.invocation import InvocationScope

        rows: List[BatchItemResult] = []
        for item in items:
            item_root = self.task_dir / "items" / ("%03d" % item.index)
            item_root.mkdir(parents=True, exist_ok=True)
            result = BatchItemResult(index=item.index, status="failed", attempts=0)
            for attempt in range(1, self.max_attempts + 1):
                result.attempts = attempt
                unit = (self.runtime.unit(
                    "job", "item %03d" % item.index)
                    if self.runtime is not None else None)
                if unit is not None:
                    unit.registry._start(unit.unit)
                scope = InvocationScope.begin(
                    item_root, task_id=self.task_id,
                    invocation_id="%s.batch.%03d.%d" % (self.task_id, item.index,
                                                        attempt),
                    harness="batch", phase="item", window=None,
                    goal=self.goal or item.text, refs=(),
                    constraints=("independent item", "retry then quarantine"),
                    runtime_id=unit.unit.id if unit is not None else "",
                    parent_id=self.task_id)
                result.invocation = scope.invocation_id
                scope.observe(item.text)
                try:
                    ok, artifact, detail = self.run_one(item, attempt, scope)
                except Exception as exc:  # noqa: BLE001 - one item must not stop the batch
                    ok, artifact, detail = False, "", "%s: %s" % (
                        type(exc).__name__, exc)
                if unit is not None:
                    if ok:
                        unit.append_output(str(artifact or "")[:1000]
                                           ).settle("completed")
                    else:
                        unit.settle("failed", error=str(detail or "item failed"))
                if ok:
                    result.status = "accepted"
                    result.artifact = str(artifact or "")
                    result.error = ""
                    if result.artifact:
                        scope.effect("artifact", result.artifact)
                    scope.complete(status="accepted")
                    break
                result.error = str(detail or "item failed")
                scope.handoff(status="failed",
                              pending=("retry this item",),
                              evidence=[{"error": result.error[:200]}])
                scope.complete(status="failed")
            else:
                # Every attempt failed: quarantined, with its handoffs retained.
                result.status = "quarantined"
            rows.append(result)

        accepted = [row for row in rows if row.status == "accepted"]
        quarantined = [row for row in rows if row.status == "quarantined"]
        failed = [row for row in rows if row.status == "failed"]
        summary = {
            "task_id": self.task_id,
            "runtime": snapshot_from(self.runtime),
            "mode": self.mode,
            "total": len(rows),
            "accepted": len(accepted),
            "failed": len(failed),
            "quarantined": len(quarantined),
            "partial": bool(accepted) and len(accepted) != len(rows),
            "items": [row.as_dict() for row in rows],
            "artifacts": [row.artifact for row in accepted if row.artifact],
        }
        path = self.task_dir / "batch" / "summary.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
        summary["summary_path"] = str(path)
        return summary
