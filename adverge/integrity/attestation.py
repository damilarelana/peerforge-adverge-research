"""Provider attestation intake: verify an operator-supplied statement.

A self-issued statement proves nothing, so this module never creates one. It
accepts a statement, verifies an Ed25519 signature with a key the operator
supplies, and binds the named model digest and TEE measurement. Missing input is
``unavailable``; a bad signature is ``unverified``; a digest/measurement mismatch
is ``mismatch``. No output-only fingerprint is treated as identity.
"""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

FIELDS = ("provider", "model_digest", "tee_measurement", "issued_at",
          "nonce", "signature")


def _payload(statement: Mapping[str, Any]) -> bytes:
    body = {key: statement.get(key) for key in FIELDS if key != "signature"}
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_statement(statement: Optional[Mapping[str, Any]],
                     public_key_pem: Optional[str], *,
                     expected_model_digest: str = "",
                     expected_measurement: str = "",
                     now: Optional[float] = None,
                     max_age_seconds: int = 3600) -> Dict[str, Any]:
    if not statement or not isinstance(statement, Mapping):
        return {"ok": False, "verdict": "unavailable", "reason": "no_attestation"}
    if not public_key_pem:
        return {"ok": False, "verdict": "unavailable",
                "reason": "no_operator_key"}
    missing = [field for field in FIELDS if not str(statement.get(field) or "").strip()]
    if missing:
        return {"ok": False, "verdict": "unverified",
                "reason": "missing_fields", "fields": missing}
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
        if not isinstance(key, Ed25519PublicKey):
            return {"ok": False, "verdict": "unverified",
                    "reason": "not_ed25519"}
        signature = base64.b64decode(str(statement["signature"]), validate=True)
        key.verify(signature, _payload(statement))
    except InvalidSignature:
        return {"ok": False, "verdict": "unverified", "reason": "bad_signature"}
    except Exception:  # noqa: BLE001 - malformed key/signature is unverified
        return {"ok": False, "verdict": "unverified",
                "reason": "malformed_attestation"}
    if expected_model_digest and str(statement["model_digest"]) != expected_model_digest:
        return {"ok": False, "verdict": "mismatch",
                "reason": "model_digest_mismatch"}
    if expected_measurement and str(statement["tee_measurement"]) != expected_measurement:
        return {"ok": False, "verdict": "mismatch",
                "reason": "measurement_mismatch"}
    try:
        issued = float(statement["issued_at"])
    except (TypeError, ValueError):
        return {"ok": False, "verdict": "unverified",
                "reason": "bad_issued_at"}
    clock = time.time() if now is None else float(now)
    if issued > clock + 60:
        return {"ok": False, "verdict": "unverified", "reason": "issued_in_future"}
    if clock - issued > max_age_seconds:
        return {"ok": False, "verdict": "unverified", "reason": "expired"}
    return {"ok": True, "verdict": "attested", "reason": "",
            "provider": str(statement["provider"]),
            "model_digest": str(statement["model_digest"]),
            "tee_measurement": str(statement["tee_measurement"]),
            "issued_at": issued, "nonce": str(statement["nonce"])}


def record(path: Path | str, verdict: Mapping[str, Any]) -> None:
    """Append the verifier's verdict beside the pool; never edits the statement."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"verdict": dict(verdict),
                                 "recorded_at": time.time()}, sort_keys=True) + "\n")
