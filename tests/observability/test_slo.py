"""Absolute path: /opt/peerforge

SLO framework suite: 7 real tests covering uncalibrated defaults,
calibration, percentile math, breach detection, burn rate and the
empty-traffic contract.
"""

from __future__ import annotations

import pytest

from adverge.observability.slo import (
    CALIBRATED,
    DEFAULT_SLOS,
    STATUS_BREACHED,
    STATUS_OK,
    UNCALIBRATED,
    SLO,
    Measurement,
    measure,
)


def _spans_ms(values_ms):
    return [{"duration_ms": value} for value in values_ms]


def test_slo_defaults_are_uncalibrated_for_six_surfaces():
    assert set(DEFAULT_SLOS.keys()) == {
        "observability", "research", "collab", "security", "distributed", "dx",
    }
    for slo in DEFAULT_SLOS.values():
        assert slo.calibration == UNCALIBRATED
        assert "uncalibrated" in slo.to_dict()["calibration"]


def test_slo_calibrate_flips_label_and_validates():
    slo = SLO("probe", p50_ms=10.0, p95_ms=20.0, availability=0.99, error_budget=0.01)
    assert slo.calibration == UNCALIBRATED
    slo.calibrate(p50_ms=12.0, p95_ms=25.0)
    assert slo.calibration == CALIBRATED
    assert slo.p50_ms == 12.0 and slo.p95_ms == 25.0
    with pytest.raises(ValueError):
        SLO("bad", p50_ms=30.0, p95_ms=5.0, availability=0.99, error_budget=0.01)
    with pytest.raises(ValueError):
        slo.calibrate(p50_ms=99.0, p95_ms=1.0)


def test_slo_measure_computes_real_percentiles():
    slo = SLO("probe", p50_ms=1000.0, p95_ms=1000.0, availability=0.5, error_budget=1.0)
    results = measure({"flat": {}}, _spans_ms([10.0, 20.0, 30.0, 40.0]), slos={"probe": slo})
    item = results["probe"]
    assert item.to_dict()["observed_p50_ms"] == 20.0
    assert item.to_dict()["observed_p95_ms"] == 40.0
    assert item.status == STATUS_OK


def test_slo_measure_detects_breach_and_names_dimensions():
    slo = SLO("probe", p50_ms=5.0, p95_ms=6.0, availability=0.999, error_budget=0.0)
    snapshot = {"flat": {"bench.requests": 100.0, "bench.errors": 5.0}}
    results = measure(snapshot, _spans_ms([50.0, 60.0, 70.0]), slos={"probe": slo})
    item = results["probe"]
    assert item.status == STATUS_BREACHED
    assert set(item.breaches) >= {"p50_ms", "p95_ms", "error_budget"}


def test_slo_burn_rate_math():
    slo = SLO("probe", p50_ms=1000.0, p95_ms=1000.0, availability=0.9, error_budget=0.1)
    calm = Measurement(slo, 1.0, 2.0, 0.05, 10, {})
    assert calm.burn_rate() == pytest.approx(0.5)
    strict = SLO("strict", p50_ms=1000.0, p95_ms=1000.0, availability=0.9, error_budget=0.0)
    assert Measurement(strict, 1.0, 2.0, 0.0, 10, {}).burn_rate() == 0.0
    assert Measurement(strict, 1.0, 2.0, 0.01, 10, {}).burn_rate() == float("inf")


def test_slo_empty_spans_and_missing_snapshot_are_explicit():
    slo = SLO("probe", p50_ms=1000.0, p95_ms=1000.0, availability=0.9, error_budget=0.1)
    results = measure(None, [], slos={"probe": slo})
    item = results["probe"]
    assert item.to_dict()["span_count"] == 0
    assert item.to_dict()["observed_p50_ms"] == 0.0
    assert item.status == STATUS_OK


def test_slo_serialisation_round_trip_and_span_forms():
    slo = SLO.from_dict(DEFAULT_SLOS["dx"].to_dict())
    assert slo.to_dict() == DEFAULT_SLOS["dx"].to_dict()
    calibrated = SLO.from_dict({**slo.to_dict(), "calibration": CALIBRATED})
    assert calibrated.calibration == CALIBRATED
    mixed = [{"duration_seconds": 0.02}, 0.03]
    results = measure({"flat": {"requests": 10.0}}, mixed, slos={"probe": slo})
    assert results["probe"].to_dict()["span_count"] == 2
    with pytest.raises(ValueError):
        measure({}, [{"no_duration": 1}], slos={"probe": slo})
