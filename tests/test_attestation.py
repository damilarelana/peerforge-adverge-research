"""Row 8: only an operator-verifiable statement is attested; none is invented."""
from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.integrity import attestation  # noqa: E402

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # noqa: E402
    Ed25519PrivateKey,
)


def _signed(private, **overrides):
    statement = {
        "provider": "example-tee",
        "model_digest": "sha256:" + "a" * 64,
        "tee_measurement": "mrenclave:1234",
        "issued_at": time.time(),
        "nonce": "nonce-1",
    }
    statement.update(overrides)
    body = {key: statement[key] for key in attestation.FIELDS
            if key != "signature"}
    signature = private.sign(json.dumps(body, sort_keys=True,
                                        separators=(",", ":")).encode())
    statement["signature"] = base64.b64encode(signature).decode()
    pem = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return statement, pem


def test_a_verified_statement_is_attested_and_bound():
    private = Ed25519PrivateKey.generate()
    statement, pem = _signed(private)
    result = attestation.verify_statement(
        statement, pem, expected_model_digest=statement["model_digest"],
        expected_measurement=statement["tee_measurement"])
    assert result["ok"] is True and result["verdict"] == "attested"


def test_missing_self_signed_or_tampered_input_never_passes():
    private = Ed25519PrivateKey.generate()
    statement, pem = _signed(private)
    assert attestation.verify_statement(None, pem)["reason"] == "no_attestation"
    assert attestation.verify_statement(statement, None)["reason"] == "no_operator_key"
    tampered = dict(statement, model_digest="sha256:" + "b" * 64)
    assert attestation.verify_statement(tampered, pem)["verdict"] == "unverified"
    wrong = attestation.verify_statement(
        statement, pem, expected_model_digest="sha256:" + "c" * 64)
    assert wrong["verdict"] == "mismatch"


def test_stale_statements_are_refused():
    private = Ed25519PrivateKey.generate()
    statement, pem = _signed(private, issued_at=time.time() - 4000)
    assert attestation.verify_statement(statement, pem)["reason"] == "expired"
