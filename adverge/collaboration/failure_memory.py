"""EMA-weighted failure ledger with JSONL persistence.

Absolute path:
    /opt/peerforge

Each distinct event key carries an exponentially-weighted severity
score: ``score = alpha * severity + (1 - alpha) * previous`` with a
multiplicative time decay applied on read. ``record`` appends to a
JSONL file; ``recall`` returns the top-k entries by decayed score;
``reset`` clears memory and optionally removes the file. Corrupt
persistence lines are skipped and counted, never raised.

Hardware envelope: callers should keep at most ``MAX_CONCURRENT_AGENTS``
(4) ledger handles per process.

This module never imports from ``adverge/core`` and uses only the
Python standard library.
"""

from __future__ import annotations

import json
import math
import os
import time

MAX_CONCURRENT_AGENTS = 4
DEFAULT_ALPHA = 0.5
DEFAULT_DECAY = 0.99


def _check_alpha(alpha) -> float:
    try:
        value = float(alpha)
    except (TypeError, ValueError) as exc:
        raise ValueError("alpha must be numeric") from exc
    if math.isnan(value) or math.isinf(value) or value <= 0 or value > 1:
        raise ValueError("alpha must be in (0, 1]")
    return value


def _check_severity(severity) -> float:
    try:
        value = float(severity)
    except (TypeError, ValueError) as exc:
        raise ValueError("severity must be numeric") from exc
    if math.isnan(value) or math.isinf(value) or value < 0 or value > 1:
        raise ValueError("severity must be in [0, 1]")
    return value


class FailureMemory:
    """Ledger mapping event keys to EMA severity scores with decay."""

    def __init__(
        self,
        path: str | None = None,
        alpha: float = DEFAULT_ALPHA,
        decay: float = DEFAULT_DECAY,
    ) -> None:
        if path is not None and (not isinstance(path, str) or not path):
            raise ValueError("path must be a non-empty string or None")
        self._path = path
        self._alpha = _check_alpha(alpha)
        try:
            decay_value = float(decay)
        except (TypeError, ValueError) as exc:
            raise ValueError("decay must be numeric") from exc
        if math.isnan(decay_value) or math.isinf(decay_value) or decay_value <= 0 or decay_value > 1:
            raise ValueError("decay must be in (0, 1]")
        self._decay = decay_value
        self._scores: dict[str, float] = {}
        self._counts: dict[str, int] = {}
        self._updated: dict[str, float] = {}
        self._skipped_corrupt = 0

    def record(self, event: str, severity: float, timestamp: float | None = None) -> dict:
        """Record one failure observation; persists a JSONL line when configured."""
        if not isinstance(event, str) or not event:
            raise ValueError("event must be a non-empty string")
        level = _check_severity(severity)
        if timestamp is None:
            moment = time.time()
        else:
            try:
                moment = float(timestamp)
            except (TypeError, ValueError) as exc:
                raise ValueError("timestamp must be numeric or None") from exc
            if math.isnan(moment) or math.isinf(moment) or moment < 0:
                raise ValueError("timestamp must be a non-negative finite number")
        previous = self._scores.get(event, 0.0)
        updated = self._alpha * level + (1.0 - self._alpha) * previous
        self._scores[event] = updated
        self._counts[event] = int(self._counts.get(event, 0)) + 1
        self._updated[event] = moment
        persisted = False
        error = None
        if self._path is not None:
            parent = os.path.dirname(os.path.abspath(self._path))
            try:
                os.makedirs(parent, exist_ok=True)
                with open(self._path, "a", encoding="utf-8") as handle:
                    handle.write(json.dumps({"event": event, "severity": level, "ts": moment}, sort_keys=True) + "\n")
                persisted = True
            except OSError as exc:
                error = str(exc)
        return {"event": event, "score": updated, "count": self._counts[event], "persisted": persisted, "error": error}

    def _decayed(self, event: str, now: float) -> float:
        age = max(0.0, now - float(self._updated.get(event, now)))
        return float(self._scores[event]) * (self._decay ** age)

    def recall(self, k: int = 5, now: float | None = None) -> dict:
        """Return the top-k events by decayed EMA score, highest first."""
        try:
            limit = int(k)
        except (TypeError, ValueError) as exc:
            raise ValueError("k must be a positive int") from exc
        if limit < 1:
            raise ValueError("k must be a positive int")
        moment = time.time() if now is None else float(now)
        try:
            moment = float(moment)
        except (TypeError, ValueError) as exc:
            raise ValueError("now must be numeric or None") from exc
        ranked = sorted(
            (
                {"event": event, "score": self._decayed(event, moment), "count": self._counts[event]}
                for event in self._scores
            ),
            key=lambda row: (-row["score"], row["event"]),
        )
        return {"events": ranked[:limit], "total": len(ranked)}

    def load(self) -> dict:
        """Replay the JSONL file; corrupt lines are skipped and counted."""
        if self._path is None:
            return {"loaded": 0, "skipped_corrupt": 0, "missing": False, "detail": "no persistence path configured"}
        if not os.path.exists(self._path):
            return {"loaded": 0, "skipped_corrupt": 0, "missing": True, "detail": "persistence file absent"}
        loaded = 0
        skipped = 0
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                lines = handle.readlines()
        except OSError as exc:
            return {"loaded": 0, "skipped_corrupt": 0, "missing": False, "detail": "cannot read file: %s" % exc}
        for line in lines:
            text = line.strip()
            if not text:
                continue
            try:
                record = json.loads(text)
            except (json.JSONDecodeError, ValueError):
                skipped += 1
                continue
            if not isinstance(record, dict) or not isinstance(record.get("event"), str) or not record["event"]:
                skipped += 1
                continue
            try:
                level = _check_severity(record.get("severity"))
            except ValueError:
                skipped += 1
                continue
            moment = record.get("ts", time.time())
            try:
                moment = float(moment)
            except (TypeError, ValueError):
                skipped += 1
                continue
            previous = self._scores.get(record["event"], 0.0)
            self._scores[record["event"]] = self._alpha * level + (1.0 - self._alpha) * previous
            self._counts[record["event"]] = int(self._counts.get(record["event"], 0)) + 1
            self._updated[record["event"]] = moment
            loaded += 1
        self._skipped_corrupt += skipped
        return {"loaded": loaded, "skipped_corrupt": skipped, "missing": False, "detail": "replayed persistence file"}

    def reset(self, delete_file: bool = False) -> dict:
        """Clear in-memory scores; optionally removes the persistence file."""
        self._scores.clear()
        self._counts.clear()
        self._updated.clear()
        self._skipped_corrupt = 0
        removed = False
        error = None
        if delete_file and self._path is not None and os.path.exists(self._path):
            try:
                os.remove(self._path)
                removed = True
            except OSError as exc:
                error = str(exc)
        return {"reset": True, "file_removed": removed, "error": error}

    @property
    def skipped_corrupt(self) -> int:
        """Corrupt persistence lines skipped so far."""
        return self._skipped_corrupt
