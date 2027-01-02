"""Skeleton lifecycle: DRAFT -> REVIEWED -> ACTIVE -> SUPERSEDED."""
from __future__ import annotations

from typing import Dict

STATES = ("DRAFT", "REVIEWED", "ACTIVE", "SUPERSEDED")
TRANSITIONS = {
    "DRAFT": {"REVIEWED"},
    "REVIEWED": {"ACTIVE", "DRAFT"},
    "ACTIVE": {"SUPERSEDED"},
    "SUPERSEDED": set(),
}


class LifecycleError(ValueError):
    pass


class Lifecycle:
    def __init__(self, state: str = "DRAFT"):
        if state not in STATES:
            raise LifecycleError("unknown skeleton state: %s" % state)
        self.state = state

    def move(self, target: str) -> str:
        if target not in STATES:
            raise LifecycleError("unknown skeleton state: %s" % target)
        if target not in TRANSITIONS[self.state]:
            raise LifecycleError("cannot move %s -> %s" % (self.state, target))
        self.state = target
        return self.state

    @property
    def consumable(self) -> bool:
        return self.state == "ACTIVE"

    def snapshot(self) -> Dict[str, str]:
        return {"state": self.state, "consumable": self.consumable}
