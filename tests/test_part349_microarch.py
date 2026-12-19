#!/usr/bin/env python3
"""PART 349 — the microarchitectural probe: scoped, honest about absence, relative.

Eight checks. The `perf`-absent path is exercised by monkeypatching the probe's
own predicate, so the suite passes on a machine that has never installed `perf`
and on one that has.
"""
from __future__ import annotations

from pathlib import Path
import sys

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
sys.path.insert(0, str(ROOT))

from adverge.retrieval import microarch_probe as probe  # noqa: E402


def test_t349_13_scope_is_the_resolved_retrieval_package():
    inside = Path(probe.__file__).resolve().parent / "merge.py"
    assert probe.in_scope(inside) is True
    assert probe.in_scope(Path("/tmp/adverge/retrieval/x.py")) is False
    assert probe.in_scope(ROOT / "development" / "code" / "adverge" / "retrieval" / "boundary.py") is True


def test_t349_14_the_event_follows_the_architecture():
    assert probe._events_for_platform("x86_64") == ["ld_blocks.store_forward"]
    assert probe._events_for_platform("AMD64") == ["ld_blocks.store_forward"]
    assert probe._events_for_platform("aarch64") == ["ld_blocks_partial"]
    assert probe._events_for_platform("arm64") == ["ld_blocks_partial"]
    assert probe._events_for_platform("s390x") == []


def test_t349_15_a_module_outside_the_package_is_not_measured():
    result = probe.measure_hot_path(Path("/tmp/anything.py"))
    assert result["skipped"] == "outside_scope"
    assert "failures_per_million_calls" not in result


def test_t349_16_too_few_calls_is_skipped_not_a_small_number():
    result = probe.measure_hot_path(Path(probe.__file__).resolve().parent / "merge.py", n_calls=10)
    assert result["skipped"] == "too_few_calls"


def test_t349_17_missing_perf_is_skipped_never_zero(monkeypatch):
    monkeypatch.setattr(probe, "_perf_available", lambda: False)
    result = probe.measure_hot_path(Path(probe.__file__).resolve().parent / "merge.py", n_calls=200_000)
    assert result == {"skipped": "perf_not_available", "platform": probe.platform.machine()}


def test_t349_18_an_unknown_architecture_is_skipped(monkeypatch):
    monkeypatch.setattr(probe, "_perf_available", lambda: True)
    monkeypatch.setattr(probe, "_events_for_platform", lambda machine=None: [])
    result = probe.measure_hot_path(Path(probe.__file__).resolve().parent / "merge.py", n_calls=200_000)
    assert result["skipped"] == "no_platform_event"


def test_t349_19_a_skipped_measurement_did_not_meet_or_fail_the_budget():
    verdict = probe.within_budget({"skipped": "perf_not_available"}, 50)
    assert verdict["met"] is None and verdict["skipped"] == "perf_not_available"


def test_t349_20_a_measurement_is_compared_to_the_budget_it_names():
    assert probe.within_budget({"failures_per_million_calls": 12.0}, 50)["met"] is True
    assert probe.within_budget({"failures_per_million_calls": 80.0}, 50)["met"] is False


def test_t349_25_the_probe_has_a_caller_and_an_unmeasured_budget_is_not_a_pass(tmp_path):
    """CHK-1240: a module without a caller is not built. The report tool is it."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "microarch_report", ROOT / "design/specs/audits/microarch_report.py")
    report_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report_module)
    report = report_module.run(["merge.py"], 1000, 50)
    assert report["rows"][0]["module"] == "merge.py"
    assert report["rows"][0]["verdict"]["met"] is None
    assert report["platform_relative"] is True
