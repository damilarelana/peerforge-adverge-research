"""Quality-gated efficiency receipts (contract ``adverge-efficiency-receipt/1``).

The repository already records every model call in a call ledger and every
finished task in ``result.json`` / ``final/stage_output.md``.  What it did not
have was one place that joins those facts to the two questions the harness
literature asks: *how much scarce resource did this run spend?* and *was the
work delivered and accepted?*

This module is a measurement surface, not a router, prompt builder or model
loader.  It reads existing artifacts only; importing it cannot change a run.
It never invents a token count, a price or a quality verdict: a missing
measurement is reported as ``null`` with its state, and an efficiency ratio is
only computed when both sides exist.  The first-read number is a character
count, not converted human-attention minutes.

Contract:

* ``schema`` — ``adverge-efficiency-receipt/1``;
* one receipt per task, written as ``efficiency.json`` only when asked;
* ``accepted`` is ``true``/``false`` only with a quality verdict, otherwise
  ``null``;
* ``tokens_per_accepted`` / ``cost_per_accepted`` / ``calls_per_accepted`` are
  ``null`` unless the run is accepted and the resource was measured;
* a paired baseline comparison is a **quality-gated** verdict, never a bare
  token-saving claim.

Run it with::

    python3 scripts/efficiency_receipt.py tasks/<id>
    python3 scripts/efficiency_receipt.py tasks/<id> --write
    python3 scripts/efficiency_receipt.py tasks/<candidate> --baseline tasks/<baseline>

Exit codes: ``0`` for a receipt; ``2`` when a requested acceptance/non-inferiority
gate is not met; ``1`` for an unreadable task directory.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

SCHEMA = "adverge-efficiency-receipt/1"
LEDGER_NAMES = ("calls.jsonl", "stage_ledger.jsonl", "call_ledger.jsonl")
FINAL_CANDIDATES = ("final/stage_output.md", "final_output.md", "output.md")
FAILED_TERMINALS = {"failed", "cancelled", "canceled", "timeout", "interrupted",
                    "completed_with_failures", "error"}


def _int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _load_json(path: Path) -> Mapping[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, Mapping) else {}


def _ledger_path(task_dir: Path) -> Optional[Path]:
    for name in LEDGER_NAMES:
        path = task_dir / name
        if path.is_file():
            return path
    return None


def _rows(path: Optional[Path]) -> Tuple[List[Mapping[str, Any]], int]:
    if path is None:
        return [], 0
    rows: List[Mapping[str, Any]] = []
    bad = 0
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return [], 1
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except ValueError:
            bad += 1
            continue
        if isinstance(payload, Mapping):
            rows.append(payload)
        else:
            bad += 1
    return rows, bad


def _row_tokens(row: Mapping[str, Any]) -> Optional[Tuple[int, int]]:
    tokens = _as_mapping(row.get("tokens"))
    usage = _as_mapping(row.get("usage"))
    tin = _int(tokens.get("input", tokens.get("prompt_tokens")))
    tout = _int(tokens.get("output", tokens.get("completion_tokens")))
    if tin is None:
        tin = _int(usage.get("input_tokens", usage.get("prompt_tokens")))
    if tout is None:
        tout = _int(usage.get("output_tokens", usage.get("completion_tokens")))
    if tin is None and tout is None:
        return None
    return (tin or 0, tout or 0)


def _row_cost(row: Mapping[str, Any]) -> Optional[float]:
    return _number(row.get("cost", row.get("cost_usd")))


def _row_calls(row: Mapping[str, Any]) -> int:
    value = _int(row.get("calls"))
    return max(1, value or 1)


def _resources(rows: Sequence[Mapping[str, Any]], bad: int) -> Dict[str, Any]:
    tokens_in = 0
    tokens_out = 0
    token_rows = 0
    cost = 0.0
    cost_rows = 0
    calls = 0
    latency = 0
    errors = 0
    for row in rows:
        calls += _row_calls(row)
        pair = _row_tokens(row)
        if pair is not None:
            token_rows += 1
            tokens_in += pair[0]
            tokens_out += pair[1]
        value = _row_cost(row)
        if value is not None:
            cost_rows += 1
            cost += value
        latency_value = _number(row.get("latency_ms"))
        if latency_value is not None:
            latency += latency_value
        if str(row.get("status") or "ok").lower() not in {"ok", "success", "completed", ""}:
            errors += 1
    if token_rows == 0:
        usage_state = "unreported"
        tokens = None
    else:
        usage_state = "provider" if token_rows == len(rows) else "mixed"
        tokens = {"input": tokens_in, "output": tokens_out,
                  "total": tokens_in + tokens_out}
    if cost_rows == 0:
        cost_state = "unaccounted"
        cost_value = None
    elif cost_rows == len(rows):
        cost_state = "accounted"
        cost_value = round(cost, 6)
    else:
        cost_state = "partial"
        cost_value = round(cost, 6)
    return {
        "calls": calls,
        "errors": errors,
        "tokens": tokens,
        "usage_state": usage_state,
        "cost_usd": cost_value,
        "cost_state": cost_state,
        "latency_ms": latency if latency else None,
        "ledger_rows": len(rows),
        "ledger_unreadable_rows": bad,
    }


def _verdict_from(payload: Mapping[str, Any]) -> Optional[Tuple[bool, str]]:
    """A pass/fail verdict from a known field, or ``None`` when none exists."""
    accepted = payload.get("accepted")
    if isinstance(accepted, bool):
        return accepted, "accepted"
    for key in ("all_checks_passed", "passed", "ok"):
        value = payload.get(key)
        if isinstance(value, bool):
            return value, key
    verdict = payload.get("verdict")
    if isinstance(verdict, str):
        word = verdict.strip().lower()
        if word in {"pass", "passed", "accepted", "complete", "completed", "ok"}:
            return True, "verdict"
        if word in {"fail", "failed", "rejected", "error", "incomplete"}:
            return False, "verdict"
    quality = payload.get("quality")
    if isinstance(quality, Mapping):
        nested = _verdict_from(quality)
        if nested is not None:
            return nested
    return None


def _quality(task_dir: Path, result: Mapping[str, Any]) -> Dict[str, Any]:
    status = str(result.get("status") or "").strip().lower()
    if status in FAILED_TERMINALS:
        return {"state": "failed", "verdict": "fail", "score": None,
                "source": "result.status"}
    sources = [("result.json", result)]
    for name in ("verification_result.json", "stage_receipt.json"):
        path = task_dir / name
        if path.is_file():
            sources.append((name, _load_json(path)))
    for source, payload in sources:
        found = _verdict_from(payload)
        if found is not None:
            passed, field = found
            score = _number(payload.get("quality_score"))
            if score is None and isinstance(payload.get("quality"), (int, float)):
                score = _number(payload.get("quality"))
            return {"state": "verified" if passed else "failed",
                    "verdict": "pass" if passed else "fail",
                    "score": score, "source": "%s:%s" % (source, field)}
    verification = task_dir / "verification"
    if verification.is_dir():
        verdicts: List[bool] = []
        for path in sorted(verification.glob("*.json")):
            payload = _load_json(path)
            pytest_value = _int(payload.get("pytest"))
            if pytest_value is not None:
                verdicts.append(pytest_value == 0)
                continue
            found = _verdict_from(payload)
            if found is not None:
                verdicts.append(found[0])
        if verdicts:
            passed = all(verdicts)
            return {"state": "verified" if passed else "failed",
                    "verdict": "pass" if passed else "fail",
                    "score": round(sum(1 for item in verdicts if item) / len(verdicts), 3),
                    "source": "verification/*.json"}
    return {"state": "unverified", "verdict": None, "score": None, "source": ""}


def _final_path(task_dir: Path, result: Mapping[str, Any]) -> Optional[Path]:
    raw = result.get("final_output") or result.get("output_path")
    if raw:
        path = Path(str(raw))
        if not path.is_absolute():
            path = task_dir / path
        if path.is_file():
            return path
    for name in FINAL_CANDIDATES:
        path = task_dir / name
        if path.is_file():
            return path
    return None


def summarize(task_dir: Path | str,
              result: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Build one receipt from artifacts already on disk.  Never raises on a
    missing or malformed artifact; the missing state is the honest answer."""
    task = Path(task_dir)
    if not task.is_dir():
        raise FileNotFoundError(str(task))
    loaded = dict(result) if isinstance(result, Mapping) else _load_json(task / "result.json")
    ledger = _ledger_path(task)
    rows, bad = _rows(ledger)
    resources = _resources(rows, bad)
    quality = _quality(task, loaded)
    final = _final_path(task, loaded)
    output_chars = None
    if final is not None:
        try:
            output_chars = len(final.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            output_chars = None
    status = str(loaded.get("status") or "").strip().lower()
    delivered = bool(final is not None and status not in FAILED_TERMINALS)
    accepted: Optional[bool]
    if quality["state"] == "verified":
        accepted = True
    elif quality["state"] == "failed":
        accepted = False
    else:
        accepted = None
    tokens = resources["tokens"]
    cost = resources["cost_usd"]
    efficiency = {
        "tokens_per_delivered": (tokens["total"] if tokens and delivered else None),
        "tokens_per_accepted": (tokens["total"] if tokens and accepted is True else None),
        "cost_per_delivered": (cost if cost is not None and delivered else None),
        "cost_per_accepted": (cost if cost is not None and accepted is True else None),
        "calls_per_delivered": (resources["calls"] if delivered else None),
        "calls_per_accepted": (resources["calls"] if accepted is True else None),
        "basis": ("accepted" if accepted is True else
                  "unverified" if accepted is None else "not_accepted"),
    }
    sources = []
    if ledger is not None:
        sources.append(ledger.name)
    for name in ("result.json", "verification_result.json", "stage_receipt.json"):
        if (task / name).is_file():
            sources.append(name)
    return {
        "schema": SCHEMA,
        "task_id": str(loaded.get("task_id") or task.name),
        "task_dir": str(task),
        "mode": str(loaded.get("mode") or ""),
        "terminal": status,
        "delivered": delivered,
        "accepted": accepted,
        "quality": quality,
        "resources": {key: resources[key] for key in
                      ("calls", "errors", "tokens", "usage_state", "cost_usd",
                       "cost_state", "latency_ms", "ledger_rows",
                       "ledger_unreadable_rows")},
        "output": {"path": str(final) if final is not None else None,
                   "present": final is not None, "chars": output_chars},
        "efficiency": efficiency,
        "layers": {
            "token": {"tokens": tokens, "cost_usd": cost,
                      "usage_state": resources["usage_state"],
                      "cost_state": resources["cost_state"]},
            "attention": {"first_read_chars": output_chars,
                          "basis": "final-output character count; not human attention minutes"},
            "leverage": {"state": "not_measured",
                         "reason": "this repository has no capability registry or reuse counter"},
        },
        "limitations": [
            "tokens are provider-reported or absent; the receipt never estimates a count",
            "cost is summed only when a call row prices it; unpriced calls stay unaccounted",
            "first_read_chars is a text-volume proxy, not converted human attention minutes",
            "accepted is null unless a deterministic quality verdict exists",
            "a paired comparison is descriptive; it is not a statistical non-inferiority test",
        ],
        "sources": sources,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _resource(candidate: Mapping[str, Any], key: str) -> Optional[float]:
    value = candidate.get("resources", {}).get(key)
    if key == "tokens":
        tokens = value if isinstance(value, Mapping) else None
        return float(tokens["total"]) if tokens and _int(tokens.get("total")) is not None else None
    return _number(value)


def compare(candidate: Mapping[str, Any], baseline: Mapping[str, Any]) -> Dict[str, Any]:
    """A quality-gated, descriptive comparison of two receipts."""
    cand_q = candidate.get("accepted")
    base_q = baseline.get("accepted")
    if base_q is True and cand_q is False:
        quality = "worse"
    elif base_q is False and cand_q is True:
        quality = "better"
    elif cand_q is True and base_q is True:
        quality = "same"
    elif cand_q is False and base_q is False:
        quality = "same"
    else:
        quality = "unknown"
    resource_name = None
    cand_r = base_r = None
    for key in ("tokens", "cost_usd", "calls"):
        cand_r = _resource(candidate, key)
        base_r = _resource(baseline, key)
        if cand_r is not None and base_r is not None:
            resource_name = key
            break
    if cand_r is None or base_r is None:
        relation = "unknown"
    elif cand_r < base_r:
        relation = "lower"
    elif cand_r > base_r:
        relation = "higher"
    else:
        relation = "same"
    if quality == "worse":
        verdict = "quality_regression"
    elif quality == "better":
        verdict = "quality_gain"
    elif quality == "same" and relation == "lower":
        verdict = "improvement"
    elif quality == "same" and relation == "higher":
        verdict = "resource_regression"
    elif quality == "same" and relation == "same":
        verdict = "neutral"
    else:
        verdict = "inconclusive"
    delta = None
    delta_pct = None
    if cand_r is not None and base_r is not None:
        delta = round(cand_r - base_r, 6)
        if base_r:
            delta_pct = round((cand_r - base_r) / base_r * 100.0, 2)
    return {
        "schema": "adverge-efficiency-comparison/1",
        "quality": quality,
        "resource": relation,
        "resource_name": resource_name,
        "candidate": cand_r,
        "baseline": base_r,
        "delta": delta,
        "delta_pct": delta_pct,
        "verdict": verdict,
        "note": ("descriptive paired comparison; quality is compared only when both "
                 "receipts carry a verdict"),
    }


def write(task_dir: Path | str, receipt: Optional[Mapping[str, Any]] = None) -> Path:
    task = Path(task_dir)
    payload = dict(receipt) if isinstance(receipt, Mapping) else summarize(task)
    path = task / "efficiency.json"
    temp = task / ".efficiency.json.tmp"
    temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    temp.replace(path)
    return path


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Quality-gated efficiency receipt from existing run artifacts.")
    parser.add_argument("task", help="task directory (tasks/<id>)")
    parser.add_argument("--baseline", help="baseline task directory to compare")
    parser.add_argument("--write", action="store_true", help="write efficiency.json")
    parser.add_argument("--require-accepted", action="store_true",
                        help="exit 2 unless a deterministic verdict accepts the run")
    parser.add_argument("--require-non-inferior", action="store_true",
                        help="exit 2 unless the paired comparison is an improvement")
    args = parser.parse_args(argv)
    task = Path(args.task)
    if not task.is_dir():
        print("efficiency_receipt: not a task directory: %s" % task, file=sys.stderr)
        return 1
    try:
        receipt = summarize(task)
    except OSError as error:
        print("efficiency_receipt: %s" % error, file=sys.stderr)
        return 1
    out: Dict[str, Any] = {"receipt": receipt}
    comparison = None
    if args.baseline:
        baseline = Path(args.baseline)
        if not baseline.is_dir():
            print("efficiency_receipt: not a baseline directory: %s" % baseline,
                  file=sys.stderr)
            return 1
        try:
            comparison = compare(receipt, summarize(baseline))
        except OSError as error:
            print("efficiency_receipt: %s" % error, file=sys.stderr)
            return 1
        out["comparison"] = comparison
    if args.write:
        try:
            out["written"] = str(write(task, receipt))
        except OSError as error:
            print("efficiency_receipt: cannot write receipt: %s" % error,
                  file=sys.stderr)
            return 1
    print(json.dumps(out, indent=2, sort_keys=True))
    if args.require_accepted and receipt.get("accepted") is not True:
        return 2
    if args.require_non_inferior:
        if comparison is None or comparison.get("verdict") not in {"improvement", "quality_gain"}:
            return 2
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through the CLI
    raise SystemExit(main())
