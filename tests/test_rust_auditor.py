#!/usr/bin/env python3
"""Rust auditor tests: real fixture, unavailable path, present-tool path, error path."""

from __future__ import annotations

import shutil
from pathlib import Path

from adverge.security import rust_auditor


def test_rust_auditor_missing_target():
    result = rust_auditor.audit("/definitely/not/a/rust/project")
    assert result["status"] == "error"
    assert "does not exist" in result["reason"]


def test_rust_auditor_unavailable_without_tools(monkeypatch):
    monkeypatch.setattr(
        rust_auditor, "_which_tools",
        lambda: {"cargo-audit": None, "cargo-deny": None},
    )
    result = rust_auditor.audit("tests/fixtures/rust_smoke")
    assert result["status"] == "unavailable"
    assert result["available"] is False
    assert result["code"] == "toolchain-absent"
    # The reason names exactly what is missing, and the surface names the
    # operator path instead of leaving the caller with a dead end.
    assert result["missing"] == ["cargo-audit", "cargo-deny"]
    assert "cargo-audit" in result["reason"] and "cargo-deny" in result["reason"]
    assert "cargo install" in result["operator_path"]
    assert result["doc"].endswith("#enabling-the-rust-audit")
    assert result["status"] != "ok"


def test_rust_auditor_runs_a_present_tool(monkeypatch, tmp_path):
    """The available path: a tool on PATH is executed and its JSON is parsed."""
    fake = tmp_path / "cargo-audit"
    fake.write_text(
        "#!/bin/sh\nprintf '%s' '{\"vulnerabilities\": {\"list\": []}}'\n",
        encoding="utf-8",
    )
    fake.chmod(0o755)
    monkeypatch.setattr(
        rust_auditor, "_which_tools",
        lambda: {"cargo-audit": str(fake), "cargo-deny": None},
    )
    target = tmp_path / "proj"
    target.mkdir()
    (target / "Cargo.lock").write_text("# fake lock\n", encoding="utf-8")

    result = rust_auditor.audit(str(target))

    assert result["status"] == "ok", result
    assert result["available"] is True
    assert result["tools"] == ["cargo-audit"]
    assert result["reports"][0]["vulnerabilities"] == 0


def test_rust_auditor_smoke_fixture():
    fixture = Path("tests/fixtures/rust_smoke")
    assert (fixture / "Cargo.toml").is_file()
    assert (fixture / "Cargo.lock").is_file()
    result = rust_auditor.audit(str(fixture))
    if shutil.which("cargo-audit") or shutil.which("cargo-deny"):
        assert result["status"] in {"ok", "vuln-found", "error"}, result
        assert result["available"] is True
    else:
        assert result["status"] == "unavailable"
        assert result["code"] == "toolchain-absent"
