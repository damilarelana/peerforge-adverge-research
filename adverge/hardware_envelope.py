"""P4 hardware envelope — the contract, its derivation, and its refusal.

The reference names the hardware tiers (T4 16 GB, L4 24 GB, RTX PRO 6000 ×¼/×½/×1
at 24/48/96 GB, A100 40 GB). The per-tier *strongest model*, *quantization*,
*cost per hour* and *measured throughput* are supplied as data, not guessed:
the shipped table is transcribed from ``hanxiao/low-budget-high-performance``
(``catalog.json``, commit 1a9add0, measured 2026-12-01..05) and every row names
that provenance. A table can still be replaced with
``PEERFORGE_HARDWARE_RECIPE_TABLE``.

Inventing a row would turn a planning surface into a promise — a ``$/M`` with no
measured row behind it reads as measured.

The rule this module enforces is that **``$/M`` is derived, never supplied**:

    usd_per_million_tokens = usd_per_hour / (tokens_per_second × 0.0036)

so a row is four *inputs* (model, quantization, $/h with its basis and source,
and a measured throughput) and one *result*. A row that supplies its own ``$/M``
is refused, because that number and the arithmetic that produced the inputs can
disagree and nothing would notice.

Two consequences that matter more than the field list:

* **``$/h`` is never assumed to be zero.** "I already own the hardware" is an
  accounting choice, and the contract makes it say so: ``usd_per_hour_basis`` is
  ``rental``, ``amortized`` or ``marginal-energy``, and ``0`` is legal only under
  ``marginal-energy`` — with the basis printed beside the number. At 6 tokens/s
  a $1.50/h tier costs ≈ $69/M and a $0/h row would report free, which is the
  opposite of the finding the surface exists to produce.
* **No throughput, no dollars.** A row without a measured ``tokens_per_second``
  is refused rather than estimated.

Supplying a table is one file:

    PEERFORGE_HARDWARE_RECIPE_TABLE=/path/to/recipe_table.json

    {"schema_version": 1,
     "tiers": {"t4-16gb": {
         "strongest_model": "…", "quantization": "…",
         "usd_per_hour": 1.5, "usd_per_hour_basis": "amortized",
         "usd_per_hour_source": "capex 9000 USD / 6000 h",
         "observed_at": "2026-12-07", "tokens_per_second": 42.0}}}

``python3 -m adverge.hardware_envelope --validate`` checks the shipped table or
one named by the environment; ``--probe URL MODEL`` measures throughput on a
host and prints a row; ``--template`` prints the empty shape; ``--run-cost
LEDGER.jsonl --tier TIER`` prices a run's output tokens from the call ledger at
that tier's derived rate. The shipped table is the data dependency made good;
a missing or replaced table still gets the refusal below, which is the honest
answer and the one the register records.

The derived value carries ``"unit": "output-token"``. It is not a prompt price
and must not be compared to one: local prefill is faster than local decode and
is not measured by this envelope.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

#: The environment variable that names a supplied recipe table.
TABLE_ENV = "PEERFORGE_HARDWARE_RECIPE_TABLE"

#: The data shipped with the application; the environment overrides it.
DEFAULT_TABLE = Path(__file__).resolve().with_name("hardware_recipe_table.json")

#: Tier ids and the hardware the reference names. Order is the reference's.
#: The RTX PRO 6000 rows are fractions of one card, not a count of cards:
#: ×¼ is a 24 GB MIG slice, ×½ is a 48 GB half-card, ×1 is the 96 GB card.
TIERS: tuple = (
    {"id": "t4-16gb", "name": "Tesla T4", "vram_gb": 16, "count": 1},
    {"id": "l4-24gb", "name": "L4", "vram_gb": 24, "count": 1},
    {"id": "rtx-pro-6000-quarter", "name": "RTX PRO 6000 ×¼", "vram_gb": 24, "count": 1},
    {"id": "rtx-pro-6000-half", "name": "RTX PRO 6000 ×½", "vram_gb": 48, "count": 1},
    {"id": "rtx-pro-6000-full", "name": "RTX PRO 6000 ×1", "vram_gb": 96, "count": 1},
    {"id": "a100-40gb", "name": "A100", "vram_gb": 40, "count": 1},
)

#: The row keys a complete envelope needs — all of them inputs. The result
#: (``usd_per_million_tokens``) is derived from these and is not a field.
ROW_FIELDS = ("strongest_model", "quantization", "usd_per_hour",
              "usd_per_hour_basis", "usd_per_hour_source", "observed_at",
              "tokens_per_second")

#: The derived field, the unit it is measured in, and the constant that turns
#: $/h at N tokens/s into $/M. The unit is explicit because a local figure is
#: output-side only; comparing it to a prompt price would mix two objects.
DERIVED_FIELD = "usd_per_million_tokens"
UNIT = "output-token"
_TOKENS_PER_HOUR_PER_TPS = Decimal(3600)
_PER_MILLION = Decimal(1_000_000)

#: The only bases a $/h figure may declare.
PRICE_BASES = ("rental", "amortized", "marginal-energy")

#: The sentence a caller gets while the table is absent.
REFUSAL = (
    "no hardware recipe table is available: the per-tier strongest model, "
    "quantization, $/h (with its basis and source) and measured throughput live "
    "outside this workspace (supply one via %s). $/M is derived from those "
    "inputs; rows are not invented." % TABLE_ENV
)


class NoRecipeTable(RuntimeError):
    """The table is absent; the refusal sentence is the message."""

    def __init__(self, tier: str = "") -> None:
        self.tier = str(tier or "")
        message = REFUSAL if not self.tier else "%s (asked for %s)" % (REFUSAL, self.tier)
        super().__init__(message)


class TableInvalid(ValueError):
    """A supplied row is unusable; the message names the tier and the field."""

    def __init__(self, tier: str, field: str, reason: str) -> None:
        self.tier = str(tier)
        self.field = str(field)
        super().__init__("%s: %s — %s" % (self.tier, self.field, reason))


class UnknownTier(ValueError):
    """The tier id is not one the reference names."""


def tier_ids() -> List[str]:
    return [row["id"] for row in TIERS]


def tier(tier_id: str) -> Dict[str, Any]:
    """The hardware row for *tier_id* (no prices — those live in the table)."""
    wanted = str(tier_id or "").strip()
    for row in TIERS:
        if row["id"] == wanted:
            return dict(row)
    raise UnknownTier("unknown hardware tier %r; known: %s"
                      % (wanted, ", ".join(tier_ids())))


def table_path(path: Optional[str] = None) -> Optional[Path]:
    """The table this process would read, or ``None`` when none is available.

    An explicit *path* wins, including ``""`` (which means "deliberately no
    table" and is how the refusal path stays testable). Otherwise the
    environment names the table; when it does not, the shipped table is used.
    """
    raw = path if path is not None else os.environ.get(TABLE_ENV, "")
    text = str(raw or "").strip()
    if text:
        return Path(text).expanduser()
    if path is None and DEFAULT_TABLE.is_file():
        return DEFAULT_TABLE
    return None


def recipe_table(path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The supplied table, or ``None``.

    A configured but unreadable file is *not* ``None``: it raises, because
    "no table" and "the table you pointed me at is broken" are different facts
    and only one of them is solved by supplying a table.
    """
    resolved = table_path(path)
    if resolved is None:
        return None
    try:
        payload = json.loads(resolved.read_text(encoding="utf-8"))
    except OSError as exc:
        raise NoRecipeTable("the recipe table at %s cannot be read: %s"
                            % (resolved, exc)) from exc
    except ValueError as exc:
        raise NoRecipeTable("the recipe table at %s is not JSON: %s"
                            % (resolved, exc)) from exc
    if not isinstance(payload, Mapping):
        raise NoRecipeTable("the recipe table at %s is not a JSON object" % resolved)
    rows = payload.get("tiers")
    if not isinstance(rows, Mapping):
        raise NoRecipeTable("the recipe table at %s has no 'tiers' object" % resolved)
    return dict(payload)


def _decimal(value: Any, tier_id: str, field: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise TableInvalid(tier_id, field, "not a number: %r" % (value,)) from exc
    if not number.is_finite():
        raise TableInvalid(tier_id, field, "not a finite number: %r" % (value,))
    return number


def _text(value: Any) -> str:
    return str(value or "").strip()


def validate_row(tier_id: str, row: Mapping[str, Any]) -> Dict[str, Any]:
    """Check one supplied row and return the envelope with ``$/M`` derived.

    Raises :class:`TableInvalid` naming the first unusable field. Every rule here
    exists because the alternative is a number that reads as measured when it is
    not.
    """
    if not isinstance(row, Mapping):
        raise TableInvalid(tier_id, "row", "not a JSON object")
    missing = [field for field in ROW_FIELDS if field not in row]
    if missing:
        raise TableInvalid(tier_id, ", ".join(missing), "the row omits it")
    if DERIVED_FIELD in row:
        raise TableInvalid(
            tier_id, DERIVED_FIELD,
            "is derived from the inputs; supplying it would let the result and "
            "the arithmetic disagree")

    for field in ("strongest_model", "quantization", "usd_per_hour_source"):
        if not _text(row.get(field)):
            raise TableInvalid(tier_id, field, "must be a non-empty string")

    basis = _text(row.get("usd_per_hour_basis")).lower()
    if basis not in PRICE_BASES:
        raise TableInvalid(tier_id, "usd_per_hour_basis",
                           "%r is not one of %s" % (basis, ", ".join(PRICE_BASES)))

    observed = _text(row.get("observed_at"))
    try:
        datetime.fromisoformat(observed.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TableInvalid(tier_id, "observed_at",
                           "not an ISO date: %r" % observed) from exc

    usd_per_hour = _decimal(row.get("usd_per_hour"), tier_id, "usd_per_hour")
    if usd_per_hour < 0:
        raise TableInvalid(tier_id, "usd_per_hour", "cannot be negative")
    if usd_per_hour == 0 and basis != "marginal-energy":
        raise TableInvalid(
            tier_id, "usd_per_hour",
            "a zero hour-rate is only legal with basis 'marginal-energy'; "
            "owned hardware still costs electricity and amortisation, and a "
            "zero row wins every comparison silently")

    tps = _decimal(row.get("tokens_per_second"), tier_id, "tokens_per_second")
    if tps <= 0:
        raise TableInvalid(tier_id, "tokens_per_second",
                           "must be positive; throughput is measured, not assumed")

    per_million = usd_per_hour * _PER_MILLION / (tps * _TOKENS_PER_HOUR_PER_TPS)
    envelope = {field: row[field] for field in ROW_FIELDS}
    envelope["usd_per_hour"] = float(usd_per_hour)
    envelope["tokens_per_second"] = float(tps)
    envelope["unit"] = UNIT
    envelope[DERIVED_FIELD] = float(per_million.quantize(Decimal("0.000001")))
    envelope["derivation"] = (
        "%.6f USD/h / (%.3f tokens/s x 0.0036) = %.6f USD/M"
        % (float(usd_per_hour), float(tps), float(per_million)))
    return envelope


def resolve(tier_id: str, path: Optional[str] = None) -> Dict[str, Any]:
    """The envelope for *tier_id*: the hardware row plus its derived prices.

    Raises :class:`UnknownTier` for a tier the reference does not name,
    :class:`NoRecipeTable` when the table or the tier's row is missing, and
    :class:`TableInvalid` when the row is present but unusable. Never fills a gap
    with a guess.
    """
    hardware = tier(tier_id)
    table = recipe_table(path)
    if table is None:
        raise NoRecipeTable(hardware["id"])
    rows = table["tiers"]
    row = rows.get(hardware["id"])
    if not isinstance(row, Mapping):
        raise NoRecipeTable("%s (the table names %s)"
                            % (hardware["id"], ", ".join(sorted(rows)) or "no tier"))
    return {
        "tier": dict(hardware),
        "envelope": validate_row(hardware["id"], row),
        "source": str(table_path(path) or ""),
    }


def envelope(path: Optional[str] = None) -> Dict[str, Any]:
    """What a page can show without raising: the tiers, the rows it can resolve,
    and the refusal for the ones it cannot."""
    table = recipe_table(path)
    rows: Dict[str, Any] = {}
    errors: Dict[str, str] = {}
    if table is not None:
        for hardware in TIERS:
            raw = table["tiers"].get(hardware["id"])
            try:
                rows[hardware["id"]] = validate_row(hardware["id"], raw or {})
            except TableInvalid as exc:
                errors[hardware["id"]] = str(exc)
    return {
        "tiers": [dict(row) for row in TIERS],
        "table": str(table_path(path) or ""),
        "available": bool(rows),
        "rows": rows,
        "errors": errors,
        "refusal": "" if rows else REFUSAL,
        "fields": list(ROW_FIELDS),
        "derived": DERIVED_FIELD,
        "unit": UNIT,
        "bases": list(PRICE_BASES),
    }


# --------------------------------------------------------------------- probes

def _post_json(url: str, payload: Mapping[str, Any],
               headers: Mapping[str, str]) -> Dict[str, Any]:
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **dict(headers)},
        method="POST")
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def probe_throughput(base_url: str, model: str, *,
                     key_env: str = "", prompt: str = "Reply with the single word: ready.",
                     max_tokens: int = 128,
                     post: Optional[Callable[..., Dict[str, Any]]] = None,
                     clock: Callable[[], float] = time.monotonic) -> Dict[str, Any]:
    """Measure tokens/s against an OpenAI-compatible endpoint.

    This is the denominator the envelope needs. It is measured, printed raw, and
    never estimated: a server that returns no usage still yields a wall-clock
    throughput over the emitted text, and the result says which it used.
    """
    base = str(base_url or "").rstrip("/")
    if not base:
        raise ValueError("a base URL is required (e.g. http://127.0.0.1:11434/v1)")
    key = os.environ.get(key_env, "") if key_env else ""
    headers = {"Authorization": "Bearer " + key} if key else {}
    send = post or _post_json
    started = clock()
    payload = send(base + "/chat/completions", {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0,
    }, headers)
    elapsed = max(clock() - started, 1e-9)
    usage = payload.get("usage") or {}
    completion = usage.get("completion_tokens")
    source = "usage.completion_tokens"
    if not isinstance(completion, (int, float)) or completion <= 0:
        text = ""
        for choice in payload.get("choices") or []:
            text += str((choice.get("message") or {}).get("content") or "")
        completion = max(len(text.split()), 1)
        source = "whitespace words (the server published no usage)"
    return {
        "model": model,
        "base_url": base,
        "tokens": int(completion),
        "seconds": round(elapsed, 3),
        "tokens_per_second": round(float(completion) / elapsed, 3),
        "tokens_source": source,
    }


def present(path: Optional[str] = None) -> Dict[str, Any]:
    """A presentation-safe view for a Connections surface.

    It is deliberately not the envelope itself: a row the table cannot resolve is
    carried with ``status: "unavailable"`` and its reason, never a zero dollar
    amount. A caller can render the refusal without deciding what a missing
    price means.

    The read is **total**: a table the environment names but that is missing,
    unreadable or not JSON is carried as a refusal with the reader's own reason.
    ``envelope()`` still raises for that case, because a direct caller may want
    to distinguish it; a page may not, and must not turn a mistyped path into a
    500 with no sentence in it.
    """
    try:
        payload = envelope(path)
    except NoRecipeTable as exc:
        payload = {
            "available": False,
            "refusal": str(exc),
            "table": str(table_path(path) or ""),
            "rows": {},
            "errors": {},
        }
    rows: List[Dict[str, Any]] = []
    for hardware in TIERS:
        tid = hardware["id"]
        resolved = payload["rows"].get(tid)
        base = {
            "id": tid,
            "name": hardware["name"],
            "vram_gb": hardware["vram_gb"],
            "count": hardware["count"],
        }
        if resolved is None:
            base.update({
                "status": "unavailable",
                "reason": payload["errors"].get(tid) or payload["refusal"],
            })
        else:
            base.update({
                "status": "ok",
                "strongest_model": resolved["strongest_model"],
                "quantization": resolved["quantization"],
                "usd_per_hour": resolved["usd_per_hour"],
                "usd_per_hour_basis": resolved["usd_per_hour_basis"],
                "tokens_per_second": resolved["tokens_per_second"],
                "usd_per_million_tokens": resolved[DERIVED_FIELD],
                "unit": resolved["unit"],
                "source": resolved["usd_per_hour_source"],
                "observed_at": resolved["observed_at"],
            })
        rows.append(base)
    return {
        "schema_version": 1,
        "available": payload["available"],
        "unit": UNIT,
        "refusal": payload["refusal"],
        "table": payload["table"],
        "tiers": [dict(row) for row in TIERS],
        "rows": rows,
        "errors": dict(payload["errors"]),
        "fields": list(ROW_FIELDS),
        "derived": DERIVED_FIELD,
        "bases": list(PRICE_BASES),
    }


def _output_tokens(row: Mapping[str, Any]) -> Optional[int]:
    """The generated-token count a ledger row carries, or ``None``.

    Rows come from more than one ledger generation: ``tokens.output`` is the
    canonical shape, ``usage.output_tokens`` / ``completion_tokens`` are the
    provider shapes. A row that reports no count is unpriced, never zero.
    """
    tokens = row.get("tokens")
    if isinstance(tokens, Mapping):
        value = tokens.get("output")
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    usage = row.get("usage")
    if isinstance(usage, Mapping):
        for key in ("output_tokens", "completion_tokens"):
            value = usage.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                return value
    value = row.get("output_tokens")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def run_cost(rows: List[Mapping[str, Any]],
             usd_per_million_output: float) -> Dict[str, Any]:
    """Price a run's *output* tokens by stage at one envelope's rate.

    A workflow is not priced by the unit: this function is the multiplication
    that turns a call ledger into a run figure. It never invents a count — a
    row with no reported output tokens is reported as ``unpriced_rows`` and
    excluded, not treated as zero tokens. Prompt tokens are counted for context
    but are not priced, because the unit is output-side only.
    """
    price = Decimal(str(usd_per_million_output))
    if not price.is_finite() or price < 0:
        raise ValueError("a non-negative output-token price is required")
    stages: Dict[str, Dict[str, Any]] = {}
    unpriced = 0
    input_tokens = 0
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        stage = str(row.get("stage") or "(unnamed)")
        bucket = stages.setdefault(stage, {"stage": stage, "rows": 0,
                                           "output_tokens": 0})
        bucket["rows"] += 1
        tokens = row.get("tokens")
        if isinstance(tokens, Mapping):
            value = tokens.get("input")
            if isinstance(value, int) and not isinstance(value, bool):
                input_tokens += value
        output = _output_tokens(row)
        if output is None:
            unpriced += 1
            continue
        bucket["output_tokens"] += output
    ordered = []
    total_output = 0
    total_usd = Decimal(0)
    for stage in sorted(stages):
        bucket = stages[stage]
        usd = (Decimal(bucket["output_tokens"]) * price / _PER_MILLION)
        total_output += bucket["output_tokens"]
        total_usd += usd
        bucket["usd"] = float(usd.quantize(Decimal("0.000001")))
        ordered.append(bucket)
    return {
        "unit": UNIT,
        "usd_per_million_output_tokens": float(price),
        "rows": len(rows),
        "priced_rows": len(rows) - unpriced,
        "unpriced_rows": unpriced,
        "output_tokens": total_output,
        "input_tokens_observed": input_tokens,
        "usd": float(total_usd.quantize(Decimal("0.000001"))),
        "stages": ordered,
    }


def _read_ledger(path: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except ValueError:
                continue
            if isinstance(payload, Mapping):
                rows.append(dict(payload))
    return rows


def template() -> Dict[str, Any]:
    """The empty shape, so an operator can see what a row needs."""
    return {
        "schema_version": 1,
        "tiers": {tier_id: {field: None for field in ROW_FIELDS}
                  for tier_id in tier_ids()},
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="P4 hardware envelope: validate a recipe table, or measure "
                    "the throughput its $/M is derived from.")
    parser.add_argument("--table", default=None,
                        help="recipe table (default: %s)" % TABLE_ENV)
    parser.add_argument("--validate", action="store_true",
                        help="check every tier's row; exit 2 on the first error")
    parser.add_argument("--probe", nargs=2, metavar=("BASE_URL", "MODEL"),
                        help="measure tokens/s against an OpenAI-compatible server")
    parser.add_argument("--key-env", default="",
                        help="environment variable holding the bearer key")
    parser.add_argument("--template", action="store_true",
                        help="print the empty table shape")
    parser.add_argument("--run-cost", default=None, metavar="LEDGER",
                        help="price a JSONL call ledger's output tokens")
    parser.add_argument("--tier", default=None,
                        help="the hardware tier --run-cost prices at")
    args = parser.parse_args(argv)

    if args.template:
        print(json.dumps(template(), indent=2))
        return 0

    if args.probe:
        try:
            result = probe_throughput(args.probe[0], args.probe[1],
                                      key_env=args.key_env)
        except Exception as exc:  # noqa: BLE001 - the message is the report
            print("probe failed: %s" % exc, file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2))
        return 0

    if args.run_cost:
        if not args.tier:
            print("--run-cost needs --tier (the rate comes from the row)",
                  file=sys.stderr)
            return 2
        try:
            resolved = resolve(args.tier, args.table)
            priced = run_cost(_read_ledger(args.run_cost),
                              resolved["envelope"][DERIVED_FIELD])
        except (OSError, NoRecipeTable, TableInvalid, UnknownTier, ValueError) as exc:
            print("run-cost failed: %s" % exc, file=sys.stderr)
            return 2
        priced["tier"] = args.tier
        print(json.dumps(priced, indent=2))
        return 0

    if args.validate:
        try:
            payload = envelope(args.table)
        except NoRecipeTable as exc:
            print("FAIL: %s" % exc, file=sys.stderr)
            return 2
        for hardware in TIERS:
            tid = hardware["id"]
            row = payload["rows"].get(tid)
            if row is not None:
                print("ok   %-18s %-28s %8.3f USD/h (%s)  %8.1f tok/s  %10.4f USD/M"
                      % (tid, row["strongest_model"], row["usd_per_hour"],
                         row["usd_per_hour_basis"], row["tokens_per_second"],
                         row[DERIVED_FIELD]))
            else:
                print("FAIL %-18s %s" % (tid, payload["errors"].get(tid, "no row")))
        return 0 if not payload["errors"] else 2

    print(REFUSAL, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
