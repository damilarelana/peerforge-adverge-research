"""Per-provider token budgets and an adaptive in-flight window (Part 368).

This repo runs members as harness processes, so a "request" here is one spawn. The pool
it targets is free cloud models that state 20 tokens/second beside ones that state 100,
and the roster is written as if every provider answered at the same rate: eight members
started together arrive at the slow provider in one second and are all refused.

Three things are true of this module and load-bearing:

* with no rate configured every primitive is a no-op, so a run that states nothing
  behaves exactly as it did before this Part;
* a 429 narrows that provider's window for the *next* round, which is the only way the
  roster learns a limit without an operator editing a config;
* the budget is per process, and `report()` names what it waited for, so a receipt can
  say which provider paced the run instead of calling it slow.

"""
from __future__ import annotations

import contextlib
import os
import threading
import time
from typing import Dict, Optional


class TokenBucket:
    """Paces one provider to a stated token rate (tokens held, seconds spent)."""

    def __init__(self, rate_per_second: float, burst: Optional[float] = None):
        self.rate = float(rate_per_second or 0.0)
        self.capacity = float(burst if burst is not None else max(self.rate, 1.0))
        self._tokens = self.capacity
        self._stamp = time.monotonic()
        self._lock = threading.Lock()
        self.waited = 0.0

    @property
    def unlimited(self) -> bool:
        return self.rate <= 0

    def take(self, tokens: float = 1.0, timeout: float = 30.0) -> bool:
        """Reserve `tokens`, waiting as long as the rate requires.

        Returns False when the wait would exceed `timeout`; the caller then decides
        whether to run anyway or to try another provider.
        """
        if self.unlimited:
            return True
        want = min(float(tokens), self.capacity)
        with self._lock:
            now = time.monotonic()
            self._tokens = min(self.capacity, self._tokens + (now - self._stamp) * self.rate)
            self._stamp = now
            if self._tokens >= want:
                self._tokens -= want
                return True
            shortfall = (want - self._tokens) / self.rate
            if shortfall > timeout:
                return False
            self._tokens = 0.0
            self._stamp = now + shortfall
        # Sleep outside the lock so other callers keep refilling honestly.
        time.sleep(shortfall)
        self.waited += shortfall
        return True


class ProviderWindow:
    """An adaptive in-flight limit: shrink on 429, grow one step per success."""

    def __init__(self, ceiling: int = 8):
        self.ceiling = max(1, int(ceiling))
        self.limit = self.ceiling
        self.in_flight = 0
        self._cond = threading.Condition()
        self.shrinks = 0

    @contextlib.contextmanager
    def slot(self, timeout: float = 60.0):
        deadline = time.monotonic() + timeout
        with self._cond:
            while self.in_flight >= self.limit:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break  # run it anyway: refusing would be a failure, not a pace
                self._cond.wait(remaining)
            self.in_flight += 1
        try:
            yield
        finally:
            with self._cond:
                self.in_flight -= 1
                self._cond.notify()

    def on_rate_limit(self) -> None:
        with self._cond:
            if self.limit > 1:
                self.limit = max(1, self.limit // 2)
                self.shrinks += 1
                self._cond.notify_all()

    def on_success(self) -> None:
        with self._cond:
            if self.limit < self.ceiling:
                self.limit += 1
                self._cond.notify_all()


class Budget:
    """The per-provider budgets for one process, created on first use."""

    def __init__(self, rates: Optional[Dict[str, float]] = None, ceiling: int = 8):
        self.rates = dict(rates or {})
        self.ceiling = ceiling
        self._buckets: Dict[str, TokenBucket] = {}
        self._windows: Dict[str, ProviderWindow] = {}
        self._lock = threading.RLock()
        self.totals: Dict[str, Dict[str, float]] = {}

    def _rate_for(self, name: str) -> float:
        key = str(name or "")
        if key in self.rates:
            return float(self.rates[key] or 0.0)
        env_key = "LLM_TPS_" + "".join(ch if ch.isalnum() else "_" for ch in key.upper())
        try:
            return float(os.getenv(env_key, "0") or 0.0)
        except ValueError:
            return 0.0

    def bucket(self, name: str) -> TokenBucket:
        with self._lock:
            if name not in self._buckets:
                self._buckets[name] = TokenBucket(self._rate_for(name))
            return self._buckets[name]

    def window(self, name: str) -> ProviderWindow:
        with self._lock:
            if name not in self._windows:
                self._windows[name] = ProviderWindow(self.ceiling)
            return self._windows[name]

    @contextlib.contextmanager
    def slot(self, name: str, tokens: float = 1.0, timeout: float = 30.0):
        """Hold one provider's pace and one of its in-flight slots."""
        bucket = self.bucket(name)
        honouring = bucket.take(tokens, timeout=timeout)
        window = self.window(name)
        with window.slot():
            try:
                yield honouring
            finally:
                pass

    def note_success(self, name: str) -> None:
        self.window(name).on_success()
        self._tally(name, "ok")

    def note_rate_limit(self, name: str) -> None:
        self.window(name).on_rate_limit()
        self._tally(name, "rate_limited")

    def _tally(self, name: str, outcome: str) -> None:
        with self._lock:
            entry = self.totals.setdefault(name, {"ok": 0, "rate_limited": 0,
                                                  "waited_s": 0.0})
            entry[outcome] = entry.get(outcome, 0) + 1
            entry["waited_s"] = round(self.bucket(name).waited, 3)

    def report(self) -> Dict[str, Dict[str, float]]:
        """Which provider paced this run, and how much it made the run wait."""
        with self._lock:
            return {name: dict(values) for name, values in self.totals.items()}


_DEFAULT: Optional[Budget] = None


def default_budget() -> Budget:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = Budget()
    return _DEFAULT


def estimate_tokens(prompt) -> float:
    """A cheap estimate: four characters per token, never zero."""
    if isinstance(prompt, str):
        return max(1.0, len(prompt) / 4.0)
    try:
        return max(1.0, sum(len(str(part)) for part in prompt) / 4.0)
    except TypeError:
        return 1.0
