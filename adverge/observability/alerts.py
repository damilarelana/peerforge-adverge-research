"""Threshold alerting rules for the observability subsystem.

Absolute path:
    /opt/peerforge

Evaluates numeric metric snapshots against threshold rules, applies a
per-rule dedup window so repeat firings are suppressed, and persists
fired alerts to JSONL through a bounded drop-oldest queue.

Handles non-dict snapshots, missing metrics and NaN values by skipping
them (never raising during :meth:`AlertManager.evaluate`).

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import collections
import json
import math
import os
import threading
import time

QUEUE_MAXSIZE_DEFAULT = 10000

SEVERITY_INFO = "info"
SEVERITY_WARNING = "warning"
SEVERITY_CRITICAL = "critical"
SEVERITIES = (SEVERITY_INFO, SEVERITY_WARNING, SEVERITY_CRITICAL)

_OPERATORS = ("gt", "gte", "lt", "lte", "eq")


def _is_finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _compare(operator: str, observed: float, threshold: float) -> bool:
    if operator == "gt":
        return observed > threshold
    if operator == "gte":
        return observed >= threshold
    if operator == "lt":
        return observed < threshold
    if operator == "lte":
        return observed <= threshold
    if operator == "eq":
        return observed == threshold
    return False


class AlertRule:
    """A single threshold rule evaluated against metric snapshots."""

    def __init__(
        self,
        name: str,
        metric: str,
        operator: str = "gt",
        threshold: float = 0.0,
        severity: str = SEVERITY_WARNING,
        dedup_seconds: float = 300.0,
        description: str = "",
    ) -> None:
        if not isinstance(name, str) or not name:
            raise ValueError("rule name must be a non-empty string")
        if not isinstance(metric, str) or not metric:
            raise ValueError("rule metric must be a non-empty string")
        if operator not in _OPERATORS:
            raise ValueError("operator must be one of %s" % (", ".join(_OPERATORS),))
        try:
            limit = float(threshold)
        except (TypeError, ValueError) as exc:
            raise ValueError("threshold must be numeric") from exc
        if math.isnan(limit) or math.isinf(limit):
            raise ValueError("threshold must be finite")
        if severity not in SEVERITIES:
            raise ValueError("severity must be one of %s" % (", ".join(SEVERITIES),))
        try:
            window = float(dedup_seconds)
        except (TypeError, ValueError) as exc:
            raise ValueError("dedup_seconds must be numeric") from exc
        if math.isnan(window) or window < 0:
            raise ValueError("dedup_seconds must be a non-negative finite number")
        self.name = name
        self.metric = metric
        self.operator = operator
        self.threshold = limit
        self.severity = severity
        self.dedup_seconds = window
        self.description = description if isinstance(description, str) else ""

    def to_dict(self) -> dict:
        """Return the rule as a JSON-serialisable dict."""
        return {
            "name": self.name,
            "metric": self.metric,
            "operator": self.operator,
            "threshold": self.threshold,
            "severity": self.severity,
            "dedup_seconds": self.dedup_seconds,
            "description": self.description,
        }


class AlertManager:
    """Holds rules, evaluates snapshots, and persists fired alerts."""

    def __init__(self, queue_maxsize: int = QUEUE_MAXSIZE_DEFAULT, persistence_path: str | None = None) -> None:
        if not isinstance(queue_maxsize, int) or queue_maxsize < 1:
            raise ValueError("queue_maxsize must be a positive int")
        self._queue_maxsize = int(queue_maxsize)
        self._persistence_path = persistence_path
        self._lock = threading.RLock()
        self._rules: dict[str, AlertRule] = {}
        self._last_fired: dict[str, float] = {}
        self._queue: collections.deque[dict] = collections.deque()
        self._dropped_count = 0
        self._history: list[dict] = []

    def add_rule(self, rule: AlertRule) -> None:
        """Register a rule idempotently (same name replaces the old rule)."""
        if not isinstance(rule, AlertRule):
            raise TypeError("rule must be an AlertRule instance")
        with self._lock:
            self._rules[rule.name] = rule

    def remove_rule(self, name: str) -> bool:
        """Remove a rule by name; returns True when a rule was removed."""
        with self._lock:
            if name in self._rules:
                del self._rules[name]
                self._last_fired.pop(name, None)
                return True
            return False

    def list_rules(self) -> list[dict]:
        """Return all rules as dicts in deterministic (name-sorted) order."""
        with self._lock:
            return [self._rules[name].to_dict() for name in sorted(self._rules.keys())]

    def clear_rules(self) -> None:
        """Remove all rules and dedup state."""
        with self._lock:
            self._rules.clear()
            self._last_fired.clear()

    def evaluate(self, metrics_snapshot, now: float | None = None) -> list[dict]:
        """Evaluate rules against a snapshot; returns the newly fired alerts.

        Never raises on bad input: non-dict snapshots yield an empty list,
        and non-numeric/NaN metric values are skipped per rule.
        """
        if not isinstance(metrics_snapshot, dict):
            return []
        try:
            current = float(now) if now is not None else time.time()
        except (TypeError, ValueError):
            current = time.time()
        if math.isnan(current):
            current = time.time()
        flat = metrics_snapshot.get("flat", metrics_snapshot)
        if not isinstance(flat, dict):
            return []
        fired: list[dict] = []
        with self._lock:
            rules = [self._rules[name] for name in sorted(self._rules.keys())]
        for rule in rules:
            observed = flat.get(rule.metric)
            if isinstance(observed, bool) or not isinstance(observed, (int, float)):
                continue
            observed_float = float(observed)
            if math.isnan(observed_float) or math.isinf(observed_float):
                continue
            if not _compare(rule.operator, observed_float, rule.threshold):
                continue
            with self._lock:
                last = self._last_fired.get(rule.name)
            if last is not None and (current - last) < rule.dedup_seconds:
                continue
            alert = {
                "rule": rule.name,
                "metric": rule.metric,
                "operator": rule.operator,
                "threshold": rule.threshold,
                "observed": observed_float,
                "severity": rule.severity,
                "ts": current,
                "description": rule.description,
            }
            with self._lock:
                self._last_fired[rule.name] = current
                self._history.append(alert)
                if len(self._queue) >= self._queue_maxsize:
                    self._queue.popleft()
                    self._dropped_count += 1
                self._queue.append(alert)
            fired.append(alert)
        return fired

    def history(self, severity: str | None = None, limit: int | None = None) -> list[dict]:
        """Return fired-alert history, optionally filtered by severity."""
        with self._lock:
            items = list(self._history)
        if severity is not None:
            if severity not in SEVERITIES:
                raise ValueError("severity must be one of %s" % (", ".join(SEVERITIES),))
            items = [item for item in items if item.get("severity") == severity]
        if limit is not None:
            try:
                count = int(limit)
            except (TypeError, ValueError) as exc:
                raise ValueError("limit must be an int or None") from exc
            if count < 0:
                raise ValueError("limit must be non-negative")
            items = items[:count]
        return [dict(item) for item in items]

    def set_persistence_path(self, path: str | None) -> None:
        """Set (or clear with None) the JSONL persistence file path."""
        with self._lock:
            if path is not None and (not isinstance(path, str) or not path):
                raise ValueError("persistence path must be a non-empty string or None")
            self._persistence_path = path

    def flush(self, path: str | None = None) -> dict:
        """Append queued alerts to a JSONL file; returns a status dict."""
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
        """Load fired alerts from JSONL into history; corrupt lines skipped."""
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
            if not isinstance(record, dict) or "rule" not in record or "observed" not in record:
                skipped += 1
                continue
            with self._lock:
                self._history.append(record)
            loaded += 1
        return {"loaded": loaded, "skipped": skipped, "missing": False, "path": path}

    def clear(self) -> None:
        """Discard history, queue contents and dedup state (keeps rules)."""
        with self._lock:
            self._history.clear()
            self._queue.clear()
            self._last_fired.clear()
            self._dropped_count = 0

    @property
    def dropped_count(self) -> int:
        """Number of queued alerts dropped via drop-oldest overflow."""
        with self._lock:
            return self._dropped_count

    @property
    def queue_size(self) -> int:
        """Current number of buffered (unflushed) alerts."""
        with self._lock:
            return len(self._queue)


_MANAGER_LOCK = threading.RLock()
_MANAGER: AlertManager | None = None


def get_alert_manager() -> AlertManager:
    """Return the process-wide alert manager (created on first call)."""
    global _MANAGER
    with _MANAGER_LOCK:
        if _MANAGER is None:
            _MANAGER = AlertManager()
        return _MANAGER


def reset_for_tests(queue_maxsize: int = QUEUE_MAXSIZE_DEFAULT) -> AlertManager:
    """Replace the process-wide manager; returns the fresh instance."""
    global _MANAGER
    with _MANAGER_LOCK:
        _MANAGER = AlertManager(queue_maxsize=queue_maxsize)
        return _MANAGER
