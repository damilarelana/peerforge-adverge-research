"""Rust audit adapter over cargo-audit / cargo-deny (honest availability).

Absolute path:
    /opt/peerforge

:func:`audit` inspects a Rust project directory. When ``cargo-audit``
or ``cargo-deny`` is found on ``PATH`` it runs the available tool with
a bounded timeout and parses the output. When neither tool is
installed it returns ``status: "unavailable"`` naming exactly what is
missing (``missing: ["cargo-audit", "cargo-deny"]``), the operator path
that installs a tool, and the document that points at this runbook —
never a fabricated ``ok`` and never a permanent ``deferred``.

Edge cases handled: missing target directory, target that is not a
directory, missing ``Cargo.lock`` (reported, not hidden), tool
timeouts, non-zero exits with unparsable output (explicit ``error``
with an excerpt), and non-JSON output (returned as a raw excerpt with
a ``parsed: False`` flag).

Hardware envelope: at most one tool subprocess at a time with a fixed
timeout; bounded output capture (1 MiB); no agent spawning (0 agents).
This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess

AUDIT_TIMEOUT_SECONDS = 120
MAX_OUTPUT_BYTES = 1024 * 1024
TOOLCHAIN_ABSENT = "toolchain-absent"
AUDIT_OWNER = "security-owner:rust-audit"
AUDIT_DOC = "docs/USER-RUNBOOK.md#enabling-the-rust-audit"
AUDIT_OPERATOR_PATH = (
    "install a tool this adapter runs: `cargo install cargo-audit --locked` "
    "(or `cargo install cargo-deny --locked`), confirm it is on PATH; no "
    "tool is bundled and nothing is fetched over the network"
)
AUDIT_MISSING_TOOLS = ("cargo-audit", "cargo-deny")


def _which_tools() -> dict:
    return {"cargo-audit": shutil.which("cargo-audit"), "cargo-deny": shutil.which("cargo-deny")}


def _run_tool(executable: str, args: list[str], target: str) -> dict:
    try:
        completed = subprocess.run(
            [executable] + args,
            cwd=target,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=AUDIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as exc:
        return {"ran": False, "error": "tool vanished from PATH: %s" % exc}
    except subprocess.TimeoutExpired:
        return {"ran": False, "error": "tool timed out after %d seconds" % AUDIT_TIMEOUT_SECONDS}
    except OSError as exc:
        return {"ran": False, "error": "cannot execute tool: %s" % exc}
    raw = completed.stdout or b""
    if len(raw) > MAX_OUTPUT_BYTES:
        raw = raw[:MAX_OUTPUT_BYTES]
    try:
        text = raw.decode("utf-8", errors="replace")
    except (ValueError, UnicodeDecodeError) as exc:
        return {"ran": True, "exit": completed.returncode, "parsed": False, "error": "undecodable output: %s" % exc}
    parsed = None
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        parsed = None
    return {"ran": True, "exit": completed.returncode, "parsed": parsed is not None, "data": parsed if parsed is not None else text[:4000]}


def _summarise_cargo_audit(result: dict) -> dict:
    if not result.get("ran"):
        return {"status": "error", "tool": "cargo-audit", "reason": result.get("error", "tool did not run")}
    if result.get("parsed") and isinstance(result.get("data"), dict):
        data = result["data"]
        vulnerabilities = data.get("vulnerabilities", {})
        found = 0
        if isinstance(vulnerabilities, dict) and isinstance(vulnerabilities.get("list"), list):
            found = len(vulnerabilities["list"])
        elif isinstance(vulnerabilities, list):
            found = len(vulnerabilities)
        if result.get("exit", 0) == 0 and found == 0:
            return {"status": "ok", "tool": "cargo-audit", "vulnerabilities": 0}
        return {"status": "vuln-found" if found else "error", "tool": "cargo-audit", "vulnerabilities": found, "detail": data if found == 0 else {"count": found}}
    if result.get("exit", 0) == 0:
        return {"status": "ok", "tool": "cargo-audit", "note": "exit 0 with non-JSON output", "excerpt": str(result.get("data", ""))[:2000]}
    return {"status": "error", "tool": "cargo-audit", "reason": "non-zero exit with unparsable output", "exit": result.get("exit"), "excerpt": str(result.get("data", ""))[:2000]}


def _summarise_cargo_deny(result: dict) -> dict:
    if not result.get("ran"):
        return {"status": "error", "tool": "cargo-deny", "reason": result.get("error", "tool did not run")}
    text = result.get("data") if isinstance(result.get("data"), str) else json.dumps(result.get("data"))[:4000]
    if result.get("exit", 0) == 0:
        return {"status": "ok", "tool": "cargo-deny", "note": "exit 0", "excerpt": str(text)[:2000]}
    lowered = str(text).lower()
    if "error" in lowered or "banned" in lowered or "denied" in lowered or "vulnerab" in lowered:
        return {"status": "vuln-found", "tool": "cargo-deny", "exit": result.get("exit"), "excerpt": str(text)[:2000]}
    return {"status": "error", "tool": "cargo-deny", "reason": "non-zero exit with unparsable output", "exit": result.get("exit"), "excerpt": str(text)[:2000]}


def audit(target: str) -> dict:
    """Audit a Rust project directory; honest availability when tools absent.

    Returns a dict with ``status`` in ``{"ok", "vuln-found", "error",
    "unavailable"}``. ``unavailable`` always names the missing tools in
    ``missing``, explains them in ``reason`` and carries the operator
    path and document pointer; it never fabricates ``ok``. Missing
    directories and non-zero exits with unparsable output are explicit
    ``error`` records.
    """
    if not isinstance(target, str) or not target:
        return {"status": "error", "target": target, "reason": "target must be a non-empty string"}
    if not os.path.lexists(target):
        return {"status": "error", "target": target, "reason": "target directory does not exist"}
    if not os.path.isdir(target) or os.path.islink(target):
        return {"status": "error", "target": target, "reason": "target is not a directory"}
    tools = _which_tools()
    available = [name for name, path in tools.items() if path]
    lock_present = os.path.exists(os.path.join(target, "Cargo.lock"))
    if not available:
        return {
            "status": "unavailable",
            "available": False,
            "code": TOOLCHAIN_ABSENT,
            "reason": "cargo-audit and cargo-deny are not installed (neither was found on PATH)",
            "missing": list(AUDIT_MISSING_TOOLS),
            "target": os.path.abspath(target),
            "detail": "nothing was checked",
            "cargo_lock_present": lock_present,
            "operator_path": AUDIT_OPERATOR_PATH,
            "owner": AUDIT_OWNER,
            "doc": AUDIT_DOC,
        }
    reports: list[dict] = []
    if tools["cargo-audit"]:
        reports.append(_summarise_cargo_audit(_run_tool(tools["cargo-audit"], ["audit", "--format", "json"], target)))
    if tools["cargo-deny"]:
        reports.append(_summarise_cargo_deny(_run_tool(tools["cargo-deny"], ["--format", "human", "check"], target)))
    worst = "ok"
    for report in reports:
        if report.get("status") == "vuln-found":
            worst = "vuln-found"
            break
        if report.get("status") == "error":
            worst = "error"
    return {
        "status": worst,
        "available": True,
        "target": os.path.abspath(target),
        "cargo_lock_present": lock_present,
        "tools": available,
        "reports": reports,
        "owner": AUDIT_OWNER,
        "doc": AUDIT_DOC,
    }


RUST_TARGETS = (
    "native-gui/src-tauri",   # the parity core: no dependencies, builds offline
    "native-gui/window",      # the Tauri window: crates.io + system WebKit
)


def audit_all(root: str = ".") -> list[dict]:
    """Audit every Rust crate the package can contain, and report both.

    A crate that is not in this checkout is reported ``absent`` rather than
    skipped: the two crates have different supply chains, so a clean report for
    one says nothing about the other. ``audit()`` keeps its own contract — this
    only chooses the targets, which is the part that used to point at a
    directory (`adverge-rs/`) that does not exist.
    """
    reports: list[dict] = []
    for relative in RUST_TARGETS:
        target = os.path.join(root, relative)
        if not os.path.isdir(target):
            reports.append({"status": "absent", "target": relative})
            continue
        reports.append(audit(target))
    return reports
