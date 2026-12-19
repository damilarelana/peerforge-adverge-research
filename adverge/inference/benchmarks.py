#!/usr/bin/env python3
"""AgentX benchmark client (fail-closed, no invented numbers).

Metrics are the four the spec names: KV-cache hit rate, tool-speculation hit
rate, p90 TTFT and throughput. A metric is reported only when it is obtained
from an injected measurement or a real HTTP response. The client retries 5xx
and transport errors with bounded exponential backoff, never retries 4xx, and
validates ranges before returning ``available=True``.
"""
from __future__ import annotations

import json
import http.client
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

_METRIC_KEYS = (
    "kv_cache_hit_rate",
    "tool_speculation_hit_rate",
    "ttft_p90_ms",
    "throughput_tok_s",
)
_RATE_KEYS = ("kv_cache_hit_rate", "tool_speculation_hit_rate")


@dataclass
class BenchmarkResult:
    available: bool
    metrics: Dict[str, float] = field(default_factory=dict)
    reason: str = ""
    attempts: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "available": self.available,
            "metrics": dict(self.metrics),
            "reason": self.reason,
            "attempts": self.attempts,
        }


class AgentXBenchmark:
    """Runs an AgentX-class suite when a backend is configured."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        agentx = self.config.get("agentic", {}).get("agentx", {})
        self.api_url = agentx.get("api_url", "")
        self.timeout_s = float(agentx.get("timeout_s", 5.0))
        self.retries = max(0, int(agentx.get("retries", 2)))
        self.backoff_s = max(0.0, float(agentx.get("backoff_s", 0.5)))

    def _backend_available(self) -> bool:
        return bool(self.api_url)

    def run(
        self,
        suite: str = "full",
        measurements: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Return a result dict; ``measurements`` bypasses the network for tests."""
        if measurements is not None:
            return self._from_measurements(measurements, attempts=0).to_dict()
        if not self._backend_available():
            return BenchmarkResult(
                available=False,
                reason="agentx backend not configured (agentic.agentx.api_url is empty)",
            ).to_dict()
        return self._from_backend().to_dict()

    def _from_measurements(self, measurements: Dict[str, Any], attempts: int = 1) -> BenchmarkResult:
        metrics: Dict[str, float] = {}
        for key in _METRIC_KEYS:
            if key not in measurements:
                return BenchmarkResult(False, reason=f"missing metric: {key}", attempts=attempts)
            try:
                value = float(measurements[key])
            except (TypeError, ValueError):
                return BenchmarkResult(False, reason=f"non-numeric metric: {key}", attempts=attempts)
            if value != value or value < 0:  # NaN or negative
                return BenchmarkResult(False, reason=f"invalid metric: {key}", attempts=attempts)
            if key in _RATE_KEYS and value > 1.0:
                return BenchmarkResult(False, reason=f"rate out of range: {key}", attempts=attempts)
            metrics[key] = value
        return BenchmarkResult(True, metrics=metrics, reason="ok", attempts=attempts)

    def _fetch_once(self) -> Dict[str, Any]:
        request = urllib.request.Request(self.api_url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
            return json.loads(response.read().decode("utf-8"))

    def _from_backend(self) -> BenchmarkResult:
        last_reason = "no attempt"
        for attempt in range(1, self.retries + 2):
            try:
                payload = self._fetch_once()
                return self._from_measurements(payload, attempts=attempt)
            except urllib.error.HTTPError as exc:
                last_reason = f"http {exc.code}"
                if 400 <= exc.code < 500:
                    return BenchmarkResult(False, reason=last_reason, attempts=attempt)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, http.client.HTTPException) as exc:
                last_reason = f"transport: {exc}"
            if attempt <= self.retries:
                time.sleep(self.backoff_s * (2 ** (attempt - 1)))
        return BenchmarkResult(False, reason=last_reason, attempts=self.retries + 1)

    def _measure_kv_cache_actual(self, metrics: Optional[Dict[str, float]] = None) -> Optional[float]:
        return None if metrics is None else metrics.get("kv_cache_hit_rate")

    def _measure_speculation_actual(self, metrics: Optional[Dict[str, float]] = None) -> Optional[float]:
        return None if metrics is None else metrics.get("tool_speculation_hit_rate")

    def _measure_ttft_p90(self, metrics: Optional[Dict[str, float]] = None) -> Optional[float]:
        return None if metrics is None else metrics.get("ttft_p90_ms")

    def _measure_throughput(self, metrics: Optional[Dict[str, float]] = None) -> Optional[float]:
        return None if metrics is None else metrics.get("throughput_tok_s")
