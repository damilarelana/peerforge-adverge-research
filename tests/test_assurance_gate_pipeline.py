"""Integration tests: the assurance gate reaches a real `run_pipeline` run.

The test pins the wiring, not the pipeline: `_dispatch` is replaced with a
fake that writes the formal fixture into the task directory the entry created,
so a run is exercised through the canonical entry without spawning a harness.
The configuration is injected through the same `read_global_config` seam the
existing pipeline tests use (tests/test_part329_reads.py).

Run: python3 -m pytest -q tests/test_assurance_gate_pipeline.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import adverge.assurance as assurance
import adverge.pipeline.entry as entry
import adverge.v96_wiring as wiring

CLEAN = (
    "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True := by\n"
    "  trivial\n"
)
BAD = "theorem bad : False := by\n  sorry\n"


@pytest.fixture
def harness(tmp_path, monkeypatch):
    """Run `run_pipeline` against an injected config and a fake dispatch."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(wiring, "pre_dispatch_gate", lambda *a, **k: None)
    monkeypatch.setattr(wiring, "post_task_observe", lambda *a, **k: None)

    def _run(config, files=None, status="completed", session=None):
        monkeypatch.setattr(
            entry, "read_global_config",
            lambda *a, **k: (config, {"state": "ok", "path": str(tmp_path / "config.json"),
                                      "error": ""}))

        def _dispatch(mode, task_id, description, cfg, session_cfg, graph, cost):
            if files:
                task_dir = Path("tasks") / task_id
                task_dir.mkdir(parents=True, exist_ok=True)
                for rel, text in files.items():
                    target = task_dir / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(text, encoding="utf-8")
            return {"task_id": task_id, "status": status}

        monkeypatch.setattr(entry, "_dispatch", _dispatch)
        return entry.run_pipeline("task-assurance", "prove it", session or {"mode": "swarm_solo"})

    return _run


def _task_dir(tmp_path: Path) -> Path:
    return tmp_path / "tasks" / "task-assurance"


def _enabled(**overrides):
    block = {"enabled": True}
    block.update(overrides)
    return {"assurance": block}


# ---------------------------------------------------------------------------
# Default off: the whole point of the slice
# ---------------------------------------------------------------------------

def test_disabled_run_is_byte_identical_shape_and_writes_no_report(harness, tmp_path):
    result = harness({}, files={"Main.lean": BAD})

    assert result["status"] == "completed"
    assert "assurance" not in result
    assert not (_task_dir(tmp_path) / "assurance_report.json").exists()


def test_unrelated_unknown_config_does_not_enable_or_break_the_gate(harness, tmp_path):
    result = harness({"future_top_level": {"anything": True}, "mode": "swarm_solo"},
                     files={"Main.lean": CLEAN})

    assert result["status"] == "completed"
    assert "assurance" not in result


# ---------------------------------------------------------------------------
# Enabled states through the entry
# ---------------------------------------------------------------------------

def test_enabled_with_no_formal_artifact_reports_no_formal_artifact(harness, tmp_path):
    result = harness(_enabled())

    assert result["status"] == "completed"
    assert result["assurance"]["state"] == "no_formal_artifact"
    assert result["assurance"]["blocked"] is False
    assert result["assurance"]["verdict"] is None
    assert not (_task_dir(tmp_path) / "assurance_report.json").exists()


def test_enabled_clean_fixture_writes_report_and_keeps_status(harness, tmp_path):
    result = harness(_enabled(), files={"Main.lean": CLEAN})

    assert result["status"] == "completed"
    assert result["assurance"]["state"] == "clean"
    assert result["assurance"]["verdict"] == "clean"
    assert result["assurance"]["blocked"] is False
    report = _task_dir(tmp_path) / "assurance_report.json"
    assert report.is_file()
    document = json.loads(report.read_text(encoding="utf-8"))
    assert document["state"] == "clean"
    assert document["sources_found"] is True


def test_enabled_strict_sorry_blocks_and_downgrades_the_run(harness, tmp_path):
    result = harness(_enabled(), files={"Main.lean": BAD})

    assert result["status"] == "failed"
    attachment = result["assurance"]
    assert attachment["state"] == "findings"
    assert attachment["blocked"] is True
    assert attachment["downgraded"] is True
    assert attachment["reasons"]
    assert "downgraded" in attachment["downgrade_reason"]
    assert (_task_dir(tmp_path) / "assurance_report.json").is_file()


def test_enabled_non_strict_findings_are_reported_without_downgrade(harness, tmp_path):
    result = harness(_enabled(strict=False), files={"Main.lean": BAD})

    assert result["status"] == "completed"
    assert result["assurance"]["state"] == "findings"
    assert result["assurance"]["blocked"] is False
    assert (_task_dir(tmp_path) / "assurance_report.json").is_file()


def test_enabled_strict_missing_receipt_blocks(harness, tmp_path):
    result = harness(_enabled(main_theorem="main_thm", require_axiom_receipt=True),
                     files={"Main.lean": CLEAN})

    assert result["status"] == "failed"
    assert result["assurance"]["state"] == "failed"
    assert result["assurance"]["blocked"] is True
    assert (_task_dir(tmp_path) / "assurance_report.json").is_file()


def test_enabled_gate_crash_never_crashes_the_run(harness, tmp_path, monkeypatch):
    def _boom(*args, **kwargs):
        raise RuntimeError("assurance exploded")

    monkeypatch.setattr(assurance, "assess", _boom)

    result = harness(_enabled(), files={"Main.lean": CLEAN})

    assert result["status"] == "failed", "strict + proof-shaped is fail-closed"
    assert result["assurance"]["state"] == "error"
    assert result["assurance"]["blocked"] is True
    assert result["assurance"]["verdict"] is None


def test_assurance_artifact_subdir_is_honoured(harness, tmp_path):
    result = harness(_enabled(artifact_subdir="proof"),
                     files={"proof/Main.lean": CLEAN,
                            "notes.md": "prose is not a formal artifact\n"})

    assert result["assurance"]["state"] == "clean"
    assert result["assurance"]["artifact_subdir"] == "proof"


# ---------------------------------------------------------------------------
# Enablement precedence at the entry (env + run override)
# ---------------------------------------------------------------------------

def test_environment_enables_the_gate_when_config_does_not_decide(harness, tmp_path,
                                                                   monkeypatch):
    monkeypatch.setenv("PEERFORGE_ASSURANCE", "1")

    result = harness({}, files={"Main.lean": CLEAN})

    assert result["assurance"]["state"] == "clean"


def test_explicit_environment_off_cannot_override_config_enabled(harness, tmp_path,
                                                                  monkeypatch):
    monkeypatch.setenv("PEERFORGE_ASSURANCE", "0")

    result = harness({"assurance": {"enabled": True}}, files={"Main.lean": CLEAN})

    assert result["assurance"]["state"] == "clean"
