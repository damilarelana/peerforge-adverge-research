#!/usr/bin/env python3
"""Honest availability surfaces: engine install, secrets template, binary integrity.

The four capabilities the audit called "permanently deferred" must now tell a
caller the truth: a structured ``unavailable`` that names the missing input and
the operator path when the input/tool is absent, and ``ok``/``mismatch``/
``refused`` when it is present. These tests exercise the available paths with
temp files and fake baselines — no network and no external tool.

Absolute path: tests/security/test_honest_unavailable.py
"""

from __future__ import annotations

import hashlib

from adverge.security import runtime_integrity, rust_auditor
from adverge.security.supply_chain import apply_secrets_template


# --------------------------------------------------------------------------- #
# binary integrity — unavailable, ok and mismatch are all reachable
# --------------------------------------------------------------------------- #

def _write_binary(tmp_path, payload=b"engine-bytes-v1"):
    binary = tmp_path / "engine.bin"
    binary.write_bytes(payload)
    return binary


def test_binary_integrity_unavailable_without_a_baseline(tmp_path):
    binary = _write_binary(tmp_path)
    result = runtime_integrity._check_binary_integrity(str(binary))

    assert result["status"] == "unavailable"
    assert result["available"] is False
    assert "baseline" in result["reason"] or "allowlist" in result["reason"]
    assert result["missing"] == ["binary baseline/allowlist"]
    assert "build_baseline" in result["operator_path"]
    assert result["doc"].endswith("#enabling-binary-integrity")
    assert result["status"] != "ok"


def test_binary_integrity_ok_then_mismatch_with_an_allowlist(tmp_path):
    binary = _write_binary(tmp_path)
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()

    matched = runtime_integrity._check_binary_integrity(
        str(binary), allowlist={str(binary): digest}
    )
    assert matched["status"] == "ok", matched
    assert matched["actual"] == digest

    binary.write_bytes(b"tampered-bytes")
    changed = runtime_integrity._check_binary_integrity(
        str(binary), allowlist={str(binary): digest}
    )
    assert changed["status"] == "mismatch"
    assert changed["expected"] == digest
    assert changed["actual"] != digest


def test_binary_integrity_reads_a_published_baseline_file(tmp_path):
    binary = _write_binary(tmp_path)
    baseline = tmp_path / "binary-baseline.json"
    built = runtime_integrity.build_baseline([str(binary)], str(baseline))
    assert built["written"] is True

    result = runtime_integrity._check_binary_integrity(
        str(binary), baseline_path=str(baseline)
    )
    assert result["status"] == "ok"


def test_binary_integrity_baseline_env_pointer(tmp_path, monkeypatch):
    binary = _write_binary(tmp_path)
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"%s": "%s"}\n' % (str(binary), digest), encoding="utf-8")
    monkeypatch.setenv(runtime_integrity.BINARY_BASELINE_ENV, str(baseline))

    assert runtime_integrity._check_binary_integrity(str(binary))["status"] == "ok"


def test_binary_integrity_corrupt_baseline_is_unavailable(tmp_path):
    binary = _write_binary(tmp_path)
    baseline = tmp_path / "broken.json"
    baseline.write_text("not json at all\n", encoding="utf-8")

    result = runtime_integrity._check_binary_integrity(
        str(binary), baseline_path=str(baseline)
    )
    assert result["status"] == "unavailable"
    assert "not usable" in result["reason"]


def test_binary_integrity_missing_entry_and_missing_binary(tmp_path):
    binary = _write_binary(tmp_path)
    no_entry = runtime_integrity._check_binary_integrity(
        str(binary), allowlist={"/some/other.bin": "0" * 64}
    )
    assert no_entry["status"] == "unavailable"
    assert "no entry" in no_entry["reason"]

    ghost = tmp_path / "ghost.bin"
    missing = runtime_integrity._check_binary_integrity(
        str(ghost), allowlist={str(ghost): "0" * 64}
    )
    assert missing["status"] == "unavailable"
    assert "does not exist" in missing["reason"]


# --------------------------------------------------------------------------- #
# secrets template — unavailable inputs, rendered output, refusal
# --------------------------------------------------------------------------- #

def test_secrets_template_unavailable_names_the_inputs():
    result = apply_secrets_template()

    assert result["status"] == "unavailable"
    assert result["available"] is False
    assert result["written"] is False
    assert result["missing"] == ["template_path", "out_path"]
    assert result["required_inputs"]
    assert "template_path" in result["operator_path"]
    assert result["doc"].endswith("#enabling-the-secrets-template")


def test_secrets_template_renders_from_supplied_values(tmp_path):
    template = tmp_path / "app.conf.tmpl"
    template.write_text("name=${APP_NAME}\nport=${PORT}\n", encoding="utf-8")
    out = tmp_path / "app.conf"
    audit = tmp_path / "audit.jsonl"

    import os

    before = dict(os.environ)

    result = apply_secrets_template(
        str(template),
        str(out),
        values={"APP_NAME": "peerforge", "PORT": "8593"},
        audit_path=str(audit),
    )

    assert result["status"] == "ok", result
    assert result["available"] is True
    assert result["written"] is True
    assert out.read_text(encoding="utf-8") == "name=peerforge\nport=8593\n"
    assert result["vars"] == ["APP_NAME", "PORT"]
    # Values are used for the render only and are not left in the environment.
    # Compare against the state before the call: `PORT` is a name other suites set
    # too, and this test's claim is about what *this call* added, not about what the
    # process already held.
    assert "APP_NAME" not in os.environ and os.environ.get("PORT") == before.get("PORT")


def test_secrets_template_renders_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("CLOSURE_SERVICE_NAME", "adverge")
    template = tmp_path / "svc.tmpl"
    template.write_text("service=${CLOSURE_SERVICE_NAME}\n", encoding="utf-8")
    out = tmp_path / "svc.conf"

    result = apply_secrets_template(
        str(template), str(out), audit_path=str(tmp_path / "audit.jsonl")
    )

    assert result["status"] == "ok", result
    assert out.read_text(encoding="utf-8") == "service=adverge\n"


def test_secrets_template_missing_variable_is_unavailable(tmp_path):
    template = tmp_path / "missing.tmpl"
    template.write_text("key=${DEFINITELY_ABSENT_VALUE}\n", encoding="utf-8")

    result = apply_secrets_template(
        str(template),
        str(tmp_path / "out.conf"),
        audit_path=str(tmp_path / "audit.jsonl"),
    )

    assert result["status"] == "unavailable"
    assert "DEFINITELY_ABSENT_VALUE" in result["reason"]
    assert result["missing"] == [
        "environment variable or values entry: DEFINITELY_ABSENT_VALUE"
    ]


def test_secrets_template_refuses_secret_material(tmp_path):
    template = tmp_path / "leak.tmpl"
    template.write_text("token=${LEAKED_TOKEN}\n", encoding="utf-8")

    result = apply_secrets_template(
        str(template),
        str(tmp_path / "out.conf"),
        values={"LEAKED_TOKEN": "ghp_abcdefghijk"},
        audit_path=str(tmp_path / "audit.jsonl"),
    )

    assert result["status"] == "refused"
    assert "secret-like material" in result["reason"]


# --------------------------------------------------------------------------- #
# rust audit — the available path already lives in test_rust_auditor.py
# --------------------------------------------------------------------------- #

def test_rust_auditor_unavailable_is_not_a_permanent_deferred(tmp_path):
    target = tmp_path / "crate"
    target.mkdir()
    (target / "Cargo.lock").write_text("# fake\n", encoding="utf-8")

    original = rust_auditor._which_tools
    try:
        rust_auditor._which_tools = lambda: {"cargo-audit": None, "cargo-deny": None}
        result = rust_auditor.audit(str(target))
    finally:
        rust_auditor._which_tools = original

    assert result["status"] == "unavailable"
    assert result["status"] not in ("deferred", "ok")
    assert result["code"] == "toolchain-absent"
    assert result["missing"] == ["cargo-audit", "cargo-deny"]
    assert "cargo install" in result["operator_path"]
    assert result["doc"].endswith("#enabling-the-rust-audit")
