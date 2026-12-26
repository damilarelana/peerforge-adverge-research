"""Local sharded execution pool with VRAM-aware capacity planning.

Absolute path:
    /opt/peerforge

:class:`ShardPool` assigns shards to at most ``MAX_WORKERS`` (4) workers
in round-robin order; more workers raise ``ValueError``. Dead-worker
failover reassigns shards to live workers with an explicit
at-most-once delivery note (see :meth:`ShardPool.reassign_dead`).

Network boundary: there is deliberately no real networking here. Every
worker is a local in-process object with an inbox list; this module is a
scheduling simulation, and any production transport must be added
outside this file with its own delivery guarantees.

Hardware envelope: ``memory_estimate`` checks ``params *
bytes_per_param + overhead`` against the 8 GiB VRAM cap
(``VRAM_CAP_BYTES``); timeout/retry defaults are ``DEFAULT_TIMEOUT_S``,
``DEFAULT_MAX_RETRIES`` and ``DEFAULT_RETRY_BACKOFF_S``.

This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

VRAM_CAP_BYTES = 8 * 1024 * 1024 * 1024
RAM_CAP_BYTES = 64 * 1024 * 1024 * 1024
MAX_WORKERS = 4
OVERHEAD_BYTES_DEFAULT = 256 * 1024 * 1024

DEFAULT_TIMEOUT_S = 30.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_BACKOFF_S = 1.0


def memory_estimate(
    num_params: int,
    bytes_per_param: float = 2,
    overhead_bytes: int = OVERHEAD_BYTES_DEFAULT,
    vram_cap_bytes: int = VRAM_CAP_BYTES,
) -> dict:
    """Estimate memory as ``params * bytes_per_param + overhead``.

    Returns ``{"total_bytes", "params_bytes", "overhead_bytes",
    "vram_cap_bytes", "fits_in_vram", "headroom_bytes"}``. Negative or
    non-numeric inputs raise ``ValueError``; a zero-parameter model is
    valid and reports only the overhead.
    """
    for label, value in (("num_params", num_params), ("bytes_per_param", bytes_per_param)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("%s must be numeric" % label)
        if value < 0:
            raise ValueError("%s must be non-negative" % label)
    if isinstance(overhead_bytes, bool) or not isinstance(overhead_bytes, (int, float)):
        raise ValueError("overhead_bytes must be numeric")
    if overhead_bytes < 0:
        raise ValueError("overhead_bytes must be non-negative")
    if isinstance(vram_cap_bytes, bool) or not isinstance(vram_cap_bytes, (int, float)):
        raise ValueError("vram_cap_bytes must be numeric")
    if vram_cap_bytes <= 0:
        raise ValueError("vram_cap_bytes must be positive")
    params_bytes = int(num_params * bytes_per_param)
    total = params_bytes + int(overhead_bytes)
    headroom = int(vram_cap_bytes) - total
    return {
        "total_bytes": total,
        "params_bytes": params_bytes,
        "overhead_bytes": int(overhead_bytes),
        "vram_cap_bytes": int(vram_cap_bytes),
        "fits_in_vram": total <= int(vram_cap_bytes),
        "headroom_bytes": headroom,
    }


@dataclass
class Worker:
    """One local simulated worker with an inbox and completion log."""

    worker_id: int
    alive: bool = True
    inbox: list = field(default_factory=list)
    completed: list = field(default_factory=list)


class ShardPool:
    """Round-robin shard pool over at most 4 local workers."""

    def __init__(
        self,
        num_workers: int,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_backoff_s: float = DEFAULT_RETRY_BACKOFF_S,
    ) -> None:
        if isinstance(num_workers, bool) or not isinstance(num_workers, int):
            raise ValueError("num_workers must be an int")
        if num_workers < 1:
            raise ValueError("num_workers must be >= 1")
        if num_workers > MAX_WORKERS:
            raise ValueError("num_workers=%d exceeds cap MAX_WORKERS=%d" % (num_workers, MAX_WORKERS))
        for label, value, minimum in (
            ("timeout_s", timeout_s, 0),
            ("retry_backoff_s", retry_backoff_s, 0),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < minimum:
                raise ValueError("%s must be numeric and >= %s" % (label, minimum))
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be an int >= 0")
        self._workers: dict[int, Worker] = {i: Worker(worker_id=i) for i in range(num_workers)}
        self._assignment: dict[int, int] = {}
        self._results: dict[int, object] = {}
        self._reassignments: list[dict] = []
        self.timeout_s = float(timeout_s)
        self.max_retries = int(max_retries)
        self.retry_backoff_s = float(retry_backoff_s)

    def worker_ids(self) -> list[int]:
        """Return worker ids in deterministic order."""
        return sorted(self._workers.keys())

    def assign_shards(self, num_shards: int) -> dict[int, int]:
        """Assign ``num_shards`` shards round-robin; returns shard->worker.

        Replaces any previous assignment and clears prior results, since
        a new sharding plan invalidates old outputs.
        """
        if isinstance(num_shards, bool) or not isinstance(num_shards, int):
            raise ValueError("num_shards must be an int")
        if num_shards < 1:
            raise ValueError("num_shards must be >= 1")
        workers = self.worker_ids()
        assignment = {shard: workers[shard % len(workers)] for shard in range(num_shards)}
        self._assignment = assignment
        self._results = {}
        for worker in self._workers.values():
            worker.inbox = [shard for shard, target in assignment.items() if target == worker.worker_id]
        return dict(assignment)

    def submit(self, shard_id: int, payload) -> dict:
        """Enqueue one payload on its assigned live worker."""
        if shard_id not in self._assignment:
            raise KeyError("unknown shard: %r" % (shard_id,))
        worker = self._workers[self._assignment[shard_id]]
        if not worker.alive:
            raise RuntimeError("assigned worker %d is dead; run reassign_dead first" % worker.worker_id)
        worker.inbox.append({"shard": shard_id, "payload": payload})
        return {"shard": shard_id, "worker": worker.worker_id, "queued": True}

    def complete(self, shard_id: int, worker_id: int, result) -> dict:
        """Record a shard result; rejects writes from the wrong worker."""
        if shard_id not in self._assignment:
            raise KeyError("unknown shard: %r" % (shard_id,))
        expected = self._assignment[shard_id]
        if worker_id != expected:
            raise ValueError("shard %d belongs to worker %d, not %d" % (shard_id, expected, worker_id))
        worker = self._workers[worker_id]
        if not worker.alive:
            raise RuntimeError("worker %d is dead; result refused" % worker_id)
        self._results[shard_id] = result
        worker.completed.append(shard_id)
        return {"shard": shard_id, "worker": worker_id, "recorded": True}

    def pending_shards(self) -> list[int]:
        """Return assigned shards without a recorded result, sorted."""
        return sorted([shard for shard in self._assignment if shard not in self._results])

    def mark_dead(self, worker_id: int) -> dict:
        """Flag a worker dead; returns its affected (uncompleted) shards."""
        if worker_id not in self._workers:
            raise KeyError("unknown worker: %r" % (worker_id,))
        worker = self._workers[worker_id]
        worker.alive = False
        affected = sorted(
            [shard for shard, target in self._assignment.items() if target == worker_id and shard not in self._results]
        )
        worker.inbox = []
        return {"worker": worker_id, "alive": False, "affected_shards": affected}

    def reassign_dead(self, worker_id: int) -> dict:
        """Move a dead worker's pending shards to live workers.

        Delivery note (at-most-once): the dead worker's inbox is
        discarded before reassignment, and any in-flight partial output
        from that worker is never merged. A reassigned shard therefore
        executes at most once after failover; results already recorded
        before the failure are kept and never recomputed. Raises
        ``RuntimeError`` (fail-closed) when no live worker remains.
        """
        if worker_id not in self._workers:
            raise KeyError("unknown worker: %r" % (worker_id,))
        worker = self._workers[worker_id]
        if worker.alive:
            return {"worker": worker_id, "reassigned": [], "delivery": "at-most-once", "note": "worker alive; nothing moved"}
        live = sorted([wid for wid, candidate in self._workers.items() if candidate.alive])
        if not live:
            raise RuntimeError("no live workers remain; failover impossible")
        pending = sorted(
            [shard for shard, target in self._assignment.items() if target == worker_id and shard not in self._results]
        )
        moved: list[dict] = []
        for position, shard in enumerate(pending):
            target = live[position % len(live)]
            self._assignment[shard] = target
            self._workers[target].inbox.append(shard)
            moved.append({"shard": shard, "from": worker_id, "to": target})
        record = {
            "worker": worker_id,
            "reassigned": moved,
            "delivery": "at-most-once",
            "note": "dead inbox discarded; recorded results kept, pending shards run at most once after failover",
        }
        self._reassignments.append(record)
        return record

    def execute_with_retry(self, func, *args, sleeper=None, **kwargs):
        """Call ``func`` with retries and backoff; reraises the last error.

        Attempts the call ``max_retries + 1`` times, sleeping
        ``retry_backoff_s`` between attempts (``sleeper`` defaults to
        :func:`time.sleep` and is injectable for tests).
        """
        if not callable(func):
            raise ValueError("func must be callable")
        sleep = sleeper if sleeper is not None else time.sleep
        attempts = self.max_retries + 1
        last_error: BaseException | None = None
        for attempt in range(attempts):
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                last_error = exc
                if attempt < attempts - 1:
                    sleep(self.retry_backoff_s)
        assert last_error is not None
        raise last_error

    def status(self) -> dict:
        """Return pool state: workers, assignment, pending, reassignments."""
        return {
            "workers": {
                wid: {"alive": worker.alive, "inbox": list(worker.inbox), "completed": list(worker.completed)}
                for wid, worker in sorted(self._workers.items())
            },
            "assignment": dict(self._assignment),
            "pending": self.pending_shards(),
            "results": len(self._results),
            "reassignments": [dict(record) for record in self._reassignments],
            "config": {
                "timeout_s": self.timeout_s,
                "max_retries": self.max_retries,
                "retry_backoff_s": self.retry_backoff_s,
            },
        }
