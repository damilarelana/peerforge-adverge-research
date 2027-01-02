"""Metrics registry for the observability subsystem.

Absolute path:
    /opt/peerforge

Provides a process-wide singleton :class:`MetricsRegistry` supporting
counters, gauges and histograms with:

* thread safety via a re-entrant lock on every public method,
* a cardinality cap (default 1000 distinct series; oldest evicted first),
* JSONL persistence through a bounded in-memory queue (default maxsize
  10000) with drop-oldest semantics and a ``dropped_count`` counter,
* idempotent registration and deterministic snapshot ordering,
* graceful handling of empty input, missing files and corrupt JSON lines.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import collections
import json
import math
import os
import threading
import time

CARDINALITY_CAP_DEFAULT = 1000
QUEUE_MAXSIZE_DEFAULT = 10000

_COUNTER = "counter"
_GAUGE = "gauge"
_HISTOGRAM = "histogram"


def _normalise_labels(labels) -> tuple:
    """Return a deterministic, hashable key for a labels mapping."""
    if labels is None:
        return ()
    if not isinstance(labels, dict):
        raise TypeError("labels must be a dict or None")
    items = []
    for key in sorted(labels.keys(), key=str):
        value = labels[key]
        if value is None:
            text = ""
        else:
            text = str(value)
        items.append((str(key), text))
    return tuple(items)


def _series_key(kind: str, name: str, labels_key: tuple) -> tuple:
    return (kind, str(name), labels_key)


def _valid_name(name) -> bool:
    return isinstance(name, str) and len(name) > 0


class MetricsRegistry:
    """Thread-safe registry for counters, gauges and histograms."""

    def __init__(
        self,
        cardinality_cap: int = CARDINALITY_CAP_DEFAULT,
        queue_maxsize: int = QUEUE_MAXSIZE_DEFAULT,
        persistence_path: str | None = None,
    ) -> None:
        if not isinstance(cardinality_cap, int) or cardinality_cap < 1:
            raise ValueError("cardinality_cap must be a positive int")
        if not isinstance(queue_maxsize, int) or queue_maxsize < 1:
            raise ValueError("queue_maxsize must be a positive int")
        self._cardinality_cap = int(cardinality_cap)
        self._queue_maxsize = int(queue_maxsize)
        self._persistence_path = persistence_path
        self._lock = threading.RLock()
        self._counters: dict[tuple, float] = {}
        self._gauges: dict[tuple, float] = {}
        self._histograms: dict[tuple, list[float]] = {}
        self._series_order: collections.OrderedDict[tuple, None] = collections.OrderedDict()
        self._meta: dict[tuple, dict] = {}
        self._queue: collections.deque[dict] = collections.deque()
        self._dropped_count = 0

    # -- internal helpers -------------------------------------------------

    def _enqueue(self, record: dict) -> None:
        with self._lock:
            if len(self._queue) >= self._queue_maxsize:
                self._queue.popleft()
                self._dropped_count += 1
            self._queue.append(record)

    def _register_series(self, key: tuple, name: str, labels_key: tuple) -> bool:
        """Track series creation order; evict oldest when over the cap.

        Returns True when the series was already known, False when new.
        """
        with self._lock:
            if key in self._series_order:
                self._series_order.move_to_end(key)
                return True
            while len(self._series_order) >= self._cardinality_cap:
                oldest, _ = self._series_order.popitem(last=False)
                self._counters.pop(oldest, None)
                self._gauges.pop(oldest, None)
                self._histograms.pop(oldest, None)
                self._meta.pop(oldest, None)
            self._series_order[key] = None
            self._meta[key] = {"name": name, "labels": dict(labels_key)}
            return False

    # -- counters ----------------------------------------------------------

    def inc_counter(self, name: str, value: float = 1.0, labels=None) -> float:
        """Increment a counter and return its new value (idempotent input)."""
        if not _valid_name(name):
            raise ValueError("metric name must be a non-empty string")
        try:
            amount = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("counter value must be numeric") from exc
        if math.isnan(amount) or math.isinf(amount):
            raise ValueError("counter value must be finite")
        labels_key = _normalise_labels(labels)
        key = _series_key(_COUNTER, name, labels_key)
        with self._lock:
            self._register_series(key, name, labels_key)
            current = self._counters.get(key, 0.0) + amount
            self._counters[key] = current
            self._enqueue(
                {
                    "ts": time.time(),
                    "kind": _COUNTER,
                    "op": "inc",
                    "name": name,
                    "labels": dict(labels_key),
                    "value": amount,
                    "total": current,
                }
            )
            return current

    def get_counter(self, name: str, labels=None) -> float:
        """Return the current counter value, 0.0 when unknown."""
        if not _valid_name(name):
            raise ValueError("metric name must be a non-empty string")
        labels_key = _normalise_labels(labels)
        key = _series_key(_COUNTER, name, labels_key)
        with self._lock:
            return float(self._counters.get(key, 0.0))

    # -- gauges ------------------------------------------------------------

    def set_gauge(self, name: str, value: float, labels=None) -> float:
        """Set a gauge to an absolute value and return it."""
        if not _valid_name(name):
            raise ValueError("metric name must be a non-empty string")
        try:
            amount = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("gauge value must be numeric") from exc
        if math.isnan(amount) or math.isinf(amount):
            raise ValueError("gauge value must be finite")
        labels_key = _normalise_labels(labels)
        key = _series_key(_GAUGE, name, labels_key)
        with self._lock:
            self._register_series(key, name, labels_key)
            self._gauges[key] = amount
            self._enqueue(
                {
                    "ts": time.time(),
                    "kind": _GAUGE,
                    "op": "set",
                    "name": name,
                    "labels": dict(labels_key),
                    "value": amount,
                }
            )
            return amount

    def get_gauge(self, name: str, labels=None):
        """Return the gauge value, or None when the series is unknown."""
        if not _valid_name(name):
            raise ValueError("metric name must be a non-empty string")
        labels_key = _normalise_labels(labels)
        key = _series_key(_GAUGE, name, labels_key)
        with self._lock:
            value = self._gauges.get(key)
            return None if value is None else float(value)

    # -- histograms --------------------------------------------------------

    def observe_histogram(self, name: str, value: float, labels=None) -> int:
        """Record one histogram observation; returns the observation count."""
        if not _valid_name(name):
            raise ValueError("metric name must be a non-empty string")
        try:
            amount = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("histogram value must be numeric") from exc
        if math.isnan(amount) or math.isinf(amount):
            raise ValueError("histogram value must be finite")
        labels_key = _normalise_labels(labels)
        key = _series_key(_HISTOGRAM, name, labels_key)
        with self._lock:
            self._register_series(key, name, labels_key)
            bucket = self._histograms.setdefault(key, [])
            bucket.append(amount)
            count = len(bucket)
            self._enqueue(
                {
                    "ts": time.time(),
                    "kind": _HISTOGRAM,
                    "op": "observe",
                    "name": name,
                    "labels": dict(labels_key),
                    "value": amount,
                    "count": count,
                }
            )
            return count

    def get_histogram_stats(self, name: str, labels=None) -> dict:
        """Return count/sum/min/max/mean for a histogram (zeros when empty)."""
        if not _valid_name(name):
            raise ValueError("metric name must be a non-empty string")
        labels_key = _normalise_labels(labels)
        key = _series_key(_HISTOGRAM, name, labels_key)
        with self._lock:
            values = list(self._histograms.get(key, []))
        if not values:
            return {"count": 0, "sum": 0.0, "min": None, "max": None, "mean": None}
        total = sum(values)
        return {
            "count": len(values),
            "sum": total,
            "min": min(values),
            "max": max(values),
            "mean": total / len(values),
        }

    # -- snapshots / persistence ------------------------------------------

    def snapshot(self) -> dict:
        """Return a deterministic snapshot of all series."""
        with self._lock:
            counters = {
                (name, labels): total
                for (name, labels), total in sorted(
                    ((k[1], k[2]), v) for k, v in self._counters.items()
                )
            }
            gauges = {
                (name, labels): total
                for (name, labels), total in sorted(
                    ((k[1], k[2]), v) for k, v in self._gauges.items()
                )
            }
            histograms = {}
            for key in sorted(self._histograms.keys(), key=str):
                _, name, labels_key = key
                values = list(self._histograms[key])
                total = sum(values)
                histograms[(name, labels_key)] = {
                    "count": len(values),
                    "sum": total,
                    "min": min(values) if values else None,
                    "max": max(values) if values else None,
                    "mean": (total / len(values)) if values else None,
                }
            flat: dict[str, float] = {}
            for (name, _labels), total in list(counters.items()) + list(gauges.items()):
                flat.setdefault(name, float(total))
            return {
                "counters": counters,
                "gauges": gauges,
                "histograms": histograms,
                "flat": flat,
                "series_count": len(self._series_order),
                "cardinality_cap": self._cardinality_cap,
                "queued": len(self._queue),
                "dropped_count": self._dropped_count,
            }

    def set_persistence_path(self, path: str | None) -> None:
        """Set (or clear with None) the JSONL persistence file path."""
        with self._lock:
            if path is not None and (not isinstance(path, str) or not path):
                raise ValueError("persistence path must be a non-empty string or None")
            self._persistence_path = path

    def flush(self, path: str | None = None) -> dict:
        """Append queued records to a JSONL file; returns a status dict.

        Missing parent directories are created. An empty queue still
        returns a status dict without touching the filesystem.
        """
        with self._lock:
            target = path if path is not None else self._persistence_path
            records = list(self._queue)
            self._queue.clear()
        if not records:
            return {"flushed": 0, "path": target, "dropped_count": self.dropped_count}
        if target is None or (isinstance(target, str) and not target):
            with self._lock:
                for record in records:
                    if len(self._queue) >= self._queue_maxsize:
                        self._queue.popleft()
                        self._dropped_count += 1
                    self._queue.append(record)
            return {
                "flushed": 0,
                "path": None,
                "error": "no persistence path configured",
                "dropped_count": self.dropped_count,
            }
        parent = os.path.dirname(os.path.abspath(target))
        try:
            os.makedirs(parent, exist_ok=True)
            with open(target, "a", encoding="utf-8") as handle:
                for record in records:
                    handle.write(json.dumps(record, sort_keys=True) + "\n")
        except OSError as exc:
            with self._lock:
                for record in records:
                    if len(self._queue) >= self._queue_maxsize:
                        self._queue.popleft()
                        self._dropped_count += 1
                    self._queue.append(record)
            return {"flushed": 0, "path": target, "error": str(exc), "dropped_count": self.dropped_count}
        return {"flushed": len(records), "path": target, "dropped_count": self.dropped_count}

    def load(self, path: str) -> dict:
        """Load counters/gauges/histograms from a JSONL file.

        Corrupt lines are skipped and counted. Missing files yield zero
        loaded records with an explanatory status (no exception raised).
        """
        loaded = 0
        skipped = 0
        if not isinstance(path, str) or not path:
            raise ValueError("path must be a non-empty string")
        if not os.path.exists(path):
            return {"loaded": 0, "skipped": 0, "missing": True, "path": path}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                lines = handle.readlines()
        except OSError as exc:
            return {"loaded": 0, "skipped": 0, "missing": False, "path": path, "error": str(exc)}
        for line in lines:
            text = line.strip()
            if not text:
                continue
            try:
                record = json.loads(text)
            except (json.JSONDecodeError, ValueError):
                skipped += 1
                continue
            if not isinstance(record, dict):
                skipped += 1
                continue
            kind = record.get("kind")
            name = record.get("name")
            if kind not in (_COUNTER, _GAUGE, _HISTOGRAM) or not _valid_name(name):
                skipped += 1
                continue
            raw_labels = record.get("labels", {})
            if raw_labels is None:
                raw_labels = {}
            if not isinstance(raw_labels, dict):
                skipped += 1
                continue
            try:
                labels_key = _normalise_labels(raw_labels)
                value = float(record.get("value", 0.0))
            except (TypeError, ValueError):
                skipped += 1
                continue
            if math.isnan(value) or math.isinf(value):
                skipped += 1
                continue
            key = _series_key(kind, name, labels_key)
            with self._lock:
                self._register_series(key, name, labels_key)
                if kind == _COUNTER:
                    if record.get("op") == "inc":
                        self._counters[key] = self._counters.get(key, 0.0) + value
                    else:
                        total = record.get("total", value)
                        try:
                            total = float(total)
                        except (TypeError, ValueError):
                            skipped += 1
                            continue
                        self._counters[key] = total
                elif kind == _GAUGE:
                    self._gauges[key] = value
                else:
                    self._histograms.setdefault(key, []).append(value)
            loaded += 1
        return {"loaded": loaded, "skipped": skipped, "missing": False, "path": path}

    @property
    def dropped_count(self) -> int:
        """Number of queued records dropped via drop-oldest overflow."""
        with self._lock:
            return self._dropped_count

    @property
    def queue_size(self) -> int:
        """Current number of buffered (unflushed) records."""
        with self._lock:
            return len(self._queue)

    @property
    def series_count(self) -> int:
        """Current number of distinct series under the cardinality cap."""
        with self._lock:
            return len(self._series_order)

    def clear(self) -> None:
        """Remove all series and queued records (keeps configuration)."""
        with self._lock:
            self._counters.clear()
            self._gauges.clear()
            self._histograms.clear()
            self._series_order.clear()
            self._meta.clear()
            self._queue.clear()
            self._dropped_count = 0


_REGISTRY_LOCK = threading.RLock()
_REGISTRY: MetricsRegistry | None = None


def get_registry() -> MetricsRegistry:
    """Return the process-wide singleton registry (created on first call)."""
    global _REGISTRY
    with _REGISTRY_LOCK:
        if _REGISTRY is None:
            _REGISTRY = MetricsRegistry()
        return _REGISTRY


def reset_for_tests(
    cardinality_cap: int = CARDINALITY_CAP_DEFAULT,
    queue_maxsize: int = QUEUE_MAXSIZE_DEFAULT,
) -> MetricsRegistry:
    """Replace the singleton with a fresh registry; returns the new one."""
    global _REGISTRY
    with _REGISTRY_LOCK:
        _REGISTRY = MetricsRegistry(
            cardinality_cap=cardinality_cap,
            queue_maxsize=queue_maxsize,
        )
        return _REGISTRY
