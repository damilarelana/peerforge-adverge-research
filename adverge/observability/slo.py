"""Service-level-objective framework for six Adverge surfaces.

Absolute path:
    /opt/peerforge

Defines :class:`SLO` targets for the observability, research, collab,
security, distributed and dx surfaces, and evaluates them with
:func:`measure` against real local data: p50/p95 latencies computed from
actual span durations and error rates derived from the metrics snapshot.
No latency or availability numbers are asserted as production facts:
every default carries ``calibration = "initial-targets-uncalibrated"``
until :meth:`SLO.calibrate` ingests local measurements and flips the
label to ``"calibrated-from-local-measurements"``.

Each :class:`Measurement` reports ``status`` as exactly ``"ok"`` or
``"breached"`` plus the list of breached dimensions, and
:meth:`Measurement.burn_rate` reports the error-budget burn rate
(observed error rate divided by the allowed error budget; values above
1.0 consume budget faster than allowed).

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

SURFACES: Sequence[str] = (
    "observability",
    "research",
    "collab",
    "security",
    "distributed",
    "dx",
)

UNCALIBRATED = "initial-targets-uncalibrated"
CALIBRATED = "calibrated-from-local-measurements"

STATUS_OK = "ok"
STATUS_BREACHED = "breached"


def _check_latency(value: object, label: str) -> float:
    if isinstance(value, bool):
        raise TypeError("%s must be numeric, got bool" % label)
    if not isinstance(value, (int, float)):
        raise TypeError("%s must be numeric" % label)
    amount = float(value)
    if amount != amount or amount in (float("inf"), float("-inf")):
        raise ValueError("%s must be finite" % label)
    if amount <= 0:
        raise ValueError("%s must be positive" % label)
    return amount


def _check_ratio(value: object, label: str, allow_zero: bool = False) -> float:
    if isinstance(value, bool):
        raise TypeError("%s must be numeric, got bool" % label)
    if not isinstance(value, (int, float)):
        raise TypeError("%s must be numeric" % label)
    amount = float(value)
    if amount != amount or amount in (float("inf"), float("-inf")):
        raise ValueError("%s must be finite" % label)
    if allow_zero:
        if not 0.0 <= amount <= 1.0:
            raise ValueError("%s must lie in [0, 1]" % label)
    else:
        if not 0.0 < amount <= 1.0:
            raise ValueError("%s must lie in (0, 1]" % label)
    return amount


def _percentile(sorted_values: list[float], quantile: float) -> float:
    n = len(sorted_values)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_values[0]
    rank = math.ceil(quantile * n) - 1
    if rank < 0:
        rank = 0
    if rank >= n:
        rank = n - 1
    return sorted_values[rank]


def _span_duration_ms(span: object) -> float:
    if isinstance(span, bool):
        raise ValueError("span entries must be mappings, objects or numbers")
    if isinstance(span, (int, float)):
        seconds = float(span)
    elif isinstance(span, dict):
        if "duration_ms" in span:
            try:
                return max(0.0, float(span["duration_ms"]))
            except (TypeError, ValueError) as exc:
                raise ValueError("span duration_ms must be numeric") from exc
        if "duration_seconds" in span:
            try:
                seconds = float(span["duration_seconds"])
            except (TypeError, ValueError) as exc:
                raise ValueError("span duration_seconds must be numeric") from exc
        else:
            raise ValueError("span mapping has neither duration_ms nor duration_seconds")
    else:
        seconds_attr = getattr(span, "duration_seconds", None)
        ms_attr = getattr(span, "duration_ms", None)
        record = None
        if callable(getattr(span, "to_record", None)):
            try:
                record = span.to_record()
            except Exception:
                record = None
        if isinstance(record, dict):
            return _span_duration_ms(record)
        if ms_attr is not None and not callable(ms_attr):
            try:
                return max(0.0, float(ms_attr))
            except (TypeError, ValueError) as exc:
                raise ValueError("span duration_ms must be numeric") from exc
        if seconds_attr is not None and not callable(seconds_attr):
            try:
                seconds = float(seconds_attr)
            except (TypeError, ValueError) as exc:
                raise ValueError("span duration_seconds must be numeric") from exc
        else:
            raise ValueError("span object exposes no duration attribute")
    if seconds != seconds or seconds in (float("inf"), float("-inf")):
        raise ValueError("span duration must be finite")
    return max(0.0, seconds * 1000.0)


def _error_rate_from_snapshot(snapshot: object) -> tuple[float, dict]:
    if snapshot is None:
        return 0.0, {"errors": 0.0, "total": 0.0, "note": "no snapshot provided; error rate treated as 0.0"}
    if not isinstance(snapshot, dict):
        raise TypeError("registry_snapshot must be a dict or None")
    flat = snapshot.get("flat", snapshot)
    if not isinstance(flat, dict):
        raise TypeError("registry snapshot flat view must be a dict")
    errors = 0.0
    total = 0.0
    for name, value in flat.items():
        try:
            amount = float(value)
        except (TypeError, ValueError):
            continue
        if amount != amount or amount in (float("inf"), float("-inf")):
            continue
        lowered = str(name).lower()
        if "error" in lowered or "fail" in lowered:
            errors += amount
        if "request" in lowered or "total" in lowered or "operation" in lowered:
            total += amount
    if total <= 0:
        return 0.0, {"errors": errors, "total": 0.0, "note": "no request counters observed; error rate treated as 0.0"}
    return min(1.0, errors / total), {"errors": errors, "total": total, "note": "derived from snapshot counters"}


class SLO:
    """One latency plus availability objective for a named surface."""

    def __init__(
        self,
        name: str,
        p50_ms: float,
        p95_ms: float,
        availability: float,
        error_budget: float,
    ) -> None:
        if not isinstance(name, str) or not name:
            raise ValueError("name must be a non-empty string")
        p50_value = _check_latency(p50_ms, "p50_ms")
        p95_value = _check_latency(p95_ms, "p95_ms")
        if p95_value < p50_value:
            raise ValueError("p95_ms must be at least p50_ms")
        availability_value = _check_ratio(availability, "availability")
        budget_value = _check_ratio(error_budget, "error_budget", allow_zero=True)
        self._name = name
        self._p50_ms = p50_value
        self._p95_ms = p95_value
        self._availability = availability_value
        self._error_budget = budget_value
        self._calibration = UNCALIBRATED

    @property
    def name(self) -> str:
        """Surface name this objective governs."""
        return self._name

    @property
    def p50_ms(self) -> float:
        """Target median latency in milliseconds."""
        return self._p50_ms

    @property
    def p95_ms(self) -> float:
        """Target 95th-percentile latency in milliseconds."""
        return self._p95_ms

    @property
    def availability(self) -> float:
        """Target availability ratio in (0, 1]."""
        return self._availability

    @property
    def error_budget(self) -> float:
        """Allowed error ratio in [0, 1]."""
        return self._error_budget

    @property
    def calibration(self) -> str:
        """Calibration label; uncalibrated until :meth:`calibrate` runs."""
        return self._calibration

    def calibrate(
        self,
        p50_ms: float | None = None,
        p95_ms: float | None = None,
        availability: float | None = None,
        error_budget: float | None = None,
    ) -> "SLO":
        """Adopt locally measured targets and mark this SLO calibrated.

        Only the provided fields change; omitted fields keep their
        current values. Returns self for chaining.
        """
        if p50_ms is not None:
            self._p50_ms = _check_latency(p50_ms, "p50_ms")
        if p95_ms is not None:
            self._p95_ms = _check_latency(p95_ms, "p95_ms")
        if self._p95_ms < self._p50_ms:
            raise ValueError("p95_ms must be at least p50_ms after calibration")
        if availability is not None:
            self._availability = _check_ratio(availability, "availability")
        if error_budget is not None:
            self._error_budget = _check_ratio(error_budget, "error_budget", allow_zero=True)
        self._calibration = CALIBRATED
        return self

    def to_dict(self) -> dict:
        """Serialise this objective deterministically."""
        return {
            "name": self._name,
            "p50_ms": self._p50_ms,
            "p95_ms": self._p95_ms,
            "availability": self._availability,
            "error_budget": self._error_budget,
            "calibration": self._calibration,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SLO":
        """Rebuild an objective; preserves a calibrated label when present."""
        if not isinstance(data, dict):
            raise TypeError("data must be a dict")
        for field in ("name", "p50_ms", "p95_ms", "availability", "error_budget"):
            if field not in data:
                raise ValueError("data is missing required field '%s'" % field)
        item = cls(
            name=data["name"],
            p50_ms=data["p50_ms"],
            p95_ms=data["p95_ms"],
            availability=data["availability"],
            error_budget=data["error_budget"],
        )
        label = data.get("calibration", UNCALIBRATED)
        if label == CALIBRATED:
            item._calibration = CALIBRATED
        elif label != UNCALIBRATED:
            raise ValueError("unknown calibration label: %r" % (label,))
        return item


DEFAULT_SLOS: dict[str, SLO] = {
    "observability": SLO("observability", p50_ms=25.0, p95_ms=120.0, availability=0.99, error_budget=0.01),
    "research": SLO("research", p50_ms=80.0, p95_ms=400.0, availability=0.99, error_budget=0.01),
    "collab": SLO("collab", p50_ms=40.0, p95_ms=200.0, availability=0.995, error_budget=0.005),
    "security": SLO("security", p50_ms=60.0, p95_ms=300.0, availability=0.999, error_budget=0.001),
    "distributed": SLO("distributed", p50_ms=100.0, p95_ms=500.0, availability=0.99, error_budget=0.01),
    "dx": SLO("dx", p50_ms=50.0, p95_ms=250.0, availability=0.99, error_budget=0.01),
}


class Measurement:
    """Evaluation of one SLO against observed local data."""

    def __init__(
        self,
        slo: SLO,
        observed_p50_ms: float,
        observed_p95_ms: float,
        observed_error_rate: float,
        span_count: int,
        error_detail: dict,
    ) -> None:
        self._slo = slo
        self._observed_p50_ms = float(observed_p50_ms)
        self._observed_p95_ms = float(observed_p95_ms)
        self._observed_error_rate = float(observed_error_rate)
        self._span_count = int(span_count)
        self._error_detail = dict(error_detail)
        breaches: list[str] = []
        if self._observed_p50_ms > slo.p50_ms:
            breaches.append("p50_ms")
        if self._observed_p95_ms > slo.p95_ms:
            breaches.append("p95_ms")
        if self._observed_error_rate > slo.error_budget:
            breaches.append("error_budget")
        if (1.0 - self._observed_error_rate) < slo.availability and self._span_count > 0:
            breaches.append("availability")
        self._breaches = breaches
        self._status = STATUS_BREACHED if breaches else STATUS_OK

    @property
    def status(self) -> str:
        """Exactly 'ok' or 'breached'."""
        return self._status

    @property
    def breaches(self) -> list[str]:
        """Names of breached dimensions (empty when ok)."""
        return list(self._breaches)

    def burn_rate(self) -> float:
        """Error-budget burn rate; >1.0 spends budget faster than allowed.

        A zero error budget yields 0.0 when no errors were observed and
        positive infinity when any error was observed.
        """
        budget = self._slo.error_budget
        if budget <= 0:
            return 0.0 if self._observed_error_rate <= 0 else float("inf")
        return self._observed_error_rate / budget

    def to_dict(self) -> dict:
        """Serialise this measurement deterministically."""
        return {
            "slo": self._slo.to_dict(),
            "observed_p50_ms": self._observed_p50_ms,
            "observed_p95_ms": self._observed_p95_ms,
            "observed_error_rate": self._observed_error_rate,
            "observed_availability": 1.0 - self._observed_error_rate,
            "span_count": self._span_count,
            "error_detail": dict(self._error_detail),
            "burn_rate": self.burn_rate(),
            "status": self._status,
            "breaches": list(self._breaches),
        }


def measure(
    registry_snapshot: dict | None,
    spans: list | None,
    slos: dict[str, SLO] | None = None,
) -> dict[str, Measurement]:
    """Evaluate SLOs against real local observations.

    ``spans`` supplies durations (mappings with ``duration_seconds`` or
    ``duration_ms``, span objects, or raw second counts); p50/p95 are
    computed from the sorted durations with the nearest-rank method.
    The error rate is derived from ``registry_snapshot`` counters. An
    empty span list yields 0.0 observed latencies with ``span_count`` 0
    and an explicit note in the error detail.
    """
    active = slos if slos is not None else DEFAULT_SLOS
    if not isinstance(active, dict) or not active:
        raise ValueError("slos must be a non-empty dict")
    for key, item in active.items():
        if not isinstance(item, SLO):
            raise TypeError("slos[%r] must be an SLO" % (key,))
    span_list = [] if spans is None else list(spans)
    durations = [_span_duration_ms(span) for span in span_list]
    durations.sort()
    observed_p50 = _percentile(durations, 0.50)
    observed_p95 = _percentile(durations, 0.95)
    error_rate, detail = _error_rate_from_snapshot(registry_snapshot)
    if not span_list:
        detail = dict(detail)
        detail["note"] = "no spans observed; latencies reported as 0.0 with span_count 0"
    results: dict[str, Measurement] = {}
    for key, item in active.items():
        results[key] = Measurement(
            slo=item,
            observed_p50_ms=observed_p50,
            observed_p95_ms=observed_p95,
            observed_error_rate=error_rate,
            span_count=len(span_list),
            error_detail=detail,
        )
    return results
