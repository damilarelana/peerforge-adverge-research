#!/usr/bin/env python3
"""Usage accounting seam (PART 330 §330.2).

The build does not control the harness command: `command_env` holds an
operator-supplied string (`adverge/agents/registry.py:140`), so there is no
output format this module may assume. What it can do is refuse to invent one.

A `UsageRecord` says either "this many tokens were reported, by this source" or
"nothing was reported". The second is a state, not a zero: a run that reports
`tokens_out: 0` because nothing was measured is a lie a budget check would
believe. `state` is `accounted` only when a source actually returned numbers.

No prices. A cost in dollars needs a per-model rate this tree does not have;
turning tokens into money with a table this module made up would put a
fabricated figure in a financial field. Sources report tokens; the budget
reports what it knows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

ACCOUNTED = "accounted"
UNACCOUNTED = "unaccounted"

SOURCE_OLLAMA = "ollama"
SOURCE_HARNESS = "harness"
SOURCE_NONE = "none"


@dataclass(frozen=True)
class UsageRecord:
    """One measured (or unmeasured) use of a model, from one source."""

    source: str = SOURCE_NONE
    agent_id: str = ""
    tokens_in: Optional[int] = None
    tokens_out: Optional[int] = None
    state: str = UNACCOUNTED
    detail: str = ""
    cost_usd: Optional[float] = None
    extra: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "source": self.source,
            "agent_id": self.agent_id,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "state": self.state,
            "detail": self.detail,
            "cost_usd": self.cost_usd,
            "extra": dict(self.extra),
        }

    @property
    def accounted(self) -> bool:
        return self.state == ACCOUNTED


def unaccounted(source: str = SOURCE_NONE, detail: str = "",
                agent_id: str = "") -> UsageRecord:
    """An explicit 'nothing was measured', never a silent zero."""
    return UsageRecord(source=source, agent_id=agent_id, state=UNACCOUNTED,
                       detail=detail)


def accounted(source: str, tokens_in: int, tokens_out: int, agent_id: str = "",
              detail: str = "", cost_usd: Optional[float] = None,
              extra=None) -> UsageRecord:
    """A measured record. Counts are integers; a caller with one count passes 0.

    ``cost_usd`` is ``None`` when no rate was declared for a direction that has
    tokens: a cost of ``0.0`` would be a claim, and an unknown cost is not free.
    """
    return UsageRecord(source=source, agent_id=agent_id,
                       tokens_in=int(tokens_in), tokens_out=int(tokens_out),
                       state=ACCOUNTED, detail=detail, cost_usd=cost_usd,
                       extra=dict(extra or {}))


def _count(value: Any) -> Optional[int]:
    """A token count, or None. Booleans are not counts; neither are floats with
    a fraction, negative numbers or missing keys."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value < 0:
        return None
    return int(value)


def from_ollama_response(data: Any, agent_id: str = "") -> UsageRecord:
    """Read the token counts an Ollama `/api/generate` reply carries.

    The daemon reports `prompt_eval_count` and `eval_count`. When either is
    absent the record is `unaccounted` with a reason — the old client dropped
    both fields silently (PART 330 §330.1), and dropping is how a run ends up
    looking free.
    """
    if not isinstance(data, Mapping):
        return unaccounted(SOURCE_OLLAMA, "the reply was not an object", agent_id)
    tokens_in = _count(data.get("prompt_eval_count"))
    tokens_out = _count(data.get("eval_count"))
    if tokens_in is None and tokens_out is None:
        return unaccounted(SOURCE_OLLAMA, "the reply carried no token counts", agent_id)
    missing = [name for name, value in (("prompt_eval_count", tokens_in),
                                        ("eval_count", tokens_out))
               if value is None]
    return UsageRecord(source=SOURCE_OLLAMA, agent_id=agent_id,
                       tokens_in=tokens_in if tokens_in is not None else 0,
                       tokens_out=tokens_out if tokens_out is not None else 0,
                       state=ACCOUNTED,
                       detail=("partial: %s absent" % ", ".join(missing)) if missing else "",
                       extra={k: data[k] for k in ("model", "total_duration",
                                                   "eval_duration")
                              if k in data})


def flat_cost(source: str, cost_usd: float, agent_id: str = "",
              detail: str = "flat cost declared per call") -> UsageRecord:
    """A record priced by declaration, not by tokens (PART 335 §335.2).

    Some harnesses are subscription CLIs: they report no token counts, and a
    per-million-token rate has nothing to multiply. The operator can still say
    what one call costs. The record keeps `tokens_*: None` — it does not pretend
    a count — and carries the declared amount, so a ceiling can use it.
    """
    return UsageRecord(source=source, agent_id=agent_id,
                       tokens_in=None, tokens_out=None, state=ACCOUNTED,
                       detail=detail, cost_usd=round(float(cost_usd), 9))


def summarise(records) -> dict:
    """Aggregate records into the block a run result carries.

    `state` is `accounted` only when at least one record is, and `sources`
    names which ones contributed. A mix of accounted and unaccounted is
    reported as accounted with `partial: true`, because the counts that exist
    are real and the ones that do not are named.
    """
    rows = list(records or [])
    accounted = [r for r in rows if getattr(r, "accounted", False)]
    sources = sorted({r.source for r in accounted})
    tokens_in = sum(int(r.tokens_in or 0) for r in accounted)
    tokens_out = sum(int(r.tokens_out or 0) for r in accounted)
    priced = [r for r in accounted if getattr(r, "cost_usd", None) is not None]
    if not priced:
        cost_state = UNACCOUNTED
    elif len(priced) == len(accounted):
        cost_state = ACCOUNTED
    else:
        cost_state = "partial"
    return {
        "state": ACCOUNTED if accounted else UNACCOUNTED,
        "records": len(rows),
        "accounted_records": len(accounted),
        "partial": bool(accounted) and len(accounted) != len(rows),
        "sources": sources,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_state": cost_state,
        "cost_usd": (round(sum(float(r.cost_usd) for r in priced), 6)
                     if priced else None),
        "priced_records": len(priced),
    }
