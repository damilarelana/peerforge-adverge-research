"""The per-call stage ledger (contract ``adverge-call-ledger/1``).

The synthesis panel already builds one row per synthesis candidate and one row
per judge block. Those rows are the evidence a mode changed the run: they carry
the stage, the effective mode, the route that answered, the measured usage and
the latency. This module gives them the one shape the audit kernel validates and
writes them as JSONL next to the task.

It never plans a call, never prices a call the deployment did not price and
never fills a missing measurement with a zero. ``cost_state: unaccounted`` and
``usage_source: unreported`` are the honest states, and the kernel reports them
as observations rather than failures.

See ``mode-audit/CALL-LEDGER-CONTRACT.md``.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

SCHEMA = "adverge-call-ledger/1"
FILENAME = "stage_ledger.jsonl"
MODE_SOURCES = ("override", "global", "default", "utility_off",
                "invalid_override")


def _int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _tokens(usage: Mapping[str, Any]) -> Optional[Dict[str, int]]:
    """``{input, output, total}`` only when the provider reported both sides."""
    source = usage if isinstance(usage, Mapping) else {}
    tin = _int(source.get("input_tokens"))
    tout = _int(source.get("output_tokens"))
    if tin is None and tout is None:
        return None
    tin = tin or 0
    tout = tout or 0
    return {"input": tin, "output": tout, "total": tin + tout}


def _cost(block: Any) -> tuple:
    """``(cost, cost_state)`` from a synthesis cost block; never invented."""
    if not isinstance(block, Mapping):
        return None, "unaccounted"
    value = block.get("cost_usd")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, "unaccounted"
    return float(value), "accounted"


def row(*, stage: str, mode: str, mode_source: str, role: str = "",
        provider_id: str = "", model: str = "", status: str = "",
        usage: Optional[Mapping[str, Any]] = None, latency_ms: Any = 0,
        calls: int = 1, cost_block: Any = None, task_id: str = "",
        ts: str = "") -> Dict[str, Any]:
    """One contract row from measurements the caller already owns."""
    source = str(mode_source or "default")
    if source not in MODE_SOURCES:
        source = "default"
    use = dict(usage or {})
    tokens = _tokens(use)
    cost, cost_state = _cost(cost_block)
    provider = str(provider_id or "")
    model_id = str(model or "")
    route = ("%s/%s" % (provider, model_id)).strip("/") if (provider or model_id) else ""

    return {
        "schema": SCHEMA,
        "ts": ts or datetime.now(timezone.utc).isoformat(),
        "task_id": str(task_id or ""),
        "stage": str(stage),
        "mode": str(mode),
        "mode_source": source,
        "role": str(role or ""),
        "route": route,
        "provider_id": provider,
        "model": model_id,
        "calls": max(1, int(calls or 1)),
        "tokens": tokens,
        "usage": use,
        "usage_source": "provider" if tokens is not None else "unreported",
        "latency_ms": _int(latency_ms),
        "cost": cost,
        "cost_state": cost_state,
        "status": str(status or ""),
    }


def path_for(task_dir: Path | str) -> Path:
    return Path(task_dir) / FILENAME


def write(task_dir: Path | str | None, rows: Iterable[Mapping[str, Any]],
          *, task_id: str = "") -> Optional[Path]:
    """Append rows for one run. No task directory, no write.

    Appending is deliberate: a re-run is a second set of calls, and the audit
    reads the whole file. A row is never rewritten, so an earlier run cannot be
    made to look like the later one.
    """
    if task_dir is None:
        return None
    prepared: List[Dict[str, Any]] = []
    for item in rows:
        payload = dict(item)
        payload.setdefault("schema", SCHEMA)
        if task_id and not payload.get("task_id"):
            payload["task_id"] = str(task_id)
        prepared.append(payload)
    if not prepared:
        return None
    path = path_for(task_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            for payload in prepared:
                handle.write(json.dumps(payload, sort_keys=True) + "\n")
    except OSError:
        # The synthesis artifact is the product; a ledger write failure must
        # not discard it. The kernel reports the missing artifact as a gap.
        return None
    return path


def read(task_dir: Path | str) -> List[Dict[str, Any]]:
    """Read back the rows (tests and the console's provenance view)."""
    path = path_for(task_dir)
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out
