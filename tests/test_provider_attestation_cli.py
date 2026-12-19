import base64
import json
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import verify_provider_attestation as cli


def _signed(tmp_path: Path):
    private = Ed25519PrivateKey.generate()
    statement = {
        "provider": "example-tee",
        "model_digest": "sha256:" + "a" * 64,
        "tee_measurement": "mrenclave:1234",
        "issued_at": time.time(),
        "nonce": "nonce-cli",
    }
    body = {key: statement[key] for key in ("provider", "model_digest",
            "tee_measurement", "issued_at", "nonce")}
    statement["signature"] = base64.b64encode(private.sign(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode())).decode()
    pem = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    sp = tmp_path / "statement.json"
    kp = tmp_path / "key.pem"
    sp.write_text(json.dumps(statement), encoding="utf-8")
    kp.write_text(pem, encoding="utf-8")
    return sp, kp, statement


def test_cli_verifies_and_records_a_provider_statement(tmp_path, capsys):
    sp, kp, statement = _signed(tmp_path)
    record = tmp_path / "record.jsonl"
    code = cli.main(["--statement", str(sp), "--public-key", str(kp),
                     "--model-digest", statement["model_digest"],
                     "--measurement", statement["tee_measurement"],
                     "--record", str(record)])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "attested"
    assert json.loads(record.read_text(encoding="utf-8").splitlines()[0])["verdict"]["ok"]


def test_cli_refuses_a_missing_statement(tmp_path):
    kp = tmp_path / "key.pem"
    kp.write_text("not-a-key", encoding="utf-8")
    code = cli.main(["--statement", str(tmp_path / "missing.json"),
                     "--public-key", str(kp)])
    assert code == 2
