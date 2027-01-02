"""Unit tests for the pipeline assurance gate (pre-PART-379 slice).

Every test builds a throwaway task directory under pytest's ``tmp_path``.  No
test reads or writes the checkout, needs the network, or needs a Lean
toolchain.  The lexical fixtures are deliberately tiny: they exercise verdict
plumbing, not Lean.

Run: python3 -m pytest -q tests/assurance/test_pipeline_gate.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import adverge.assurance as assurance
from adverge.assurance import pipeline_gate as gate
from adverge.assurance.pipeline_gate import apply_assurance_gate, resolve_assurance_config
from adverge.config.validator import validate_assurance_block, validate_config

CLEAN = (
    "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True := by\n"
    "  trivial\n"
)
BAD = "theorem bad : False := by\n  sorry\n"
CLAIM = "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True"


def _task(tmp_path: Path, files=None, name="task") -> Path:
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    for rel, text in (files or {}).items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def _clean_task(tmp_path: Path, name="clean") -> Path:
    return _task(tmp_path, {"Main.lean": CLEAN}, name=name)


def _bad_task(tmp_path: Path, name="bad") -> Path:
    return _task(tmp_path, {"Main.lean": BAD}, name=name)


def _enabled(**overrides):
    block = {"enabled": True}
    block.update(overrides)
    return {"assurance": block}


def _attach(result, task_dir, config, **kwargs):
    out = apply_assurance_gate(task_dir, result, config, **kwargs)
    assert out is result, "the gate mutates and returns the same result object"
    return result["assurance"]


# ---------------------------------------------------------------------------
# Default off / explicit off
# ---------------------------------------------------------------------------

def test_disabled_attaches_nothing_and_writes_nothing(tmp_path):
    task = _clean_task(tmp_path)
    result = {"status": "completed", "task_id": "t1"}

    out = apply_assurance_gate(task, result, {})

    assert out is result
    assert "assurance" not in result
    assert not (task / gate.REPORT_FILENAME).exists()


def test_disabled_is_the_default_even_with_unrelated_config(tmp_path):
    task = _bad_task(tmp_path)
    result = {"status": "completed"}

    apply_assurance_gate(task, result, {"mode": "swarm_solo", "assurance": None})

    assert "assurance" not in result
    assert not (task / gate.REPORT_FILENAME).exists()


def test_explicit_run_off_records_disabled_receipt_only(tmp_path):
    task = _task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, {"assurance": {"enabled": True}},
                        session_config={"assurance": False})

    assert attachment["state"] == "disabled"
    assert attachment["verdict"] is None
    assert attachment["blocked"] is False
    assert result["status"] == "completed"
    assert not (task / gate.REPORT_FILENAME).exists()


# ---------------------------------------------------------------------------
# Honest empty state
# ---------------------------------------------------------------------------

def test_enabled_no_formal_artifact_is_never_clean_and_never_blocks(tmp_path):
    task = _task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled())

    assert attachment["state"] == "no_formal_artifact"
    assert attachment["verdict"] is None
    assert attachment["blocked"] is False
    assert attachment["report_path"] is None
    assert attachment["reasons"]
    assert result["status"] == "completed"
    assert not (task / gate.REPORT_FILENAME).exists()


def test_non_formal_files_are_not_an_artifact(tmp_path):
    task = _task(tmp_path, {"notes.md": "this claims a proof, but ships no source\n"})
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled())

    assert attachment["state"] == "no_formal_artifact"


# ---------------------------------------------------------------------------
# clean
# ---------------------------------------------------------------------------

def test_clean_fixture_writes_report_and_keeps_status(tmp_path):
    task = _clean_task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled())

    assert attachment["state"] == "clean"
    assert attachment["verdict"] == "clean"
    assert attachment["blocked"] is False
    assert attachment["strict"] is True
    assert attachment["residual_trust"]
    assert result["status"] == "completed"

    report_path = Path(attachment["report_path"])
    assert report_path.is_file()
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["state"] == "clean"
    assert document["verdict"] == "clean"
    assert document["blocked"] is False
    assert document["sources_found"] is True
    assert document["assess"]["verdict"] == "clean"


def test_claim_file_is_read_and_compared(tmp_path):
    task = _task(tmp_path, {"Main.lean": CLEAN, "claim.txt": CLAIM + "\n"})
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled(claim_file="claim.txt"))

    # No main_theorem was named: the claim is matched verbatim, which is the
    # weaker statement-identity check and is reported as such by assess().
    assert attachment["state"] == "clean"
    report = json.loads(Path(attachment["report_path"]).read_text(encoding="utf-8"))
    assert report["assess"]["fidelity"]["status"] == "verbatim_present"


# ---------------------------------------------------------------------------
# strict / non-strict findings
# ---------------------------------------------------------------------------

def test_strict_findings_block_and_downgrade_status(tmp_path):
    task = _bad_task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled())

    assert attachment["state"] == "findings"
    assert attachment["verdict"] == "assumptions_present"
    assert attachment["blocked"] is True
    assert attachment["downgraded"] is True
    assert "downgraded" in attachment["downgrade_reason"]
    assert attachment["reasons"], "a blocking verdict must carry reasons"
    assert result["status"] == "failed"
    assert (task / gate.REPORT_FILENAME).is_file()


def test_non_strict_findings_are_recorded_but_not_blocking(tmp_path):
    task = _bad_task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled(strict=False))

    assert attachment["state"] == "findings"
    assert attachment["blocked"] is False
    assert attachment["strict"] is False
    assert result["status"] == "completed"
    assert "downgrade_reason" not in attachment
    assert (task / gate.REPORT_FILENAME).is_file()


def test_existing_failure_status_is_not_relabelled(tmp_path):
    task = _bad_task(tmp_path)
    result = {"status": "error"}

    attachment = _attach(result, task, _enabled())

    assert attachment["blocked"] is True
    assert attachment["downgraded"] is False
    assert "already" in attachment["downgrade_reason"]
    assert result["status"] == "error"


def test_failed_verdict_requires_receipt(tmp_path):
    task = _clean_task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled(
        main_theorem="main_thm", require_axiom_receipt=True))

    assert attachment["state"] == "failed"
    assert attachment["verdict"] == "failed"
    assert attachment["blocked"] is True
    assert result["status"] == "failed"
    assert any("print axioms" in reason for reason in attachment["reasons"])
    assert (task / gate.REPORT_FILENAME).is_file()


def test_required_receipt_present_keeps_a_clean_verdict(tmp_path):
    # A receipt is the command *and* the output Lean printed for it: with
    # `require_axiom_receipt` the generator contract additionally requires the
    # parsed output (a bare command line is blocked; see test_generator_contract).
    task = _task(tmp_path, {"Main.lean": CLEAN + (
        "\n#print axioms main_thm\n"
        "'Main.main_thm' depends on axioms: "
        "[propext, Classical.choice, Quot.sound]\n")})
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled(
        main_theorem="main_thm", require_axiom_receipt=True))

    assert attachment["state"] == "clean"
    assert attachment["blocked"] is False
    assert attachment["generator_contract"]["ok"] is True
    assert result["status"] == "completed"


def test_real_axiom_declaration_is_a_blocking_finding(tmp_path):
    task = _task(tmp_path, {"Main.lean": "axiom hidden_assumption : False\n"})
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled())

    assert attachment["state"] == "findings"
    assert attachment["blocked"] is True
    assert result["status"] == "failed"
    assert any("axiom" in reason for reason in attachment["reasons"])


def test_fidelity_mismatch_is_a_hard_failure(tmp_path):
    weakened = "theorem main_thm (s : ℂ) (hs : s.re > 1 / 2) : True\n"
    task = _task(tmp_path, {"Main.lean": CLEAN, "claim.txt": weakened})
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled(
        claim_file="claim.txt", main_theorem="main_thm"))

    assert attachment["state"] == "failed"
    assert attachment["blocked"] is True
    assert result["status"] == "failed"


# ---------------------------------------------------------------------------
# Error policy (never crash, documented blocking rule)
# ---------------------------------------------------------------------------

def test_assess_crash_on_proof_shaped_run_fails_closed_under_strict(tmp_path, monkeypatch):
    task = _clean_task(tmp_path)
    monkeypatch.setattr(assurance, "assess", lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("boom")))
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled())

    assert attachment["state"] == "error"
    assert attachment["verdict"] is None
    assert attachment["blocked"] is True
    assert result["status"] == "failed"
    assert "assessment failed" in attachment["reasons"][0]
    assert attachment["residual_trust"]
    assert not (task / gate.REPORT_FILENAME).exists()


def test_assess_crash_non_strict_is_reported_and_not_blocking(tmp_path, monkeypatch):
    task = _clean_task(tmp_path)
    monkeypatch.setattr(assurance, "assess", lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("boom")))
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled(strict=False))

    assert attachment["state"] == "error"
    assert attachment["blocked"] is False
    assert result["status"] == "completed"
    assert any("strict=false" in reason for reason in attachment["reasons"])


def test_scan_crash_does_not_block_before_proof_shape_is_proven(tmp_path, monkeypatch):
    task = _task(tmp_path)
    monkeypatch.setattr(gate.proof_manifest, "scan", lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("scan boom")))
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled())

    assert attachment["state"] == "error"
    assert attachment["blocked"] is False
    assert result["status"] == "completed"
    assert any("source scan itself failed" in reason for reason in attachment["reasons"])


def test_missing_claim_file_on_proof_shaped_run_fails_closed(tmp_path):
    task = _clean_task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled(claim_file="missing.txt",
                                                main_theorem="main_thm"))

    assert attachment["state"] == "error"
    assert attachment["blocked"] is True
    assert result["status"] == "failed"
    assert any("claim_file" in reason for reason in attachment["reasons"])


def test_invalid_config_is_reported_and_never_blocks(tmp_path):
    task = _clean_task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, {"assurance": {"enabled": "yes"}})

    assert attachment["state"] == "error"
    assert attachment["blocked"] is False
    assert result["status"] == "completed"
    assert any("invalid" in reason for reason in attachment["reasons"])


def test_artifact_subdir_escape_is_refused(tmp_path):
    task = _clean_task(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    result = {"status": "completed"}

    attachment = _attach(result, task, {"assurance": {
        "enabled": True, "artifact_subdir": "../outside"}})

    assert attachment["state"] == "error"
    assert attachment["blocked"] is False
    assert result["status"] == "completed"


def test_report_write_failure_fails_closed(tmp_path, monkeypatch):
    task = _clean_task(tmp_path)
    monkeypatch.setattr(gate, "_atomic_write_json", lambda *a, **k: (_ for _ in ()).throw(
        OSError(28, "No space left on device")))
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled())

    assert attachment["state"] == "error"
    assert attachment["blocked"] is True
    assert result["status"] == "failed"
    assert "No space left" in " ".join(attachment["reasons"])


def test_non_dict_result_is_untouched(tmp_path):
    task = _clean_task(tmp_path)
    result = ["not", "a", "dict"]

    assert apply_assurance_gate(task, result, _enabled()) is result


# ---------------------------------------------------------------------------
# Configuration resolution and precedence
# ---------------------------------------------------------------------------

def test_environment_can_enable_and_config_wins_over_it(tmp_path, monkeypatch):
    task = _clean_task(tmp_path)

    monkeypatch.setenv("PEERFORGE_ASSURANCE", "1")
    resolved = resolve_assurance_config({})
    assert resolved["enabled"] is True and resolved["source"] == "env"

    # An explicit config value wins over the environment (documented order).
    resolved = resolve_assurance_config({"assurance": {"enabled": False}})
    assert resolved["enabled"] is False and resolved["source"] == "config"

    monkeypatch.delenv("PEERFORGE_ASSURANCE", raising=False)
    result = {"status": "completed"}
    apply_assurance_gate(task, result, {"assurance": {"enabled": False}})
    assert "assurance" not in result


def test_invalid_environment_value_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("PEERFORGE_ASSURANCE", "maybe")
    assert resolve_assurance_config({})["enabled"] is False


def test_run_override_wins_over_config(tmp_path):
    task = _bad_task(tmp_path)
    result = {"status": "completed"}

    attachment = _attach(result, task, _enabled(strict=True),
                        session_config={"assurance": False})
    assert attachment["state"] == "disabled"
    assert result["status"] == "completed"

    result = {"status": "completed"}
    attachment = _attach(result, task, {"assurance": {"enabled": False}},
                        session_config={"assurance": True})
    assert attachment["state"] == "findings"
    assert result["status"] == "failed"


def test_unknown_keys_are_ignored_and_defaults_are_strict():
    resolved = resolve_assurance_config({"assurance": {
        "enabled": True, "future_key": "ok"}})
    assert resolved["error"] is None
    assert resolved["strict"] is True
    assert resolved["unknown_keys"] == ["future_key"]


def test_bad_value_types_are_named_config_errors():
    resolved = resolve_assurance_config({"assurance": {"enabled": True,
                                                       "artifact_subdir": 7}})
    assert resolved["error"]
    assert "artifact_subdir" in resolved["error"]


def test_validate_assurance_block_accepts_default_off_and_reports_unknown():
    assert validate_assurance_block(None)["ok"] is True
    assert validate_assurance_block({})["ok"] is True
    result = validate_assurance_block({"enabled": True, "typo": 1})
    assert result["ok"] is True
    assert result["unknown_keys"] == ["typo"]


def test_validate_assurance_block_refuses_absolute_and_parent_paths():
    assert validate_assurance_block({"artifact_subdir": "/etc"})["ok"] is False
    assert validate_assurance_block({"claim_file": "../claim"})["ok"] is False
    assert validate_assurance_block({"artifact_subdir": "proof"})["ok"] is True


def test_validate_config_leaves_unknown_top_level_keys_alone():
    # Unknown top-level keys are not the assurance block's business; the
    # loader never validated them and the gate must not change that.
    assert validate_config({"future_top_level": {"x": 1}})["ok"] is True
    assert validate_config({"assurance": {"enabled": "yes"}})["ok"] is False
    assert validate_config({"assurance": {"enabled": True}})["ok"] is True


# ---------------------------------------------------------------------------
# Report hygiene / determinism
# ---------------------------------------------------------------------------

def _strip_timestamps(value):
    if isinstance(value, dict):
        return {key: _strip_timestamps(item) for key, item in value.items()
                if key != "generated_at"}
    if isinstance(value, list):
        return [_strip_timestamps(item) for item in value]
    return value


def test_report_is_valid_json_deterministic_and_path_free(tmp_path):
    first = _bad_task(tmp_path, name="first")
    second = _bad_task(tmp_path, name="second")
    for task in (first, second):
        apply_assurance_gate(task, {"status": "completed"}, _enabled())

    raw_first = (first / gate.REPORT_FILENAME).read_text(encoding="utf-8")
    raw_second = (second / gate.REPORT_FILENAME).read_text(encoding="utf-8")
    document = json.loads(raw_first)
    assert json.loads(raw_second)

    # No machine path from this run appears in the evidence file.
    assert str(tmp_path) not in raw_first
    assert str(tmp_path) not in raw_second
    assert str(Path.home()) not in raw_first
    lowered = raw_first.lower()
    for marker in ("api_key", "authorization", "bearer ", "secret", "password"):
        assert marker not in lowered

    # Deterministic apart from the one documented timestamp.
    assert _strip_timestamps(document) == _strip_timestamps(json.loads(raw_second))
    assert document["generated_at"].endswith("Z")
    # The attachment's digest binds the verdict to the exact report bytes.
    result = {"status": "completed"}
    attachment = _attach(result, first, _enabled())
    import hashlib
    assert attachment["report_sha256"] == hashlib.sha256(
        (first / gate.REPORT_FILENAME).read_bytes()).hexdigest()


def test_report_redacts_an_absolute_claim_path_if_one_is_ever_seen(tmp_path):
    # Defense in depth for the redactor: a report value containing the task
    # root must come out relative, even though the configured paths are
    # already validated as relative.
    task = _clean_task(tmp_path)
    assert gate._redact("%s/Main.lean" % task, [str(task.resolve())]) == "./Main.lean"
