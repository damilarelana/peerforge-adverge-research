"""Security closure tests for secrets, NVD chain, Rust audit, REP, redteam."""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from adverge.security import rep_binding, rust_auditor, secrets_template
from adverge.security.nvd_client import fetch, verify_chain
from adverge.security.redteam import run


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_render_strict_success(tmp_path, monkeypatch):
    monkeypatch.setenv("CLOSURE_APP_NAME", "peerforge")
    monkeypatch.setenv("CLOSURE_PORT", "8593")
    template = _write(tmp_path / "app.conf.tmpl", "name=${CLOSURE_APP_NAME}\nport=$CLOSURE_PORT\n")
    out = str(tmp_path / "app.conf")
    audit = str(tmp_path / "audit.jsonl")
    result = secrets_template.render(template, out, strict=True, audit_path=audit)
    assert result["written"] is True
    body = open(out, encoding="utf-8").read()
    assert "peerforge" in body and "8593" in body
    assert "${" not in body


def test_render_strict_missing_var_names_var_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("CLOSURE_DEFINITELY_MISSING_VAR", raising=False)
    template = _write(tmp_path / "m.tmpl", "key=${CLOSURE_DEFINITELY_MISSING_VAR}\n")
    out = str(tmp_path / "m.out")
    result = secrets_template.render(template, out, strict=True, audit_path=str(tmp_path / "a.jsonl"))
    assert result["written"] is False
    assert "CLOSURE_DEFINITELY_MISSING_VAR" in result["error"]
    assert not (tmp_path / "m.out").exists()


def test_render_nonstrict_leaves_placeholder(tmp_path, monkeypatch):
    monkeypatch.delenv("CLOSURE_OPTIONAL_VAR", raising=False)
    template = _write(tmp_path / "n.tmpl", "key=${CLOSURE_OPTIONAL_VAR}\n")
    result = secrets_template.render(template, str(tmp_path / "n.out"), strict=False, audit_path=str(tmp_path / "a.jsonl"))
    assert result["written"] is True
    assert "${CLOSURE_OPTIONAL_VAR}" in open(str(tmp_path / "n.out"), encoding="utf-8").read()


def test_render_malformed_and_empty_and_missing(tmp_path):
    bad = _write(tmp_path / "bad.tmpl", "key=${UNCLOSED\n")
    result = secrets_template.render(bad, str(tmp_path / "bad.out"), audit_path=str(tmp_path / "a.jsonl"))
    assert result["written"] is False and "malformed" in result["error"]
    assert not (tmp_path / "bad.out").exists()
    empty = _write(tmp_path / "empty.tmpl", "")
    result = secrets_template.render(empty, str(tmp_path / "empty.out"), audit_path=str(tmp_path / "a.jsonl"))
    assert result["written"] is True
    assert open(str(tmp_path / "empty.out"), encoding="utf-8").read() == ""
    result = secrets_template.render(str(tmp_path / "nope.tmpl"), str(tmp_path / "x.out"), audit_path=str(tmp_path / "a.jsonl"))
    assert result["written"] is False and "does not exist" in result["error"]


def test_scan_detects_key_and_prefix_and_clean_text():
    key_hit = secrets_template.scan_for_secrets("-----BEGIN RSA PRIVATE KEY-----\nAAA\n")
    assert key_hit["found"] is True
    assert any(f["kind"] == "private-key-block" for f in key_hit["findings"])
    prefix_hit = secrets_template.scan_for_secrets("deploy with ghp_AAAAAAAAAAAAAAAAAAAA now")
    assert prefix_hit["found"] is True
    clean = secrets_template.scan_for_secrets("hello world, port 8080, nothing secret here")
    assert clean == {"found": False, "findings": []}
    blob = "ghp_AAAAAAAAAAAAAAAAAAAA"
    for finding in prefix_hit["findings"]:
        assert blob not in json.dumps(finding)


def test_render_refuses_secret_output_and_audit_has_names_not_values(tmp_path, monkeypatch):
    monkeypatch.setenv("CLOSURE_LEAK_VAR", "ghp_AAAAAAAAAAAAAAAAAAAA")
    template = _write(tmp_path / "s.tmpl", "token=${CLOSURE_LEAK_VAR}\n")
    out = str(tmp_path / "s.out")
    audit = str(tmp_path / "audit.jsonl")
    result = secrets_template.render(template, out, audit_path=audit)
    assert result["written"] is False
    assert not (tmp_path / "s.out").exists()
    monkeypatch.setenv("CLOSURE_PLAIN_VAR", "plainvalue123")
    template2 = _write(tmp_path / "p.tmpl", "v=${CLOSURE_PLAIN_VAR}\n")
    secrets_template.render(template2, str(tmp_path / "p.out"), audit_path=audit)
    lines = open(audit, encoding="utf-8").read().splitlines()
    assert lines
    assert any("CLOSURE_PLAIN_VAR" in line for line in lines)
    assert not any("plainvalue123" in line for line in lines)


class _Handler(BaseHTTPRequestHandler):
    payload = b'{"cve": "fake-feed-bytes"}'

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)

    def log_message(self, *args):
        pass


def test_nvd_fetch_ok_chains_and_tamper_detected(tmp_path):
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = "http://127.0.0.1:%d/nvdcve.json" % server.server_address[1]
        cache = str(tmp_path / "feed.json")
        chain = str(tmp_path / "chain.jsonl")
        first = fetch(url, cache, chain, timeout=10)
        assert first["status"] == "ok"
        assert first["sha256"] == hashlib.sha256(_Handler.payload).hexdigest()
        second = fetch(url, cache, chain, timeout=10)
        assert second["status"] == "ok" and second["chain_seq"] == 2
        assert verify_chain(chain)["ok"] is True
        with open(chain, "a", encoding="utf-8") as handle:
            handle.write('{"seq": 3, "forged": true}\n')
        tampered = verify_chain(chain)
        assert tampered["ok"] is False
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_nvd_offline_cached_or_failed_and_corrupt_chain(tmp_path):
    cache = _write(tmp_path / "old.json", "{}")
    chain = str(tmp_path / "chain.jsonl")
    cached = fetch("http://127.0.0.1:1/unreachable", cache, chain, timeout=2)
    assert cached["status"] == "cached"
    failed = fetch("http://127.0.0.1:1/unreachable", str(tmp_path / "nocache.json"), chain, timeout=2)
    assert failed["status"] == "failed" and failed["reason"]
    assert verify_chain(str(tmp_path / "absent.jsonl"))["ok"] is False
    corrupt = _write(tmp_path / "corrupt.jsonl", "not json at all\n")
    result = verify_chain(corrupt)
    assert result["ok"] is False and "corrupt" in result["error"]


def test_rust_auditor_missing_dir_and_unavailable_or_real(tmp_path):
    missing = rust_auditor.audit(str(tmp_path / "nope"))
    assert missing["status"] == "error"
    target = tmp_path / "proj"
    target.mkdir()
    (target / "Cargo.lock").write_text("# fake lock\n", encoding="utf-8")
    result = rust_auditor.audit(str(target))
    assert result["status"] in ("ok", "vuln-found", "error", "unavailable")
    if result["status"] == "unavailable":
        # The absent-toolchain verdict names the tools, not a dead "deferred".
        assert result["code"] == "toolchain-absent"
        assert result["missing"] == ["cargo-audit", "cargo-deny"]
        assert result["operator_path"]
    else:
        assert result["reports"]


def test_rep_bind_verify_and_tamper(tmp_path):
    artifact = tmp_path / "release.bin"
    artifact.write_bytes(b"release-bytes-v1")
    digest = hashlib.sha256(b"release-bytes-v1").hexdigest()
    passport = str(tmp_path / "rep.json")
    bound = rep_binding.bind({str(artifact): digest}, passport)
    assert bound["bound"] is True
    stored = json.loads(open(passport, encoding="utf-8").read())
    assert stored["sigstore_status"]["sigstore"] in ("unavailable", "not-signed")
    assert rep_binding.verify(passport)["ok"] is True
    artifact.write_bytes(b"tampered-bytes")
    tampered = rep_binding.verify(passport)
    assert tampered["ok"] is False and tampered["mismatches"]


def test_rep_bind_missing_artifact_and_corrupt_passport(tmp_path):
    bound = rep_binding.bind({str(tmp_path / "ghost.bin"): "0" * 64}, str(tmp_path / "r.json"))
    assert bound["bound"] is False
    corrupt = _write(tmp_path / "bad.json", "{oops")
    result = rep_binding.verify(corrupt)
    assert result["ok"] is False and "corrupt" in result["error"]
    assert rep_binding.verify(str(tmp_path / "absent.json"))["ok"] is False


def test_redteam_all_pass_and_report(tmp_path):
    report = str(tmp_path / "redteam_report.json")
    summary = run(report_path=report)
    assert summary["failed"] == 0
    assert summary["written"] is True
    on_disk = json.loads(open(report, encoding="utf-8").read())
    assert on_disk["failed"] == 0
    assert all(case["result"] == "PASS" for case in on_disk["cases"])
    names = [case["name"] for case in on_disk["cases"]]
    assert any(n.startswith("secret-probe") for n in names)
    assert any(n.startswith("traversal-key") for n in names)
    assert any(n.startswith("unicode") for n in names)
