"""Guarded fault injection with blast-radius cap and kill-switch.

Absolute path:
    /opt/peerforge

Supported fault types are ``latency``, ``error`` and ``kill-worker``.
Every injection is audited as one JSONL record. Safety rules:

* blast-radius cap: at most ``MAX_AFFECTED_WORKERS`` (1) worker per
  call; larger target sets raise ``ValueError``,
* the frozen engine core is never a valid target (names such as
  ``core``, ``frozen-engine`` or ``ac-engine`` raise ``ValueError``),
* sliding-window rate limiting (``rate_limit_per_minute``) rejects
  excess calls with ``RateLimitedError`` semantics (a ``RuntimeError``
  carrying the retry hint),
* the global kill-switch environment variable
  ``PEERFORGE_CHAOS_OFF`` (``1``/``true``/``yes``) disables all faults:
  calls return ``disabled`` records without any effect.

The 53-bug execution campaign is explicitly QUEUED, not executed:
:func:`run_53_bug_execution` raises :class:`DeferredError` with an
owner pointer. Nothing about those runs is fabricated here.

This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import json
import os
import time

from adverge.security.supply_chain import DeferredError

FAULT_TYPES = ("latency", "error", "kill-worker")
KILL_SWITCH_ENV = "PEERFORGE_CHAOS_OFF"
KILL_SWITCH_VALUES = frozenset({"1", "true", "yes"})
MAX_AFFECTED_WORKERS = 1
CORE_TARGETS = frozenset({"core", "frozen-engine", "ac-engine", "frozen_engine"})
DEFAULT_RATE_LIMIT_PER_MINUTE = 6
BUG53_OWNER = "chaos-owner:53-bug-campaign (queued per spec)"


class InjectedFaultError(Exception):
    """Raised to the caller when an ``error`` fault fires."""


def kill_switch_engaged(values=None) -> bool:
    """Return True when the global chaos kill-switch is engaged."""
    raw = os.environ.get(KILL_SWITCH_ENV, "")
    if not isinstance(raw, str):
        return False
    return raw.strip().lower() in KILL_SWITCH_VALUES


def _check_targets(targets) -> list[str]:
    if targets is None:
        raise ValueError("targets must be a sequence, not None")
    if isinstance(targets, str):
        resolved = [targets]
    else:
        try:
            resolved = list(targets)
        except TypeError as exc:
            raise ValueError("targets must be a sequence of strings") from exc
    if not resolved:
        raise ValueError("targets must contain at least one worker")
    for target in resolved:
        if not isinstance(target, str) or not target:
            raise ValueError("every target must be a non-empty string")
        if target.strip().lower() in CORE_TARGETS:
            raise ValueError("target %r is the frozen engine core and can never be faulted" % target)
    if len(resolved) > MAX_AFFECTED_WORKERS:
        raise ValueError(
            "blast-radius cap exceeded: %d targets > MAX_AFFECTED_WORKERS=%d" % (len(resolved), MAX_AFFECTED_WORKERS)
        )
    return resolved


class FaultInjector:
    """Inject latency/error/kill-worker faults under strict guards."""

    def __init__(
        self,
        audit_path: str | None = None,
        rate_limit_per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE,
        clock=None,
        sleeper=None,
    ) -> None:
        if not isinstance(rate_limit_per_minute, int) or rate_limit_per_minute < 1:
            raise ValueError("rate_limit_per_minute must be a positive int")
        self.audit_path = audit_path
        self.rate_limit_per_minute = int(rate_limit_per_minute)
        self._clock = clock if clock is not None else time.time
        self._sleeper = sleeper if sleeper is not None else time.sleep
        self._event_times: list[float] = []
        self._sequence = 0

    def _prune_window(self, now: float) -> None:
        cutoff = now - 60.0
        self._event_times = [moment for moment in self._event_times if moment > cutoff]

    def _audit(self, record: dict) -> None:
        if not self.audit_path:
            return
        parent = os.path.dirname(os.path.abspath(self.audit_path))
        try:
            os.makedirs(parent, exist_ok=True)
            with open(self.audit_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
        except OSError:
            return None

    def inject(self, fault_type: str, targets, delay_s: float = 0.5, registry=None) -> dict:
        """Inject one fault; returns the audit record.

        With the kill-switch engaged the call is a no-op returning a
        ``disabled`` record. Rate-limit breaches raise ``RuntimeError``
        and are also audited. ``kill-worker`` flips the target to dead
        in ``registry`` (a mutable ``{name: bool}`` liveness mapping)
        or records a ``simulated`` outcome when no registry is given —
        it never touches real processes by itself.
        """
        self._sequence += 1
        now = float(self._clock())
        base: dict = {
            "seq": self._sequence,
            "ts": now,
            "fault": fault_type,
            "targets": list(targets) if not isinstance(targets, str) else [targets],
        }
        if fault_type not in FAULT_TYPES:
            base["outcome"] = "rejected"
            base["error"] = "unknown fault type %r; expected one of %s" % (fault_type, list(FAULT_TYPES))
            self._audit(base)
            raise ValueError(base["error"])
        try:
            resolved = _check_targets(targets)
        except ValueError as exc:
            base["outcome"] = "rejected"
            base["error"] = str(exc)
            self._audit(base)
            raise
        base["targets"] = resolved
        if kill_switch_engaged():
            base["outcome"] = "disabled"
            base["reason"] = "%s is set; kill-switch engaged" % KILL_SWITCH_ENV
            self._audit(base)
            return base
        self._prune_window(now)
        if len(self._event_times) >= self.rate_limit_per_minute:
            base["outcome"] = "rate-limited"
            base["error"] = "rate limit %d/min exceeded; retry after 60s" % self.rate_limit_per_minute
            self._audit(base)
            raise RuntimeError(base["error"])
        self._event_times.append(now)
        if fault_type == "latency":
            if isinstance(delay_s, bool) or not isinstance(delay_s, (int, float)) or delay_s < 0:
                base["outcome"] = "rejected"
                base["error"] = "delay_s must be numeric and >= 0"
                self._audit(base)
                raise ValueError(base["error"])
            self._sleeper(float(delay_s))
            base["outcome"] = "applied"
            base["delay_s"] = float(delay_s)
            self._audit(base)
            return base
        if fault_type == "error":
            base["outcome"] = "applied"
            self._audit(base)
            raise InjectedFaultError("injected error fault on %s" % resolved[0])
        target = resolved[0]
        if registry is not None:
            if not isinstance(registry, dict):
                base["outcome"] = "rejected"
                base["error"] = "registry must be a dict or None"
                self._audit(base)
                raise ValueError(base["error"])
            registry[target] = False
            base["outcome"] = "applied"
            base["registry_updated"] = True
        else:
            base["outcome"] = "simulated"
            base["registry_updated"] = False
            base["note"] = "no registry supplied; no state changed"
        self._audit(base)
        return base

    def recent_rate(self) -> dict:
        """Return current sliding-window usage for observability."""
        now = float(self._clock())
        self._prune_window(now)
        return {
            "used": len(self._event_times),
            "limit": self.rate_limit_per_minute,
            "window_s": 60.0,
        }


def run_53_bug_execution(*args, **kwargs):
    """Execute the 53-bug campaign (QUEUED, explicitly not run here).

    Always raises :class:`DeferredError` with the campaign owner
    pointer. Fabricating pass/fail results for runs that never happened
    would be dishonest; this entry point fails loudly instead.
    """
    raise DeferredError(
        "53-bug execution campaign is QUEUED and has not run; no results exist",
        owner=BUG53_OWNER,
    )
