"""One vocabulary for a run's lifecycle (``peerforge-run-contract/1``).

A status string is a fact a surface renders and an action gates on. Before this
module, the terminal set lived in several places (a Python tuple, a JS array, a
chain record), so "is this run over?" and "may I stop it?" could disagree. This
module is the single source; it is deliberately presentation-free.

It does not rename any existing status. ``classify("winner_selected")`` maps the
runner's legacy spelling to the canonical ``completed`` while retaining the
original word in ``observed``.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, Mapping, Optional

SCHEMA = "peerforge-run-contract/1"

#: Canonical state -> the facts a surface or an action may rely on.
STATES: Dict[str, Dict[str, Any]] = {
    "queued": {"label": "Queued", "terminal": False, "active": True,
               "cancellable": True, "retryable": False, "successful": False},
    "starting": {"label": "Starting", "terminal": False, "active": True,
                 "cancellable": True, "retryable": False, "successful": False},
    "running": {"label": "Running", "terminal": False, "active": True,
                "cancellable": True, "retryable": False, "successful": False},
    "cancelling": {"label": "Cancelling", "terminal": False, "active": True,
                   "cancellable": False, "retryable": False, "successful": False},
    "completed": {"label": "Completed", "terminal": True, "active": False,
                  "cancellable": False, "retryable": False, "successful": True},
    "partial": {"label": "Partially completed", "terminal": True, "active": False,
                "cancellable": False, "retryable": True, "successful": False},
    "failed": {"label": "Failed", "terminal": True, "active": False,
               "cancellable": False, "retryable": True, "successful": False},
    "blocked": {"label": "Blocked", "terminal": True, "active": False,
                "cancellable": False, "retryable": True, "successful": False},
    "timeout": {"label": "Timed out", "terminal": True, "active": False,
                "cancellable": False, "retryable": True, "successful": False},
    "interrupted": {"label": "Interrupted", "terminal": True, "active": False,
                    "cancellable": False, "retryable": True, "successful": False},
    "cancelled": {"label": "Cancelled", "terminal": True, "active": False,
                  "cancellable": False, "retryable": False, "successful": False},
    "unknown": {"label": "Unknown", "terminal": False, "active": False,
                "cancellable": False, "retryable": False, "successful": False},
}

#: Observed spellings across the five runners. The original word is preserved
#: in ``observed`` so a surface never loses what the runner actually said.
ALIASES: Dict[str, str] = {
    "submitted": "queued",
    "pending": "queued",
    "in_progress": "running",
    "started": "running",
    "stopping": "cancelling",
    "ok": "completed",
    "success": "completed",
    "winner_selected": "completed",
    "no_improvement": "completed",
    "no_lift": "completed",
    "error": "failed",
    "halted": "interrupted",
    "stopped": "cancelled",
    "absent": "unknown",
}

#: A live state may move to any terminal state; a terminal state never moves
#: back to a live one. A retry is a new run with a new id, not a resurrection.
TERMINAL = frozenset(name for name, row in STATES.items() if row["terminal"])
ACTIVE = frozenset(name for name, row in STATES.items() if row["active"])
CANCELLABLE = frozenset(name for name, row in STATES.items() if row["cancellable"])
RETRYABLE = frozenset(name for name, row in STATES.items() if row["retryable"])


def canonical(status: Any) -> str:
    """The canonical state name for *status*; unknown stays unknown."""
    text = str(status or "").strip().lower()
    if text in STATES:
        return text
    return ALIASES.get(text, "unknown")


def classify(status: Any) -> Dict[str, Any]:
    """The facts a surface may render for *status*.

    ``terminal`` is the only answer to "is this run over?"; a caller must not
    infer it from a local list. ``retryable`` is true only for a terminal state
    whose work can meaningfully be attempted again.
    """
    observed = str(status or "")
    state = canonical(observed)
    row = dict(STATES[state])
    row.update({"schema": SCHEMA, "observed": observed, "state": state})
    return row


def transition_allowed(current: Any, next_status: Any) -> bool:
    """Whether an existing run may move from *current* to *next_status*.

    A terminal state is final: it may repeat itself, but it does not move to
    another terminal state either. A retry is a new run with a new id, not a
    resurrection, which is why ``completed -> failed`` is refused.
    """
    source = canonical(current)
    target = canonical(next_status)
    if source == "unknown" or target == "unknown":
        return False
    if source == target:
        return True
    if source in TERMINAL:
        return False
    return target in TERMINAL


def contract() -> Dict[str, Any]:
    """The read-only document a surface or a CLI can fetch."""
    return {
        "schema": SCHEMA,
        "states": {name: dict(row) for name, row in STATES.items()},
        "aliases": dict(ALIASES),
        "terminal": sorted(TERMINAL),
        "active": sorted(ACTIVE),
        "cancellable": sorted(CANCELLABLE),
        "retryable": sorted(RETRYABLE),
        "rule": ("a live state may move to a terminal state; a terminal state "
                 "never moves back to a live one"),
    }


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Print or apply the run contract.")
    parser.add_argument("--classify", metavar="STATUS",
                        help="print the classification for one observed status")
    args = parser.parse_args(argv)
    if args.classify is not None:
        print(json.dumps(classify(args.classify), indent=2, sort_keys=True))
        return 0
    print(json.dumps(contract(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
