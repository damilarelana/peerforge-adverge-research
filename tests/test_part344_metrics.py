#!/usr/bin/env python3
"""PART 344 — the observability numbers are measured, not named.

The route used to answer with three metric names and no values. These checks are
about the arithmetic and about the wire: percentiles, the error rate, the time
window, and one real HTTP request landing in the recorder.
"""
from __future__ import annotations

import json
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
# gui/backend lives beside this tests/ directory (development/code), not at the
# four-root checkout root; resolving it from the test file keeps the module
# importable when this file runs alone, instead of relying on another module
# having already put the directory on sys.path.
CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE / "gui/backend"))

import metrics  # noqa: E402
import main as backend  # noqa: E402


@pytest.fixture(autouse=True)
def clean():
    metrics.reset()
    yield
    metrics.reset()


def test_t344_01_percentiles_of_known_samples():
    now = 1000.0
    for ms in (10, 20, 30, 40, 50, 60, 70, 80, 90, 100):
        metrics.record("/api/v3/x", 200, ms, at=now)
    snap = metrics.snapshot(now=now)
    assert snap["samples"] == 10
    assert snap["latency_p50_ms"] == 50.0
    assert snap["latency_p99_ms"] == 100.0
    assert snap["error_rate"] == 0.0


def test_t344_02_empty_window_is_none_and_says_so():
    snap = metrics.snapshot()
    assert snap["samples"] == 0
    assert snap["latency_p50_ms"] is None
    assert snap["latency_p99_ms"] is None
    assert snap["error_rate"] is None
    assert snap["throughput_per_s"] is None
    facts = metrics.facts()
    assert facts["latency"] == "no samples yet"
    assert facts["errors"] == "no samples yet"


def test_t344_03_error_rate_counts_4xx_and_5xx():
    now = 5000.0
    metrics.record("/api/v3/x", 200, 1.0, at=now)
    metrics.record("/api/v3/x", 200, 1.0, at=now)
    metrics.record("/api/v3/x", 404, 1.0, at=now)
    metrics.record("/api/v3/x", 500, 1.0, at=now)
    assert metrics.snapshot(now=now)["error_rate"] == 0.5


def test_t344_04_samples_outside_the_window_are_dropped():
    now = 9000.0
    metrics.record("/api/v3/x", 200, 5.0, at=now - 400)   # outside 300 s
    metrics.record("/api/v3/x", 200, 7.0, at=now - 10)    # inside
    snap = metrics.snapshot(window_seconds=300, now=now)
    assert snap["samples"] == 1
    assert snap["latency_p50_ms"] == 7.0


def test_t344_05_throughput_is_per_second_over_the_span():
    now = 2000.0
    for offset in (0.0, 0.5, 1.0, 1.5):
        metrics.record("/api/v3/x", 200, 1.0, at=now - 2.0 + offset)
    snap = metrics.snapshot(now=now)
    # Four samples, the oldest two seconds before "now" → 4 / 2.0 = 2 req/s.
    # The denominator runs to the moment of the snapshot, not to the newest
    # sample: a burst that stopped a minute ago is not still running at its old
    # rate, and a rate that keeps claiming it is a number nobody can act on.
    assert snap["throughput_per_s"] == 2.0


def test_t344_06_route_returns_measurements_not_names():
    metrics.record("/api/v3/x", 200, 12.0)
    status, body = backend.h_observability({})
    payload = body["payload"]
    assert status == 200
    for key in ("window", "samples", "latency", "errors", "throughput"):
        assert key in payload, key
    assert payload["samples"] == "1"
    assert "ms" in payload["latency"]
    assert payload["errors"].endswith("of 1")


def test_t344_07_a_real_request_is_recorded():
    server = ThreadingHTTPServer(("127.0.0.1", 0), backend.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        url = "http://127.0.0.1:%d/api/v3/observability/status" % port
        with urllib.request.urlopen(url, timeout=5) as response:
            first = json.loads(response.read().decode("utf-8"))["payload"]
        with urllib.request.urlopen(url, timeout=5) as response:
            second = json.loads(response.read().decode("utf-8"))["payload"]
    finally:
        server.shutdown()
        server.server_close()
    assert int(first["samples"]) == 0 or first["samples"] == "0"
    assert int(second["samples"]) >= 1
    assert "ms" in second["latency"]


def test_t344_08_static_assets_are_not_recorded():
    server = ThreadingHTTPServer(("127.0.0.1", 0), backend.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=5) as response:
            response.read()
    finally:
        server.shutdown()
        server.server_close()
    assert metrics.snapshot()["samples"] == 0
