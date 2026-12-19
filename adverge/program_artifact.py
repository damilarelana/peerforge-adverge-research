"""Program-artifact readiness (contract ``adverge-program-artifact/1``).

AutoSim's transferable lesson is not "run an untrusted simulator here". It is
that a program which claims to explain measurements must be readable and carry
its equations, unit-labelled parameters, assumptions, held-out evidence and
lineage. This module is the narrow, safe part of that lesson: a validator for a
program/simulation artifact that this repository or an external tool produced.

It **never executes the candidate**, never imports it, and never claims that a
declared metric was reproduced. The receipt says ``execution_state`` is
``declared`` or ``not_run``; a human or an external trusted evaluator still owns
execution. The validator is therefore usable before a candidate is ever run and
cannot become a second sandbox.

Artifact layout::

    artifact.json      the metadata contract below
    program.py         the source (the path is in artifact.json)
    program_receipt.json   written only with --write

Run::

    python3 scripts/program_artifact.py validate artifacts/<id>
    python3 scripts/program_artifact.py validate artifacts/<id> --require-ready

Exit codes: ``0`` for a receipt; ``2`` when ``--require-ready`` and the artifact
is refused; ``1`` for an unreadable directory or a write failure.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

SCHEMA = "adverge-program-artifact/1"
CLAIMS = ("program", "simulation")
MAX_EQUATION_CHARS = 600
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _sha256(path: Path) -> Optional[str]:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _inside(root: Path, raw: Any) -> Optional[Path]:
    """Resolve a relative source path inside *root*; an escape is refused."""
    name = _text(raw)
    if not name:
        return None
    path = Path(name)
    if path.is_absolute():
        return None
    try:
        resolved = (root / path).resolve()
        resolved.relative_to(root.resolve())
    except (OSError, ValueError):
        return None
    return resolved if resolved.is_file() else None


def _check(checks: List[Dict[str, Any]], check_id: str, ok: bool,
           detail: str = "") -> None:
    checks.append({"id": check_id, "ok": bool(ok), "detail": detail})


def _validate_equations(value: Any, source_lines: int,
                        parameter_names: set, checks: List[Dict[str, Any]]) -> None:
    if not isinstance(value, list) or not value:
        _check(checks, "equations", False, "a simulation needs at least one equation")
        return
    terms: set = set()
    ok = True
    for index, entry in enumerate(value):
        label = "equation[%d]" % index
        if not isinstance(entry, Mapping):
            _check(checks, label, False, "must be an object")
            ok = False
            continue
        term = _text(entry.get("term"))
        equation = _text(entry.get("equation"))
        description = _text(entry.get("description"))
        if not term or term in terms:
            _check(checks, label + ".term", False, "term must be unique and non-empty")
            ok = False
        terms.add(term)
        if not equation or "$" in equation or len(equation) > MAX_EQUATION_CHARS:
            _check(checks, label + ".equation", False,
                   "equation must be non-empty, <= %d chars and have no $ delimiter"
                   % MAX_EQUATION_CHARS)
            ok = False
        if not description:
            _check(checks, label + ".description", False, "description is required")
            ok = False
        lines = entry.get("lines")
        ranges_ok = isinstance(lines, list) and bool(lines)
        if ranges_ok:
            for span in lines:
                if (not isinstance(span, (list, tuple)) or len(span) != 2
                        or any(not isinstance(item, int) for item in span)
                        or span[0] < 1 or span[1] < span[0] or span[1] > source_lines):
                    ranges_ok = False
                    break
        _check(checks, label + ".lines", ranges_ok,
               "line ranges must be 1-based and inside program.py")
        ok = ok and ranges_ok
        refs = entry.get("parameters")
        if refs is not None:
            if not isinstance(refs, list) or any(_text(item) not in parameter_names for item in refs):
                _check(checks, label + ".parameters", False,
                       "equation parameters must be declared in parameters")
                ok = False
    _check(checks, "equations", ok, "all equation mappings are valid")


def _validate_parameters(value: Any, checks: List[Dict[str, Any]]) -> set:
    if not isinstance(value, list) or not value:
        _check(checks, "parameters", False, "a simulation needs at least one parameter")
        return set()
    names: set = set()
    ok = True
    for index, entry in enumerate(value):
        label = "parameter[%d]" % index
        if not isinstance(entry, Mapping):
            _check(checks, label, False, "must be an object")
            ok = False
            continue
        name = _text(entry.get("name"))
        unit = _text(entry.get("unit"))
        if not name or name in names:
            _check(checks, label + ".name", False, "name must be unique and non-empty")
            ok = False
        names.add(name)
        if not unit:
            _check(checks, label + ".unit", False, "every parameter needs a unit")
            ok = False
        fitted = entry.get("fitted")
        if fitted is not None and not isinstance(fitted, bool):
            _check(checks, label + ".fitted", False, "fitted must be boolean")
            ok = False
        if entry.get("value") is not None and _number(entry.get("value")) is None:
            _check(checks, label + ".value", False, "value must be finite or null")
            ok = False
    _check(checks, "parameters", ok, "all parameters are unit-labelled and unique")
    return names


def _validate_dataset(value: Any, checks: List[Dict[str, Any]]) -> None:
    if not isinstance(value, Mapping):
        _check(checks, "dataset", False, "a simulation needs a dataset split")
        return
    rows = {}
    for key in ("train", "validation", "test"):
        items = value.get(key)
        okay = isinstance(items, list) and bool(items) and all(_text(item) for item in items)
        rows[key] = {_text(item) for item in items} if okay else set()
        _check(checks, "dataset." + key, okay, key + " must be a non-empty list of ids")
    held_out = rows["test"]
    _check(checks, "dataset.test_is_held_out",
           bool(held_out) and not (held_out & rows["train"]) and not (held_out & rows["validation"]),
           "test ids must not appear in train or validation")
    fields = value.get("fields")
    units = value.get("units")
    fields_ok = isinstance(fields, list) and bool(fields) and all(_text(field) for field in fields)
    units_ok = isinstance(units, Mapping) and fields_ok and all(
        _text(units.get(_text(field))) for field in fields)
    _check(checks, "dataset.fields", fields_ok and units_ok,
           "every field needs a unit")
    _check(checks, "dataset.dt", _number(value.get("dt")) is not None
           and float(value.get("dt")) > 0, "dt must be a positive number")


def _validate_metrics(value: Any, checks: List[Dict[str, Any]]) -> None:
    if not isinstance(value, Mapping):
        _check(checks, "metrics", False, "a simulation needs validation and test metrics")
        return
    baseline = value.get("baseline")
    baseline_ok = (isinstance(baseline, Mapping) and _text(baseline.get("name"))
                   and _number(baseline.get("value")) is not None)
    _check(checks, "metrics.baseline", baseline_ok,
           "a named, finite persistence baseline is required")
    for split in ("validation", "test"):
        row = value.get(split)
        okay = isinstance(row, Mapping) and _number(row.get("rmse")) is not None
        _check(checks, "metrics." + split, okay,
               split + " needs a finite rmse")
    horizon = value.get("horizon")
    _check(checks, "metrics.horizon", isinstance(horizon, int) and not isinstance(horizon, bool)
           and horizon > 0, "horizon must be a positive integer")


def _validate_lineage(value: Any, checks: List[Dict[str, Any]]) -> None:
    if not isinstance(value, Mapping):
        _check(checks, "lineage", False, "lineage is required")
        return
    version = value.get("version")
    parent = value.get("parent")
    version_ok = isinstance(version, int) and not isinstance(version, bool) and version > 0
    parent_ok = parent is None or (_text(parent) and _text(parent) != str(version))
    _check(checks, "lineage", version_ok and parent_ok,
           "version must be positive; parent must be null or a different id")


def _validate_execution(value: Any, source_sha: Optional[str],
                        checks: List[Dict[str, Any]]) -> None:
    if not isinstance(value, Mapping):
        _check(checks, "execution", False, "declared execution evidence is required")
        return
    _check(checks, "execution.sandbox", bool(_text(value.get("sandbox"))),
           "sandbox name is required")
    _check(checks, "execution.finite", value.get("finite") is True,
           "the declared rollout must be finite")
    _check(checks, "execution.source_sha256", _text(value.get("source_sha256")) == source_sha,
           "execution evidence must name the same source hash")


def validate(artifact_dir: Path | str) -> Dict[str, Any]:
    """Validate one artifact directory. Never executes or imports the source."""
    root = Path(artifact_dir)
    checks: List[Dict[str, Any]] = []
    receipt: Dict[str, Any] = {
        "schema": SCHEMA,
        "artifact_dir": str(root),
        "state": "refused",
        "claim": None,
        "source": None,
        "source_sha256": None,
        "artifact_sha256": None,
        "execution_state": "not_run",
        "checks": checks,
        "limitations": [
            "the candidate is never executed or imported",
            "a declared metric or execution receipt is not reproduced here",
            "a line range proves location, not the correctness of an equation",
            "held-out ids are checked for disjointness, not for leakage in the data files",
        ],
    }
    if not root.is_dir():
        _check(checks, "artifact_dir", False, "not a directory")
        return receipt
    artifact_path = root / "artifact.json"
    if not artifact_path.is_file():
        _check(checks, "artifact.json", False, "artifact.json is missing")
        return receipt
    receipt["artifact_sha256"] = _sha256(artifact_path)
    try:
        data = json.loads(artifact_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        _check(checks, "artifact.json", False, "unreadable: %s" % error)
        return receipt
    if not isinstance(data, Mapping):
        _check(checks, "artifact.json", False, "must be a JSON object")
        return receipt
    claim = _text(data.get("claim"))
    receipt["claim"] = claim or None
    _check(checks, "schema", data.get("schema") == SCHEMA,
           "schema must be %s" % SCHEMA)
    _check(checks, "claim", claim in CLAIMS, "claim must be program or simulation")
    language = _text(data.get("language"))
    _check(checks, "language", language == "python", "only python is supported")
    source = _inside(root, data.get("source"))
    if source is None:
        _check(checks, "source", False, "source must be a file inside artifact_dir")
        return receipt
    receipt["source"] = str(source)
    source_sha = _sha256(source)
    receipt["source_sha256"] = source_sha
    _check(checks, "source_sha256", bool(source_sha)
           and _text(data.get("source_sha256")) == source_sha,
           "source_sha256 must match program.py")
    try:
        text = source.read_text(encoding="utf-8")
        tree = ast.parse(text)
        source_lines = len(text.splitlines())
    except (OSError, SyntaxError) as error:
        _check(checks, "source_parse", False, "unparseable source: %s" % error)
        return receipt
    functions = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    entrypoints = data.get("entrypoints")
    rollout_name = _text(entrypoints.get("rollout")) if isinstance(entrypoints, Mapping) else ""
    fit_name = _text(entrypoints.get("fit")) if isinstance(entrypoints, Mapping) else ""
    _check(checks, "entrypoints.rollout", rollout_name in functions,
           "rollout must name a top-level function")
    _check(checks, "entrypoints.fit", not fit_name or fit_name in functions,
           "fit, when named, must name a top-level function")
    assumptions = data.get("assumptions")
    assumptions_ok = (isinstance(assumptions, list) and bool(assumptions)
                      and all(_text(item) for item in assumptions))
    if claim == "simulation":
        _check(checks, "assumptions", assumptions_ok,
               "a simulation needs at least one assumption")
        parameter_names = _validate_parameters(data.get("parameters"), checks)
        _validate_equations(data.get("equations"), source_lines, parameter_names, checks)
        _validate_dataset(data.get("dataset"), checks)
        _validate_metrics(data.get("metrics"), checks)
        _validate_lineage(data.get("lineage"), checks)
        _validate_execution(data.get("execution"), source_sha, checks)
        receipt["execution_state"] = "declared"
    else:
        if assumptions is not None:
            _check(checks, "assumptions", assumptions_ok,
                   "when present, assumptions must be non-empty strings")
        if data.get("equations") is not None:
            _validate_equations(data.get("equations"), source_lines,
                                set(), checks)
        if data.get("parameters") is not None:
            _validate_parameters(data.get("parameters"), checks)
    receipt["state"] = "ready" if all(row["ok"] for row in checks) else "refused"
    return receipt


def write(artifact_dir: Path | str, receipt: Optional[Mapping[str, Any]] = None) -> Path:
    root = Path(artifact_dir)
    payload = dict(receipt) if isinstance(receipt, Mapping) else validate(root)
    path = root / "program_receipt.json"
    temp = root / ".program_receipt.json.tmp"
    temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    temp.replace(path)
    return path


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a program/simulation artifact without executing it.")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("validate", help="validate an artifact directory")
    check.add_argument("artifact", help="directory containing artifact.json")
    check.add_argument("--write", action="store_true", help="write program_receipt.json")
    check.add_argument("--require-ready", action="store_true",
                       help="exit 2 unless every check passes")
    args = parser.parse_args(argv)
    root = Path(args.artifact)
    if not root.is_dir():
        print("program_artifact: not a directory: %s" % root, file=sys.stderr)
        return 1
    try:
        receipt = validate(root)
    except OSError as error:
        print("program_artifact: %s" % error, file=sys.stderr)
        return 1
    out: Dict[str, Any] = {"receipt": receipt}
    if args.write:
        try:
            out["written"] = str(write(root, receipt))
        except OSError as error:
            print("program_artifact: cannot write receipt: %s" % error,
                  file=sys.stderr)
            return 1
    print(json.dumps(out, indent=2, sort_keys=True))
    if args.require_ready and receipt.get("state") != "ready":
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through the CLI
    raise SystemExit(main())
