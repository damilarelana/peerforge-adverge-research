#!/usr/bin/env python3
"""P6 — the context spill: spill *before* the window saturates, and count it.

INV-5133 compacts at **85%** of the window. That is too late to help: a long
session degrades well before the hard limit, and the operator of this workspace
put the knee at roughly **70%** — "quality of work and ability to complete
already-decided tasks drops drastically once the context window is around 70%
full … it would be pointless to get inaccurate output just because we are waiting
for 100%". A threshold that fires after the degradation is a threshold that fires
after the damage.

So this module owns three numbers and one policy:

  ``threshold``    the fraction of the window at which a spill runs (default 0.70)
  ``block_tokens`` the granularity a spill moves (default 2048 tokens)
  ``counters``     what was spilled, when, and where

It is a ledger and a policy, **not a second compactor**. The turns that go are
chosen and rewritten by ``adverge.core.context_offload.compact_context``, which
already keeps refs, verification artefacts and constraints; the bytes that leave
the window are written to a spill directory, so nothing is destroyed and every
spill is auditable after the fact.

The counters are the deliverable: ``blocks_spilled``, ``tokens_spilled`` and
``first_spill_ratio`` are what prove the mitigation ran before saturation rather
than after it.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from adverge.core import context_offload
from adverge.runner.context_budget import estimate_tokens

#: The fraction of the window at which a spill runs.
#:
#: 0.70, not INV-5133's 0.85, and not 1.0: the observed quality knee is what the
#: spill has to beat, so it must fire while the window still holds useful
#: headroom. The band below is the range a caller may choose; outside it the
#: policy is either useless (spilling what fits) or unsafe (spilling so late the
#: next turn overflows anyway).
DEFAULT_THRESHOLD = 0.70
MIN_THRESHOLD = 0.30
MAX_THRESHOLD = 0.95

#: The most tokens one spill event may move. A floor as well as a ceiling: an
#: event moves what is *needed* to get back under the threshold, capped here, so
#: a small overflow moves a small block instead of emptying the window.
DEFAULT_BLOCK_TOKENS = 2048

#: A spill note is part of the window, not content: re-spilling it would move
#: nothing and (before this guard existed) looped forever.
SPILL_NOTE_PREFIX = "[spilled "

#: Turns that always survive a spill, so the conversation keeps its opening and
#: its most recent exchange (``compact_context`` keeps the same shape).
HEAD_TURNS = 1
TAIL_TURNS = 3

DEFAULT_SPILL_DIR = Path("adverge/blobs/spill")


def _bounded_threshold(value: Any, default: float = DEFAULT_THRESHOLD) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:  # NaN
        return default
    return min(MAX_THRESHOLD, max(MIN_THRESHOLD, number))


def _bounded_block(value: Any, default: int = DEFAULT_BLOCK_TOKENS) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(128, min(65536, number))


def _state_dir(root: Optional[Path | str] = None) -> Path:
    base = Path(root) if root else DEFAULT_SPILL_DIR
    try:
        from adverge.paths import state_location

        return Path(state_location(base))
    except Exception:  # noqa: BLE001 - a bare checkout still spills somewhere
        base.mkdir(parents=True, exist_ok=True)
        return base


def usage_tokens(messages: Sequence[Mapping[str, Any]]) -> int:
    """Estimated tokens held by *messages* (conservative, not a tokenizer)."""
    return sum(estimate_tokens(message.get("content", ""))
               if isinstance(message, Mapping) else estimate_tokens(message)
               for message in messages)


@dataclass
class SpillCounters:
    """What the policy did, in the numbers the gate asks for."""

    window: int = 0
    threshold: float = DEFAULT_THRESHOLD
    block_tokens: int = DEFAULT_BLOCK_TOKENS
    turns_offered: int = 0
    tokens_offered: int = 0
    turns_held: int = 0
    tokens_held: int = 0
    blocks_spilled: int = 0
    tokens_spilled: int = 0
    spill_events: int = 0
    peak_ratio: float = 0.0
    first_spill_ratio: Optional[float] = None
    blocked_by_carriers: int = 0
    #: A spill could not run because only the protected head and tail are left
    #: (a turn bigger than a third of the window hits this every time).
    blocked_floor: int = 0
    stalled: int = 0
    spill_dir: str = ""
    events: List[Dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "window": self.window,
            "threshold": round(self.threshold, 4),
            "block_tokens": self.block_tokens,
            "turns_offered": self.turns_offered,
            "tokens_offered": self.tokens_offered,
            "turns_held": self.turns_held,
            "tokens_held": self.tokens_held,
            "blocks_spilled": self.blocks_spilled,
            "tokens_spilled": self.tokens_spilled,
            "spill_events": self.spill_events,
            "peak_ratio": round(self.peak_ratio, 4),
            "first_spill_ratio": (None if self.first_spill_ratio is None
                                  else round(self.first_spill_ratio, 4)),
            "blocked_by_carriers": self.blocked_by_carriers,
            "blocked_floor": self.blocked_floor,
            "stalled": self.stalled,
            "spill_dir": self.spill_dir,
            "events": list(self.events),
        }


class ContextSpill:
    """A window's worth of turns, spilled at ``threshold`` and counted.

    ``add`` is the hot path: it appends a turn, measures the window, and spills
    when the measured ratio reaches the threshold. ``report`` is the gate's
    evidence.
    """

    def __init__(self, window: int, *,
                 threshold: float = DEFAULT_THRESHOLD,
                 block_tokens: int = DEFAULT_BLOCK_TOKENS,
                 constraints: Optional[Sequence[Any]] = None,
                 spill_dir: Optional[Path | str] = None,
                 session: str = "") -> None:
        if not isinstance(window, int) or window <= 0:
            raise ValueError("window must be a positive integer number of tokens")
        self.window = int(window)
        self.constraints = list(constraints or [])
        self.counters = SpillCounters(
            window=self.window,
            threshold=_bounded_threshold(threshold),
            block_tokens=_bounded_block(block_tokens),
            spill_dir=str(_state_dir(spill_dir)),
        )
        self.session = str(session or "session")
        self.messages: List[Dict[str, Any]] = []

    # ------------------------------------------------------------ the hot path

    def ratio(self, messages: Optional[Sequence[Mapping[str, Any]]] = None) -> float:
        held = self.messages if messages is None else messages
        return usage_tokens(held) / float(self.window)

    def exceeds(self) -> bool:
        return self.ratio() >= self.counters.threshold

    def add(self, message: Mapping[str, Any]) -> Dict[str, Any]:
        """Append one turn, spill if the threshold is reached, return the report."""
        self.messages.append(dict(message))
        self.counters.turns_offered += 1
        self.counters.tokens_offered += estimate_tokens(
            (message or {}).get("content", "") if isinstance(message, Mapping)
            else message)
        self.counters.peak_ratio = max(self.counters.peak_ratio, self.ratio())
        if self.exceeds():
            self.spill()
        self.counters.turns_held = len(self.messages)
        self.counters.tokens_held = usage_tokens(self.messages)
        return self.counters.as_dict()

    # ---------------------------------------------------------------- the spill

    def spill(self) -> Dict[str, Any]:
        """Spill blocks until the window is under the threshold, or carriers stop it.

        One *event* is one ``block_tokens``-sized move. A pass that cannot move
        anything — every candidate is a ref/constraint carrier — is counted in
        ``blocked_by_carriers`` and stops: dropping a carrier to hit a number
        would trade a measured risk for an unmeasured loss.
        """
        moved_any = False
        while self.exceeds():
            target = min(self._need_tokens(), self.counters.block_tokens)
            block = self._take_block(target)
            if block is None:
                if len(self.messages) <= HEAD_TURNS + TAIL_TURNS:
                    self.counters.blocked_floor += 1
                else:
                    self.counters.blocked_by_carriers += 1
                break
            dropped, note = block
            tokens = usage_tokens(dropped)
            before = self.ratio()
            self._write_block(dropped, tokens)
            self.messages = self._apply(dropped, note)
            if self.ratio() >= before:
                # No progress: stop rather than rewrite the same block forever.
                self.counters.stalled += 1
                break
            self.counters.blocks_spilled += 1
            self.counters.tokens_spilled += tokens
            self.counters.spill_events += 1
            if self.counters.first_spill_ratio is None:
                self.counters.first_spill_ratio = self.counters.peak_ratio
            self.counters.events.append({
                "at": round(time.time(), 3),
                "turns_dropped": len(dropped),
                "tokens_dropped": tokens,
                "ratio_before": round(self.counters.peak_ratio, 4),
                "ratio_after": round(self.ratio(), 4),
            })
            moved_any = True
        if moved_any:
            self.counters.turns_held = len(self.messages)
            self.counters.tokens_held = usage_tokens(self.messages)
            self.counters.peak_ratio = max(self.counters.peak_ratio, self.ratio())
        return self.counters.as_dict()

    def _need_tokens(self) -> int:
        """Tokens that must leave to get back under the threshold."""
        held = usage_tokens(self.messages)
        target = int(self.counters.threshold * self.window)
        return max(1, held - target)

    def _take_block(self, target: int):
        """``(dropped_messages, note)`` for one event, or ``None`` when stuck.

        The candidate range is the same middle ``compact_context`` uses: the
        opening and the last exchange stay. Messages are taken in order until
        they reach *target* tokens, skipping carriers, constraint carriers and
        an earlier spill note.
        """
        if len(self.messages) <= HEAD_TURNS + TAIL_TURNS:
            return None
        start = HEAD_TURNS
        end = len(self.messages) - TAIL_TURNS
        taken: List[Dict[str, Any]] = []
        for index in range(start, end):
            message = self.messages[index]
            if context_offload._is_carrier(message):  # noqa: SLF001 - one predicate, one truth
                continue
            if str(message.get("content") or "").startswith(SPILL_NOTE_PREFIX):
                continue
            if self._carries_constraint(message):
                continue
            taken.append(message)
            if usage_tokens(taken) >= target:
                break
        if not taken:
            return None
        return taken, self._note(len(taken), usage_tokens(taken))

    def _carries_constraint(self, message: Mapping[str, Any]) -> bool:
        text = str(message.get("content") or "")
        for constraint in self.constraints:
            wanted = str(constraint.get("text") if isinstance(constraint, Mapping)
                         else constraint)
            if wanted and wanted in text:
                return True
        return False

    def _note(self, turns: int, tokens: int) -> Dict[str, Any]:
        """The single note that stands in for everything spilled so far.

        One note, not one per event: a note per spill grew the window back by a
        few tokens each time and the middle filled with notes describing notes.
        """
        blocks = self.counters.blocks_spilled + 1
        total = self.counters.tokens_spilled + tokens
        return {
            "role": "system",
            "content": (SPILL_NOTE_PREFIX + "%d turn(s) over %d block(s), about %d "
                        "tokens, first at %.0f%% of the window; the bytes are in "
                        "the spill store and the refs above still resolve]" % (
                            turns, blocks, total,
                            100.0 * (self.counters.first_spill_ratio
                                     or self.ratio()))),
        }

    def _apply(self, dropped: Sequence[Mapping[str, Any]],
               note: Mapping[str, Any]) -> List[Dict[str, Any]]:
        remaining = [message for message in self.messages if message not in dropped]
        replaced = False
        for index, message in enumerate(remaining):
            if str(message.get("content") or "").startswith(SPILL_NOTE_PREFIX):
                remaining[index] = dict(note)
                replaced = True
                break
        if replaced:
            return remaining
        insert_at = min(HEAD_TURNS, len(remaining))
        return remaining[:insert_at] + [dict(note)] + remaining[insert_at:]

    def _write_block(self, dropped: Sequence[Mapping[str, Any]], tokens: int) -> Path:
        """Write one block atomically; return its path.

        The bytes are the audit trail: a spill that cannot be read back is a
        deletion with a counter attached.
        """
        directory = Path(self.counters.spill_dir)
        directory.mkdir(parents=True, exist_ok=True)
        name = "%s-%04d.json" % (
            "".join(char if char.isalnum() or char in "-_" else "-"
                    for char in self.session)[:48] or "session",
            self.counters.blocks_spilled + 1)
        target = directory / name
        payload = json.dumps({"session": self.session, "window": self.window,
                              "threshold": self.counters.threshold,
                              "tokens": tokens,
                              "messages": list(dropped)},
                             ensure_ascii=False).encode("utf-8")
        tmp_fd, tmp_path = tempfile.mkstemp(dir=str(directory), prefix=".tmp-spill-")
        try:
            with os.fdopen(tmp_fd, "wb") as handle:
                handle.write(payload)
            os.replace(tmp_path, target)
        finally:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except OSError:
                pass
        return target

    # --------------------------------------------------------------- the report

    def report(self) -> Dict[str, Any]:
        counters = self.counters.as_dict()
        counters["ratio_now"] = round(self.ratio(), 4)
        counters["spilled_bytes"] = sum(
            path.stat().st_size for path in
            Path(self.counters.spill_dir).glob("*.json")
        ) if Path(self.counters.spill_dir).is_dir() else 0
        return counters


def spill_session(messages: Sequence[Mapping[str, Any]], window: int, *,
                  threshold: float = DEFAULT_THRESHOLD,
                  block_tokens: int = DEFAULT_BLOCK_TOKENS,
                  constraints: Optional[Sequence[Any]] = None,
                  spill_dir: Optional[Path | str] = None,
                  session: str = "") -> Dict[str, Any]:
    """Feed *messages* through one ``ContextSpill`` and return its report."""
    spill = ContextSpill(window, threshold=threshold, block_tokens=block_tokens,
                         constraints=constraints, spill_dir=spill_dir,
                         session=session)
    for message in messages:
        spill.add(message)
    return spill.report()
