"""PART 416 — the gate that outlives the run.

PART 413 counted families, PART 414 contained the untrusted span, PART 415 read
a receipt and opened a second door. Every one of those checks is a function in a
file, and a harness runs as the same user as the runner: it can edit the file.
The reported sabotage this Part answers is not a bad draft — it is the gate being
made to pass.

Five claims, each measured rather than asserted:

* the code that decides trust is compared with a sealed manifest, and the
  manifest with its committed copy at `HEAD`;
* a mismatch refuses the dispatch instead of labelling the result;
* an executable that changes *while* the run holds the pool withholds the claim,
  and is attributed to this run rather than the next one;
* a strike is chained when it is written, so deleting it before the summary is
  taken leaves a digest with no row behind it;
* the capture of a child's output is bounded, so one member cannot take the
  orchestrator down with it.

Run: python3 -m pytest -q tests/test_part416_harness_trust.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.integrity import harness_trust as ht
from adverge.integrity import verify_receipt

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/


# ── §1 the control plane ───────────────────────────────────────────────────
def _seal(tmp: Path, files=("a.py", "b.py")) -> Path:
    """A tmp control plane: the files, the manifest, and the module list."""
    for name in files:
        # Only create a missing file: re-sealing after an edit must seal the
        # *edited* content, not restore the original.
        if not (tmp / name).exists():
            (tmp / name).write_text("# %s\n" % name, encoding="utf-8")
    (tmp / "adverge" / "integrity").mkdir(parents=True, exist_ok=True)
    payload = {"part": "416", "generated_by": "test",
               "files": {name: ht.file_digest(tmp / name) for name in files}}
    (tmp / ht.CONTROL_MANIFEST_PATH).write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return tmp


def test_a_sealed_tree_verifies(tmp_path, monkeypatch):
    monkeypatch.setattr(ht, "CONTROL_PLANE_CODE", ("a.py", "b.py"))
    _seal(tmp_path)
    report = ht.verify_control_plane(tmp_path)
    assert report["ok"] is True, report
    assert report["verdict"] == "intact"
    assert report["checked"] == 2
    # No git checkout in tmp_path: the weaker anchor is named, not implied away.
    assert report["anchor"] == "worktree"


def test_an_edited_trust_file_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(ht, "CONTROL_PLANE_CODE", ("a.py", "b.py"))
    _seal(tmp_path)
    (tmp_path / "a.py").write_text("# a.py\n# and one line the manifest never saw\n",
                                   encoding="utf-8")
    report = ht.verify_control_plane(tmp_path)
    assert report["ok"] is False
    assert report["verdict"] == "modified"
    assert [row["path"] for row in report["changed"]] == ["a.py"]
    assert "a.py" in report["reason"]


def test_a_manifest_that_omits_a_trust_file_is_uncovered(tmp_path, monkeypatch):
    monkeypatch.setattr(ht, "CONTROL_PLANE_CODE", ("a.py", "b.py", "c.py"))
    _seal(tmp_path, files=("a.py", "b.py"))
    report = ht.verify_control_plane(tmp_path)
    assert report["ok"] is False
    assert report["uncovered"] == ["c.py"]
    assert "does not cover" in report["reason"]


def test_a_missing_manifest_is_absent_not_clean(tmp_path, monkeypatch):
    monkeypatch.setattr(ht, "CONTROL_PLANE_CODE", ("a.py",))
    (tmp_path / "a.py").write_text("# a\n", encoding="utf-8")
    report = ht.verify_control_plane(tmp_path)
    assert report["ok"] is False
    assert report["verdict"] == "absent"
    assert report["checked"] == 0


def _git(tmp: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(tmp), "-c", "user.email=t@example.invalid",
         "-c", "user.name=Test", *args],
        capture_output=True, text=True)


def test_the_manifest_must_match_head(tmp_path, monkeypatch):
    """The pair of edits — file *and* manifest — is caught by the `HEAD` anchor."""
    monkeypatch.setattr(ht, "CONTROL_PLANE_CODE", ("a.py",))
    _seal(tmp_path, files=("a.py",))
    assert _git(tmp_path, "init", "-q").returncode == 0
    assert _git(tmp_path, "add", "-A").returncode == 0
    assert _git(tmp_path, "commit", "-q", "-m", "seal").returncode == 0
    assert ht.verify_control_plane(tmp_path)["anchor"] == "head"
    assert ht.verify_control_plane(tmp_path)["ok"] is True

    # Rewrite the file and re-seal it: every digest now agrees, so only the
    # manifest's own comparison with HEAD can see the pair.
    (tmp_path / "a.py").write_text("# a.py\n# sabotaged\n", encoding="utf-8")
    _seal(tmp_path, files=("a.py",))
    report = ht.verify_control_plane(tmp_path)
    assert report["ok"] is False
    assert report["manifest_changed"] is True
    assert any(row["path"].endswith("control_plane.json") for row in report["changed"])


def test_the_repository_manifest_covers_every_trust_file():
    """The shipped manifest names every file the module says decides trust."""
    manifest = ht.control_plane_manifest(ROOT)
    assert manifest["files"], "the shipped manifest is missing"
    assert set(ht.CONTROL_PLANE_CODE) <= set(manifest["files"])
    assert ht.CONTROL_MANIFEST_PATH in str(ROOT / ht.CONTROL_MANIFEST_PATH)


# ── §2 the dispatch ────────────────────────────────────────────────────────
STUB = "#!/bin/sh\ncat >/dev/null 2>&1\nexit 0\n"


def _workspace(tmp: Path, harnesses=("hermes", "pi", "omp")) -> Path:
    script = tmp / "stub.sh"
    script.write_text(STUB, encoding="utf-8")
    script.chmod(0o755)
    rows = []
    for index, harness in enumerate(harnesses, 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n"
                    % (index, harness, script))
    (tmp / "agents.yaml").write_text("agents:\n" + "".join(rows), encoding="utf-8")
    return tmp


def _config(harnesses) -> dict:
    cells = {h: {"llm": "llm-a", "enabled": True, "notes": "", "updated_at": 0.0}
             for h in harnesses}
    return {
        "agent_matrix": {"enabled": True, "revision": 1, "cells": cells, "workflows": {}},
        "agent_membership": {
            "enabled": True, "max_rounds": 2,
            "verify_command": verify_receipt.RECEIPT_COMMAND,
            "loss_policy": {"on_degrade": "ask",
                            "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": "mode_minimum",
                            "quorum_floor": 2, "allow_last_agent_standing": True},
        },
        "routing_overrides": {"providers": [
            {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat",
             "base_url": "https://api.deepseek.com/v1",
             "api_key_env": "DEEPSEEK_API_KEY"}]},
    }


class FakeProc:
    def __init__(self, returncode=0, stdout="# a draft"):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = ""


def _run(tmp: Path, spawn=None, harnesses=("hermes", "pi", "omp")):
    from adverge.runner.engine import plan_for, run_plan

    tmp.mkdir(parents=True, exist_ok=True)
    _workspace(tmp, harnesses)
    cfg = _config(harnesses)

    def default_spawn(spec, invocation, prompt, task_dir):
        if "PHASE: CRITIQUE" in prompt:
            return FakeProc(0, "OBJECTION: the refill is not bounded")
        return FakeProc(0, "# draft\n\nA twelve-request bucket for %s with a "
                           "one-second refill." % spec.harness)

    return run_plan("t416", "Design a rate limiter.", config=cfg,
                    session_config={"mode": "swarm_convergence"},
                    plan=plan_for("swarm_convergence"),
                    spawn=spawn or default_spawn, root=tmp)


def test_a_run_refuses_a_modified_gate(tmp_path, monkeypatch):
    report = {"ok": False, "verdict": "modified", "anchor": "head",
              "reason": "1 control-plane file(s) differ from the sealed manifest (a.py)",
              "checked": 16, "changed": [{"path": "a.py", "expected": "0" * 12,
                                          "actual": "1" * 12}],
              "missing": [], "uncovered": [], "manifest_changed": False, "data": {}}
    monkeypatch.setattr(ht, "verify_control_plane", lambda *a, **k: dict(report))
    result = _run(tmp_path)
    assert result["status"] == "failed"
    assert result["error"] == "control_plane_modified"
    assert result["run_class"] == "halted"
    ledger = ht.violations(tmp_path / "tasks" / "t416")
    assert any(row["code"] == "control_plane_modified" for row in ledger)


def test_a_clean_gate_leaves_no_control_reason(tmp_path):
    """Positive control: the gate is not simply always refusing."""
    result = _run(tmp_path)
    assert "control_plane_modified" not in (result.get("integrity") or {}).get("reasons", [])
    assert (result.get("integrity") or {}).get("control", {}).get("ok") is True


def test_the_dispatched_inputs_are_chained(tmp_path):
    result = _run(tmp_path)
    task_dir = tmp_path / "tasks" / "t416"
    rows = ht.ArtifactChain(task_dir).rows()
    config_rows = [row for row in rows if row.get("kind") == "config"]
    assert [row["id"] for row in config_rows] == ["agents.yaml"]
    assert config_rows[0]["sha256"] == ht.file_digest(tmp_path / "agents.yaml")
    assert result["integrity"]["inputs"]["agents.yaml"] == config_rows[0]["sha256"]


def test_a_binary_swap_during_the_run_withholds_the_claim(tmp_path, monkeypatch):
    calls = {"n": 0}

    def drift(*_args, **_kwargs):
        calls["n"] += 1
        digest = "a" * 64 if calls["n"] == 1 else "b" * 64
        return {"hermes": {"path": "/usr/local/bin/hermes", "sha256": digest, "size": 10}}

    monkeypatch.setattr(ht, "member_binaries", drift)
    result = _run(tmp_path)
    reasons = result["integrity"]["reasons"]
    assert "binary_swapped_midrun" in reasons
    assert result["integrity"]["binaries"]["during_run"]
    ledger = ht.violations(tmp_path / "tasks" / "t416")
    assert any(row["code"] == "binary_swapped_midrun" for row in ledger)


# ── §3 the strike ledger ───────────────────────────────────────────────────
def test_a_chained_strike_verifies(tmp_path):
    chain = ht.ArtifactChain(tmp_path)
    ht.record_violation(tmp_path, "pi", "silent_critic", "round 1", chain=chain)
    report = ht.violations_match_chain(tmp_path)
    assert report["ok"] is True
    assert report["chained"] == 1
    assert report["ledger"] == 1


def test_a_deleted_strike_is_reported(tmp_path):
    chain = ht.ArtifactChain(tmp_path)
    ht.record_violation(tmp_path, "pi", "silent_critic", "round 1", chain=chain)
    ht.record_violation(tmp_path, "omp", "duplicate_draft", "round 2", chain=chain)
    path = tmp_path / "ledger" / "violations.jsonl"
    rows = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    path.write_text(rows[0] + "\n", encoding="utf-8")   # the second strike is gone
    report = ht.violations_match_chain(tmp_path)
    assert report["ok"] is False
    assert report["chained"] == 2 and report["ledger"] == 1
    assert len(report["missing"]) == 1


def test_an_unchained_row_is_not_a_finding(tmp_path):
    """A row written without a chain is counted, not accused."""
    ht.record_violation(tmp_path, "pi", "silent_critic", "no chain")
    report = ht.violations_match_chain(tmp_path)
    assert report["ok"] is True
    assert report["chained"] == 0 and report["ledger"] == 1


# ── §4 the capture ─────────────────────────────────────────────────────────
def test_the_capture_is_bounded_and_flagged(monkeypatch):
    from adverge.subsystems import process_guard

    monkeypatch.setattr(process_guard, "STDOUT_CAP_BYTES", 1000)
    result = process_guard.spawn_with_process_guard(
        [sys.executable, "-c", "import sys; sys.stdout.write('x' * 50000)"],
        timeout=30)
    assert result.returncode == 0
    assert len(result.stdout) == 1000
    assert result.stdout_truncated is True


def test_a_short_capture_is_not_flagged():
    from adverge.subsystems import process_guard

    result = process_guard.spawn_with_process_guard(
        [sys.executable, "-c", "print('a draft')"], timeout=30)
    assert result.stdout.strip() == "a draft"
    assert result.stdout_truncated is False


# ── §5 the shipped tooling agrees ──────────────────────────────────────────
def test_the_manifest_script_checks_clean():
    proc = subprocess.run([sys.executable, "scripts/control_plane_manifest.py", "--check"],
                          cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_the_audit_states_the_trust_plane():
    sys.path.insert(0, str(CHECKOUT / "development" / "code" / "scripts"))
    try:
        import harness_purge_audit
    finally:
        sys.path.pop(0)
    report = harness_purge_audit.run()
    assert report["ok"] is True, (report["control"], report["active"][:3])
    assert report["control"] == []
    assert report["control_anchor"] in ("head", "worktree")

def test_the_report_measures_who_can_write_the_gate(tmp_path, monkeypatch):
    """The residual is measured, not just described.

    A harness runs as this user, so it can edit the gate; no in-process check can
    prevent that. What the report can do is say which files this process can write,
    so a deployment that made them read-only has evidence and a development
    checkout does not mistake itself for a sandbox.
    """
    from adverge.integrity import harness_trust as ht

    report = ht.verify_control_plane()
    assert isinstance(report["writable"], list)
    assert set(report["writable"]) <= set(ht.CONTROL_PLANE_CODE)

    monkeypatch.setattr(ht, "CONTROL_PLANE_CODE", ("a.py", "b.py"))
    for name in ("a.py", "b.py"):
        (tmp_path / name).write_text("# %s\n" % name, encoding="utf-8")
        (tmp_path / name).chmod(0o444)
    measurement = ht.trust_plane_writable(tmp_path)
    assert measurement["blocked"] == sorted(measurement["blocked"])
    assert set(measurement["blocked"]) == {"a.py", "b.py"}


def test_the_provenance_exemption_is_one_narrow_directory():
    """PART 488: quoted papers are evidence, not a vendor use.

    The prose scan skips exactly `docs/research` (external-literature extracts).
    No product root may sit under it, and no other directory may join it: a
    blanket exemption would make the audit a claim rather than a check.
    """
    from scripts.harness_purge_audit import PROVENANCE_DIRS, SCAN_DIRS

    assert PROVENANCE_DIRS == ("docs/research",)
    for root in SCAN_DIRS:
        assert not root.startswith(PROVENANCE_DIRS), root
    assert "adverge" not in PROVENANCE_DIRS
    assert "config" not in PROVENANCE_DIRS
