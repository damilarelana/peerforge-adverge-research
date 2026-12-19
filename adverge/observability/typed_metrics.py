"""Typed metrics with explicit reset semantics (3FS-inspired, local-sized).

The older ``MetricsRegistry`` mixes cumulative counters, gauges and
histograms in one shape and leaves reset semantics to the caller.  This module
adds the small vocabulary the storage layer and future surfaces share:

* ``gauge``             — absolute current value (never reset by ``collect``)
* ``counter``           — monotonic cumulative total (never reset)
* ``interval_counter``  — value accumulated since the last ``collect(reset=True)``
* ``distribution``      — values observed since the last collect
* ``latency_ms``        — distribution whose unit is milliseconds

``collect(reset=True)`` returns a deterministic snapshot; interval counters and
distributions are cleared after the snapshot, gauges and cumulative counters
remain.  No persistence or network is performed here.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

GAUGE = "gauge"
COUNTER = "counter"
INTERVAL_COUNTER = "interval_counter"
DISTRIBUTION = "distribution"
LATENCY_MS = "latency_ms"

#: Canonical names and kinds used by the storage/runtime surfaces.  Keeping
#: the schema data lets tests and dashboards agree on the contract.
METRIC_SCHEMA: Dict[str, str] = {
    "storage.generation.commits": COUNTER,
    "storage.generation.errors": COUNTER,
    "storage.generation.active": GAUGE,
    "storage.generation.files": DISTRIBUTION,
    "storage.generation.bytes": DISTRIBUTION,
    "storage.generation.commit_ms": LATENCY_MS,
    "storage.cas.puts": COUNTER,
    "storage.cas.hits": COUNTER,
    "storage.cas.bytes_written": COUNTER,
    "storage.cas.blobs": GAUGE,
    "storage.cas.bytes": GAUGE,
    "storage.cas.put_ms": LATENCY_MS,
    "storage.cas.errors": COUNTER,
    "storage.index.writes": INTERVAL_COUNTER,
    "storage.index.queries": INTERVAL_COUNTER,
    "storage.index.errors": COUNTER,
    "storage.index.tasks": GAUGE,
    "storage.index.artifacts": GAUGE,
    "storage.cache.hits": INTERVAL_COUNTER,
    "storage.cache.misses": INTERVAL_COUNTER,
    "storage.cache.entries": GAUGE,
    "run.active_leases": GAUGE,
    "run.lease.expired": COUNTER,
    "run.state": GAUGE,
    "artifact.bytes": DISTRIBUTION,
    "artifact.errors": COUNTER,
}


def _labels_key(labels: Optional[Mapping[str, Any]]) -> Tuple[Tuple[str, str], ...]:
    if not labels:
        return ()
    if not isinstance(labels, Mapping):
        raise TypeError("labels must be a mapping or None")
    return tuple((str(key), "" if labels[key] is None else str(labels[key]))
                 for key in sorted(labels, key=str))


class TypedMetricsRegistry:
    """Thread-safe typed metric registry with explicit collection."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._gauges: Dict[Tuple[str, Tuple[Tuple[str, str], ...]], float] = {}
        self._counters: Dict[Tuple[str, Tuple[Tuple[str, str], ...]], float] = {}
        self._intervals: Dict[Tuple[str, Tuple[Tuple[str, str], ...]], float] = {}
        self._distributions: Dict[Tuple[str, Tuple[Tuple[str, str], ...]], list[float]] = {}

    @staticmethod
    def _name(name: str) -> str:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("metric name must be a non-empty string")
        return name.strip()

    @staticmethod
    def _number(value: Any) -> float:
        if isinstance(value, bool):
            raise ValueError("metric value must be numeric")
        try:
            amount = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("metric value must be numeric") from exc
        if amount != amount or amount in (float("inf"), float("-inf")):
            raise ValueError("metric value must be finite")
        return amount

    def set_gauge(self, name: str, value: Any, labels: Optional[Mapping[str, Any]] = None) -> float:
        key = (self._name(name), _labels_key(labels))
        amount = self._number(value)
        with self._lock:
            self._gauges[key] = amount
        return amount

    def inc_counter(self, name: str, value: Any = 1.0,
                    labels: Optional[Mapping[str, Any]] = None) -> float:
        key = (self._name(name), _labels_key(labels))
        amount = self._number(value)
        with self._lock:
            self._counters[key] = self._counters.get(key, 0.0) + amount
            return self._counters[key]

    def inc_interval(self, name: str, value: Any = 1.0,
                     labels: Optional[Mapping[str, Any]] = None) -> float:
        key = (self._name(name), _labels_key(labels))
        amount = self._number(value)
        with self._lock:
            self._intervals[key] = self._intervals.get(key, 0.0) + amount
            return self._intervals[key]

    def observe(self, name: str, value: Any,
                labels: Optional[Mapping[str, Any]] = None,
                *, unit: str = "") -> int:
        key = (self._name(name), _labels_key(labels))
        amount = self._number(value)
        with self._lock:
            bucket = self._distributions.setdefault(key, [])
            bucket.append(amount)
            return len(bucket)

    # latency alias; callers pass milliseconds
    def observe_latency(self, name: str, ms: Any,
                        labels: Optional[Mapping[str, Any]] = None) -> int:
        return self.observe(name, ms, labels, unit="ms")

    def elapsed(self, name: str, started_at: float,
                labels: Optional[Mapping[str, Any]] = None) -> float:
        ms = max(0.0, (time.time() - float(started_at)) * 1000.0)
        self.observe_latency(name, ms, labels)
        return ms

    @staticmethod
    def _stats(values: Iterable[float]) -> Dict[str, Any]:
        rows = list(values)
        if not rows:
            return {"count": 0, "sum": 0.0, "min": None, "max": None, "mean": None}
        total = sum(rows)
        return {"count": len(rows), "sum": total, "min": min(rows),
                "max": max(rows), "mean": total / len(rows)}

    def collect(self, *, reset: bool = False) -> Dict[str, Any]:
        """Return deterministic typed series; optionally reset interval series."""
        with self._lock:
            def rows(mapping):
                return [
                    {"name": key[0], "labels": dict(key[1]),
                     "kind": METRIC_SCHEMA.get(key[0], ""),
                     "value": mapping[key]}
                    for key in sorted(mapping, key=lambda k: (k[0], k[1]))
                ]
            gauges = rows(self._gauges)
            counters = rows(self._counters)
            intervals = rows(self._intervals)
            distributions = []
            for key in sorted(self._distributions, key=lambda k: (k[0], k[1])):
                stats = self._stats(self._distributions[key])
                stats.update({"name": key[0], "labels": dict(key[1]),
                              "kind": METRIC_SCHEMA.get(key[0], DISTRIBUTION)})
                distributions.append(stats)
            snapshot = {
                "schema_version": 1,
                "gauges": gauges,
                "counters": counters,
                "interval_counters": intervals,
                "distributions": distributions,
                "schema": dict(METRIC_SCHEMA),
            }
            if reset:
                self._intervals.clear()
                self._distributions.clear()
            return snapshot

    def clear_interval(self) -> None:
        with self._lock:
            self._intervals.clear()
            self._distributions.clear()

    def reset(self) -> None:
        with self._lock:
            self._gauges.clear()
            self._counters.clear()
            self._intervals.clear()
            self._distributions.clear()


_LOCK = threading.RLock()
_REGISTRY: Optional[TypedMetricsRegistry] = None


def get_metrics() -> TypedMetricsRegistry:
    global _REGISTRY
    with _LOCK:
        if _REGISTRY is None:
            _REGISTRY = TypedMetricsRegistry()
        return _REGISTRY


def reset_for_tests() -> TypedMetricsRegistry:
    global _REGISTRY
    with _LOCK:
        _REGISTRY = TypedMetricsRegistry()
        return _REGISTRY


# Convenience helpers: never let a metric failure break a storage operation.
def _safe(action, *args, **kwargs) -> None:
    try:
        action(*args, **kwargs)
    except Exception:
        pass


def gauge(name: str, value: Any, labels: Optional[Mapping[str, Any]] = None) -> None:
    _safe(get_metrics().set_gauge, name, value, labels)


def counter(prefix: str, name: str, value: Any = 1.0,
            labels: Optional[Mapping[str, Any]] = None) -> None:
    _safe(get_metrics().inc_counter, prefix + "." + name if prefix else name, value, labels)


def interval(name: str, value: Any = 1.0,
             labels: Optional[Mapping[str, Any]] = None) -> None:
    _safe(get_metrics().inc_interval, name, value, labels)


def observe(name: str, value: Any,
            labels: Optional[Mapping[str, Any]] = None) -> None:
    _safe(get_metrics().observe, name, value, labels)


def latency(name: str, started_at: float,
            labels: Optional[Mapping[str, Any]] = None) -> None:
    _safe(get_metrics().elapsed, name, started_at, labels)


__all__ = [
    "COUNTER", "DISTRIBUTION", "GAUGE", "INTERVAL_COUNTER", "LATENCY_MS",
    "METRIC_SCHEMA", "TypedMetricsRegistry", "collect", "counter", "elapsed",
    "gauge", "get_metrics", "interval", "latency", "observe", "reset_for_tests",
]


def collect(*, reset: bool = False) -> Dict[str, Any]:
    return get_metrics().collect(reset=reset)


def elapsed(name: str, started_at: float,
            labels: Optional[Mapping[str, Any]] = None) -> float:
    return get_metrics().elapsed(name, started_at, labels)
