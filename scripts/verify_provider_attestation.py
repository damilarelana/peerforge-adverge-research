#!/usr/bin/env python3
"""Verify an operator-supplied provider attestation statement (row 8).

This command never creates a statement. It verifies an Ed25519 signature and
binds the named model digest / TEE measurement; without a provider statement and
its operator key it exits unavailable. The verdict is printed as JSON and can be
appended to the attestation record with ``--record``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from adverge.integrity import attestation  # noqa: E402


def _load(path: str, what: str):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        return None, "cannot read %s: %s" % (what, exc)
    if what == "statement":
        try:
            value = json.loads(text)
        except ValueError as exc:
            return None, "statement is not JSON: %s" % exc
        if not isinstance(value, dict):
            return None, "statement must be a JSON object"
        return value, ""
    return text, ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--statement", required=True,
                        help="provider statement JSON (provider-signed)")
    parser.add_argument("--public-key", required=True,
                        help="operator Ed25519 public key PEM")
    parser.add_argument("--model-digest", default="",
                        help="expected model digest to bind")
    parser.add_argument("--measurement", default="",
                        help="expected TEE measurement to bind")
    parser.add_argument("--max-age", type=int, default=3600)
    parser.add_argument("--record", default="",
                        help="optional append-only verdict record path")
    args = parser.parse_args(argv)

    statement, error = _load(args.statement, "statement")
    if error:
        print(json.dumps({"ok": False, "verdict": "unavailable",
                          "reason": error}, sort_keys=True))
        return 2
    pem, error = _load(args.public_key, "public key")
    if error:
        print(json.dumps({"ok": False, "verdict": "unavailable",
                          "reason": error}, sort_keys=True))
        return 2
    verdict = attestation.verify_statement(
        statement, pem, expected_model_digest=args.model_digest,
        expected_measurement=args.measurement,
        max_age_seconds=args.max_age)
    if args.record and verdict.get("verdict"):
        attestation.record(args.record, verdict)
    print(json.dumps(verdict, sort_keys=True))
    return 0 if verdict.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
