#!/usr/bin/env python3
"""One circuit per LLM, shared by every harness bound to it (PART 317 §317.4).

The unit is the LLM record id from `routing_overrides.providers[].id`, not the
provider vendor name and not the agent. Two harnesses bound to the same LLM are
one failure domain: when that LLM's API returns 401 or 503, both cells fail
together, and ten retries teach nothing that one circuit does not already know.

The clock is injected so the three states can be tested without sleeping.
Thread-safe: the hook may classify from the runner while the API reads a
snapshot.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

STATE_CLOSED = "closed"
STATE_OPEN = "open"
STATE_HALF_OPEN = "half_open"


@dataclass
class RouteHealth:
    """Health of one LLM id. `measured_at` is the age stamp every consumer reads."""

    llm_id: str
    state: str = STATE_CLOSED
    consecutive_failures: int = 0
    opened_at: float = 0.0
    last_ok: float = 0.0
    last_error: str = ""
    measured_at: float = 0.0
    half_open_attempts: int = 0

    def to_dict(self) -> Dict[str, object]:
        return {
            "llm_id": self.llm_id,
            "state": self.state,
            "consecutive_failures": self.consecutive_failures,
            "opened_at": self.opened_at,
            "last_ok": self.last_ok,
            "last_error": self.last_error,
            "measured_at": self.measured_at,
            "half_open_attempts": self.half_open_attempts,
        }


class ProviderCircuit:
    """LLM-scoped circuit breaker with a single-probe half-open state.

    Parameters are explicit rather than read from configuration here: the
    registry is the one place that reads config, so this class stays a pure
    state machine that tests can drive with a fake clock.
    """

    def __init__(self,
                 failure_threshold: int = 3,
                 cooldown_seconds: float = 60.0,
                 half_open_probes: int = 1,
                 clock: Optional[Callable[[], float]] = None):
        self.failure_threshold = max(1, int(failure_threshold))
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self.half_open_probes = max(1, int(half_open_probes))
        self._clock = clock or time.time
        self._routes: Dict[str, RouteHealth] = {}
        self._lock = threading.Lock()

    # -- internals ---------------------------------------------------------
    def _get(self, llm_id: str) -> RouteHealth:
        key = str(llm_id or "")
        if key not in self._routes:
            self._routes[key] = RouteHealth(llm_id=key, measured_at=self._clock())
        return self._routes[key]

    # -- reads -------------------------------------------------------------
    def snapshot(self) -> List[Dict[str, object]]:
        with self._lock:
            return [self._routes[k].to_dict() for k in sorted(self._routes)]

    def state(self, llm_id: str) -> str:
        """Advance open → half_open when the cooldown elapsed, then return state."""
        with self._lock:
            route = self._get(llm_id)
            if (route.state == STATE_OPEN
                    and (self._clock() - route.opened_at) >= self.cooldown_seconds):
                route.state = STATE_HALF_OPEN
                route.half_open_attempts = 0
                route.measured_at = self._clock()
            return route.state

    def eligible(self, llm_id: str) -> bool:
        """True when a spawn may proceed: closed, or half-open with probe budget."""
        state = self.state(llm_id)
        if state == STATE_CLOSED:
            return True
        if state == STATE_OPEN:
            return False
        with self._lock:
            route = self._get(llm_id)
            if route.half_open_attempts < self.half_open_probes:
                route.half_open_attempts += 1
                route.measured_at = self._clock()
                return True
            return False

    def age_seconds(self, llm_id: str) -> float:
        """Seconds since the last measurement for this LLM id; inf when never measured."""
        with self._lock:
            route = self._routes.get(str(llm_id or ""))
            if route is None or not route.measured_at:
                return float("inf")
            return max(0.0, self._clock() - route.measured_at)

    # -- writes ------------------------------------------------------------
    def record_success(self, llm_id: str) -> None:
        with self._lock:
            route = self._get(llm_id)
            route.state = STATE_CLOSED
            route.consecutive_failures = 0
            route.half_open_attempts = 0
            route.last_ok = self._clock()
            route.last_error = ""
            route.measured_at = self._clock()

    def record_failure(self, llm_id: str, code: str = "", detail: str = "") -> str:
        """Record one route-class failure; return the resulting state."""
        with self._lock:
            route = self._get(llm_id)
            route.consecutive_failures += 1
            route.last_error = ("%s: %s" % (code, detail[:120])).strip(": ")
            route.measured_at = self._clock()
            if route.state == STATE_HALF_OPEN:
                # A failed probe re-opens immediately and restarts the cooldown.
                route.state = STATE_OPEN
                route.opened_at = self._clock()
                route.half_open_attempts = 0
            elif route.consecutive_failures >= self.failure_threshold:
                route.state = STATE_OPEN
                route.opened_at = self._clock()
            return route.state

    def reset(self, llm_id: str) -> bool:
        """Operator reset. Returns False when the id was never seen."""
        with self._lock:
            route = self._routes.get(str(llm_id or ""))
            if route is None:
                return False
            route.state = STATE_CLOSED
            route.consecutive_failures = 0
            route.half_open_attempts = 0
            route.opened_at = 0.0
            route.last_error = "operator_reset"
            route.measured_at = self._clock()
            return True
