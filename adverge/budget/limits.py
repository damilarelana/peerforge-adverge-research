#!/usr/bin/env python3
"""The budget this build can actually enforce (PART 330 §330.3).

SYS-17 specifies a dollar cap and there is no dollar figure to compare: agents
are operator-supplied CLI commands, and nothing in this tree parses token or
usage accounting from their stdout. A dollar ceiling here would be a number the
document invented. What a run *can* measure is how long it has been running and
how many times it has spawned an agent — both are counted by the process that
does the spawning, and both bound spend when the price per call is unknown.

So the run budget is armed by two request-scoped limits, and only those:

    session_config["max_wall_seconds"]   wall clock, measured with a monotonic clock
    session_config["max_agent_calls"]    counted at the spawn choke point

Absent both, the budget is *unarmed* — not unlimited, and not "within budget":
`state` says `unarmed` so a caller can tell the difference. Invalid values are
refused with a sentence rather than clamped, because a negative ceiling that
silently becomes no ceiling is the failure this module exists to stop.

No default values. A default here would be a number this document made up; the
operator who wants a ceiling declares one.
"""

from __future__ import annotations

import math
import time
from typing import Any, Mapping, Optional

UNARMED = "unarmed"
RUNNING = "running"
EXPIRED = "expired"
EXHAUSTED = "exhausted"
OVER_BUDGET = "over_budget"

REASON_WALL = "budget_wall_clock"
REASON_CALLS = "budget_agent_calls"
REASON_COST = "budget_cost"

#: Fractions of the wall-clock ceiling at which a time-remaining reminder is
#: handed to the caller once.  The multi-agent team-scaling study sent its lead
#: 19 such reminders to keep the team working on hard pieces instead of
#: abandoning them early; this is the same mechanism at bounded thresholds.
REMINDER_FRACTIONS = (0.25, 0.5, 0.75, 0.9)


def _positive_seconds(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("max_wall_seconds must be a number of seconds")
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("max_wall_seconds must be a positive finite number of seconds")
    return seconds


def _positive_cost(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("max_cost_usd must be a number of US dollars")
    amount = float(value)
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError("max_cost_usd must be a positive finite number of US dollars")
    return amount


def _positive_calls(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("max_agent_calls must be a whole number of calls")
    if value < 1:
        raise ValueError("max_agent_calls must be at least 1")
    return int(value)


class RunBudget:
    """A wall-clock and call-count ceiling for one run."""

    def __init__(self, max_wall_seconds: Optional[float] = None,
                 max_agent_calls: Optional[int] = None,
                 max_cost_usd: Optional[float] = None,
                 clock=time.monotonic) -> None:
        self.max_wall_seconds = (None if max_wall_seconds is None
                                 else _positive_seconds(max_wall_seconds))
        self.max_cost_usd = (None if max_cost_usd is None
                             else _positive_cost(max_cost_usd))
        self.max_agent_calls = (None if max_agent_calls is None
                                else _positive_calls(max_agent_calls))
        self._clock = clock
        self._started = clock()
        self.calls = 0
        self.reason = ""
        self._reminders_sent: list[float] = []

    # ------------------------------------------------------------ arming
    @classmethod
    def from_session(cls, session: Optional[Mapping[str, Any]],
                     clock=time.monotonic) -> Optional["RunBudget"]:
        """Build the budget a session asks for, or None when it asks for none."""
        raw = dict(session or {})
        if not any(key in raw for key in ("max_wall_seconds", "max_agent_calls",
                                          "max_cost_usd")):
            return None
        return cls(max_wall_seconds=raw.get("max_wall_seconds"),
                   max_agent_calls=raw.get("max_agent_calls"),
                   max_cost_usd=raw.get("max_cost_usd"), clock=clock)

    @property
    def armed(self) -> bool:
        return (self.max_wall_seconds is not None
                or self.max_agent_calls is not None
                or self.max_cost_usd is not None)

    # ------------------------------------------------------------ checks
    def elapsed(self) -> float:
        return max(0.0, float(self._clock() - self._started))

    def check(self, spent_usd: Optional[float] = None) -> str:
        """The reason the next spawn must not happen, or the empty string.

        ``spent_usd`` is what the tracker measured so far. A cost ceiling with
        no measured spend is not satisfied — it is unsatisfiable, which is why
        `run_plan` refuses to arm one unless every scheduled harness declares a
        usage block with both rates.
        """
        if self.reason:
            return self.reason
        if self.max_cost_usd is not None:
            spent = float(spent_usd or 0.0)
            if spent >= self.max_cost_usd:
                self.reason = REASON_COST
                return self.reason
        if self.max_agent_calls is not None and self.calls >= self.max_agent_calls:
            self.reason = REASON_CALLS
            return self.reason
        if self.max_wall_seconds is not None and self.elapsed() >= self.max_wall_seconds:
            self.reason = REASON_WALL
            return self.reason
        return ""

    def charge(self) -> None:
        self.calls += 1

    def remaining_s(self) -> Optional[float]:
        """Seconds left on the wall-clock ceiling, or None when it is unarmed."""
        if self.max_wall_seconds is None:
            return None
        return max(0.0, self.max_wall_seconds - self.elapsed())

    def take_reminder(self, *,
                      thresholds: tuple[float, ...] = REMINDER_FRACTIONS
                      ) -> Optional[dict]:
        """Return one newly crossed time-remaining reminder, or None.

        A threshold is announced once per budget lifetime.  The message is data
        for the caller to put in front of the agent/lead; it never changes the
        budget state and never invents a wall clock when the budget is unarmed.
        """
        if self.max_wall_seconds is None:
            return None
        elapsed = self.elapsed()
        fraction_used = elapsed / self.max_wall_seconds
        for fraction in sorted(set(float(item) for item in thresholds)):
            if fraction <= 0 or fraction > 1:
                raise ValueError("reminder thresholds must be in (0, 1]")
            if fraction_used < fraction or fraction in self._reminders_sent:
                continue
            self._reminders_sent.append(fraction)
            remaining = max(0.0, self.max_wall_seconds - elapsed)
            return {
                "threshold": fraction,
                "fraction_used": round(fraction_used, 4),
                "elapsed_s": round(elapsed, 3),
                "remaining_s": round(remaining, 3),
                "budget_s": round(self.max_wall_seconds, 3),
                "text": ("%s remaining of %.0fs budget (%.0f%% used). Keep going: "
                         "time remains to finish this piece."
                         % (_format_duration(remaining), self.max_wall_seconds,
                            min(100.0, fraction_used * 100.0))),
            }
        return None

    def reminders_sent(self) -> list[float]:
        return list(self._reminders_sent)

    def state(self) -> str:
        if not self.armed:
            return UNARMED
        if self.reason == REASON_CALLS:
            return EXHAUSTED
        if self.reason == REASON_WALL:
            return EXPIRED
        if self.reason == REASON_COST:
            return OVER_BUDGET
        return RUNNING

    def to_dict(self) -> dict:
        return {
            "state": self.state(),
            "max_wall_seconds": self.max_wall_seconds,
            "max_agent_calls": self.max_agent_calls,
            "max_cost_usd": self.max_cost_usd,
            "calls": self.calls,
            "elapsed_s": round(self.elapsed(), 3),
            "remaining_s": (None if self.remaining_s() is None
                            else round(self.remaining_s(), 3)),
            "reminders_sent": len(self._reminders_sent),
            "reason": self.reason,
        }


def _format_duration(seconds: float) -> str:
    total = int(max(0.0, seconds))
    if total >= 3600:
        return "%dh%02dm" % (total // 3600, (total % 3600) // 60)
    if total >= 60:
        return "%dm%02ds" % (total // 60, total % 60)
    return "%ds" % total
