#!/usr/bin/env python3
"""PART 347 — the Observatory's health is measured, and the inspector is a panel.

The node program checks the three behaviours a browser was measured on: five
checks mapped to three states, an inspector that renders Status/Health/Links, and
six tiles from one snapshot. This module runs it, then checks the two Python
facts the browser cannot see: the payload's `numbers` and the stream frame that
carries it.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
NODE_TEST = CHECKOUT / "design/specs/audits/part347_refimpl/inspector_test.js"

sys.path.insert(0, str(ROOT / "gui/backend"))
import main as backend  # noqa: E402
import metrics  # noqa: E402


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_t347_01_the_inspector_harness_passes():
    proc = subprocess.run(["node", str(NODE_TEST), str(ROOT)],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout[-800:] + proc.stderr[-400:]
    assert "SUMMARY: 12/12" in proc.stdout, proc.stdout[-400:]


def test_t347_02_the_payload_carries_numbers_and_strings_from_one_snapshot():
    payload = backend.h_observability(None)[1]["payload"]
    assert "numbers" in payload
    numbers = payload["numbers"]
    assert numbers["samples"] == int(payload["samples"])
    assert numbers["window_seconds"] == int(payload["window"].split()[0])
    if numbers["samples"]:
        assert "%.1f ms" % numbers["latency_p50_ms"] in payload["latency"]
        assert "%.2f req/s" % numbers["throughput_per_s"] == payload["throughput"]
    else:
        assert payload["latency"] == "no samples yet"
        assert numbers["latency_p50_ms"] is None


def test_t347_03_an_unmeasured_number_is_none_never_zero():
    metrics.reset()
    numbers = metrics.facts()["numbers"]
    assert numbers["samples"] == 0
    for key in ("latency_p50_ms", "latency_p99_ms", "error_rate", "throughput_per_s"):
        assert numbers[key] is None, key


def test_t347_04_the_stream_frame_passes_numbers_through():
    frame = backend.panel_items({"service": "observability", "samples": "0",
                                 "numbers": {"samples": 0}})
    assert "numbers: 1 field(s)" not in frame
    assert any(line.startswith("service:") for line in frame)


def test_t347_05_the_metrics_route_names_four_metrics_but_six_numbers():
    payload = backend.h_observability(None)[1]["payload"]
    assert len(payload["metrics"]) == 4
    assert len(payload["numbers"]) == 6
