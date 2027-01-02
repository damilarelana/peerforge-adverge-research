#!/usr/bin/env python3
"""Request metrics for the console's own API (PART 344).

The observability route used to answer with three metric *names* and no values:
`{"metrics": ["latency_p99", "error_rate", "throughput"]}`. A panel that says
"latency_p99" and nothing else is a label pretending to be a measurement, and
the Observatory destination had nothing to show because nothing was ever
recorded.

This module is the recorder. Every API response passes through `record()`, which
appends one sample to a bounded ring buffer; `snapshot()` reduces the window to
the four numbers the panel shows. Stdlib only, lock-protected, no timers: the
cost of recording is one list append and a float subtraction per request.

Two rules that matter more than the arithmetic:

  * an empty window is `None`, never `0` — a service that has answered nothing
    has not answered in 0 milliseconds;
  * the window is a *time* window, so a throughput number is requests per second
    over the time the samples actually span, not over a nominal minute.
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque

WINDOW_SECONDS = 300
MAX_SAMPLES = 5000

_lock = threading.Lock()
_samples: "deque[tuple[float, str, int, float]]" = deque(maxlen=MAX_SAMPLES)


def record(path: str, status: int, duration_ms: float, at: float | None = None) -> None:
    """Append one request sample. Called by the HTTP layer, never by a handler."""
    stamp = time.time() if at is None else float(at)
    with _lock:
        _samples.append((stamp, path, int(status), float(duration_ms)))


def reset() -> None:
    """Drop every sample. Tests use it; the server never calls it."""
    with _lock:
        _samples.clear()


def _percentile(sorted_values, fraction: float) -> float:
    """Nearest-rank percentile of a sorted list; the caller guarantees it is not empty."""
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    index = max(0, min(len(sorted_values) - 1,
                       int(math.ceil(fraction * len(sorted_values))) - 1))
    return float(sorted_values[index])


def snapshot(window_seconds: int = WINDOW_SECONDS, now: float | None = None) -> dict:
    """The window's four numbers, with `None` where nothing has been measured."""
    moment = time.time() if now is None else float(now)
    cutoff = moment - float(window_seconds)
    with _lock:
        live = [row for row in _samples if row[0] >= cutoff]

    if not live:
        return {
            "window_seconds": int(window_seconds),
            "samples": 0,
            "latency_p50_ms": None,
            "latency_p99_ms": None,
            "error_rate": None,
            "throughput_per_s": None,
        }

    durations = sorted(row[3] for row in live)
    errors = sum(1 for row in live if row[2] >= 400)
    span = max(moment - min(row[0] for row in live), 0.0)
    # One request is a throughput of one per the time it took to observe it; the
    # floor keeps a burst of forty requests from reading as thousands per second.
    span = max(span, 1.0)
    return {
        "window_seconds": int(window_seconds),
        "samples": len(live),
        "latency_p50_ms": round(_percentile(durations, 0.50), 3),
        "latency_p99_ms": round(_percentile(durations, 0.99), 3),
        "error_rate": round(errors / float(len(live)), 4),
        "throughput_per_s": round(len(live) / span, 3),
    }


def facts(window_seconds: int = WINDOW_SECONDS) -> dict:
    """The panel's facts: one string per number, in the words a person reads."""
    snap = snapshot(window_seconds)
    # The same measurement in the form a renderer can lay out. The strings above
    # are for a reader; these are for a tile, and they come from one snapshot so
    # the two cannot disagree. An unmeasured value stays `None`.
    numbers = {
        "window_seconds": snap["window_seconds"],
        "samples": snap["samples"],
        "latency_p50_ms": snap["latency_p50_ms"],
        "latency_p99_ms": snap["latency_p99_ms"],
        "error_rate": snap["error_rate"],
        "throughput_per_s": snap["throughput_per_s"],
    }
    if not snap["samples"]:
        empty = "no samples yet"
        return {
            "window": "%d s" % snap["window_seconds"],
            "samples": "0",
            "latency": empty,
            "errors": empty,
            "throughput": empty,
            "numbers": numbers,
        }
    return {
        "window": "%d s" % snap["window_seconds"],
        "samples": str(snap["samples"]),
        "latency": "p50 %.1f ms · p99 %.1f ms" % (snap["latency_p50_ms"],
                                                  snap["latency_p99_ms"]),
        "errors": "%.1f %% of %d" % (snap["error_rate"] * 100.0, snap["samples"]),
        "throughput": "%.2f req/s" % snap["throughput_per_s"],
        "numbers": numbers,
    }
