"""Automatic gate -> synthesis-stage repair wired into `run_pipeline`.

The run is driven through the canonical pipeline entry with a fake dispatch
that writes a real research session/report; critic lanes are deterministic
fakes keyed on the reviewed report text, and the synthesis stage is a fake
`ac.run_panel` that records the option-1 packet. The gate and repair loop are
real.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import adverge.pipeline.entry as entry
import adverge.v96_wiring as wiring
from adverge.adversarial import providers, review
from adverge.retrieval import ac, report


RECORD_TEXT = (
    "Metformin reduced HbA1c by 1.2 percentage points in adults with type 2 "
    "diabetes compared with placebo over six months."
)


def _lane_reply(lane: str, violations: list) -> str:
    return json.dumps({
        "lane": lane,
        "verdict": "FAIL" if violations else "PASS",
        "violations": violations,
        "notes": [],
        "gaps": [],
    })


def _set_provider(monkeypatch, calls):
    def build_provider_invoke(*, saved_only=False, timeout=0):
        def invoke(lane, prompt, context):
            calls["review"].append(lane)
            if lane == "spec_compliance" and "BAD CLAIM" in prompt:
                return _lane_reply(lane, [{
                    "severity": "high", "category": "spec",
                    "title": "Unsupported claim in final report",
                    "contract": "Every report claim must be supported by its cited source.",
                    "impact": "The answer asserts an unsupported claim.",
                    "evidence": "BAD CLAIM appears in the answer",
                    "remediation": "Remove the unsupported claim or replace it with a "
                                   "grounded claim from the canonical claims.",
                    "test_requirement": "Re-run the adversarial gate on the repaired report.",
                }])
            return _lane_reply(lane, [])
        return invoke, {}, {"available": True, "provider_id": "fake", "model": "fake"}

    monkeypatch.setattr(providers, "build_provider_invoke", build_provider_invoke)


def _setup_run(monkeypatch, tmp_path, *, initial_text: str,
               repaired_text: str, final_output_is_report: bool = True,
               repair_enabled: bool = True, stub_report: bool = False):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ADVERGE_ADVERSARIAL_AUTO", "1")
    monkeypatch.setattr(wiring, "pre_dispatch_gate", lambda *a, **k: None)
    monkeypatch.setattr(wiring, "post_task_observe", lambda *a, **k: None)
    config = {
        "retrieval": {"enabled": False},
        "agent_matrix": {"enabled": False},
        "part311": {"enabled": False},
        "references": {"dir": str(tmp_path / "references")},
        "adversarial_gate": {
            "enabled": True,
            "repair": {"enabled": repair_enabled, "max_rounds": 2},
        },
    }
    monkeypatch.setattr(
        entry, "read_global_config",
        lambda *a, **k: (config, {"state": "ok", "path": "config.json", "error": ""}))
    calls = {"ac": [], "review": []}
    _set_provider(monkeypatch, calls)

    def fake_run_panel(question, records, cfg, **kwargs):
        calls["ac"].append({
            "question": question, "records": records,
            "kwargs": kwargs,
        })
        return {
            "status": "ok",
            "method": "synthesis",
            "provider_id": "fake",
            "model": "fake",
            "sections": [{
                "heading": "Answer",
                "paragraphs": [{"text": repaired_text, "citations": ["c0001"]}],
            }],
            "uncertainties": [],
            "entailment": {"status": "ok", "checked": 1, "entailed": 1,
                           "not_entailed": 0},
            "validation": {"accepted": 1, "dropped": 0, "reasons": {}},
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }

    monkeypatch.setattr(ac, "run_panel", fake_run_panel)

    def fake_dispatch(mode, task_id, description, cfg, session_cfg, graph, cost):
        task_dir = Path("tasks") / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "id": "r1", "verdict": "ok", "title": "Trial A",
            "url": "https://example.test/a", "evidence_level": 2,
            "retracted": False, "retrieved_by": "pubmed", "text": RECORD_TEXT,
        }
        synthesis = {
            "status": "ok", "method": "synthesis",
            "sections": [{
                "heading": "Answer",
                "paragraphs": [{"text": initial_text, "citations": ["c0001"]}],
            }],
            "uncertainties": [],
            "entailment": {"status": "ok", "checked": 1, "entailed": 1},
            "validation": {"accepted": 1, "dropped": 0},
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        state = {
            "task_id": task_id,
            "question": "Does metformin reduce HbA1c?",
            "category": "general",
            "phase": "completed",
            "records": [record],
            "ranked_ids": ["r1"],
            "synthesis": synthesis,
            "output_format": "prose",
            "mode": "swarm_solo",
            "stage_plan": {
                "synthesis_mode": "swarm_solo",
                "judge_mode": "swarm_solo",
                "utility": False,
                "synthesis_source": "global",
                "judge_source": "global",
            },
        }
        built = report.write_report(task_dir, state, "prose")
        report_path = str((task_dir / "report.md").resolve())
        if stub_report:
            (task_dir / "report.md").write_text(
                "# Stub report\n\nverified candidate\n", encoding="utf-8")
        state["report_path"] = report_path
        (task_dir / "research_session.json").write_text(
            json.dumps(state, indent=2), encoding="utf-8")
        (task_dir / "synthesis.json").write_text(
            json.dumps(synthesis, indent=2), encoding="utf-8")
        if final_output_is_report:
            final_output = report_path
        else:
            final_dir = task_dir / "final"
            final_dir.mkdir(parents=True, exist_ok=True)
            final_path = final_dir / "stage_output.md"
            final_path.write_text("# Final\n\nBAD CLAIM in the delivered draft.\n",
                                  encoding="utf-8")
            final_output = str(final_path.resolve())
        return {
            "task_id": task_id, "status": "completed", "mode": "swarm_solo",
            "final_output": final_output,
            "research": {
                "phase": "completed",
                "report": {
                    "path": report_path,
                    "claims": built["counts"]["claims"],
                    "sources_cited": built["counts"]["sources_cited"],
                    "gaps": len(built["gaps"]),
                    "method": built["method"],
                },
            },
        }

    monkeypatch.setattr(entry, "_dispatch", fake_dispatch)
    return config, calls


def test_run_pipeline_automatically_reenters_synthesis_stage_and_regates(tmp_path,
                                                                         monkeypatch):
    _config, calls = _setup_run(
        monkeypatch, tmp_path,
        initial_text="BAD CLAIM: metformin cured every patient in one week.",
        repaired_text="Metformin lowered HbA1c by 1.2 percentage points versus placebo.")
    result = entry.run_pipeline("task-repair-ok", "Does metformin reduce HbA1c?",
                                {"mode": "swarm_solo"})
    assert result["status"] == "completed"
    assert result["adversarial_review"]["verdict"] in ("PASS", "PASS_WITH_NOTES")
    assert result["adversarial_review"]["artifact"]["name"] == "report.md"
    assert "adversarial_review_blocked" not in result
    assert not any(str(row.get("code", "")).startswith("ADVERSARIAL_REVIEW_")
                   for row in result.get("blockers") or [])
    repair = result["gate_repair"]
    assert repair["status"] == "passed"
    assert repair["best_revision"] == 1
    assert repair["initial_verdict"] == "FAIL"
    assert repair["changed_stages"] == ["synthesis"]
    assert repair["verdict"] in ("PASS", "PASS_WITH_NOTES")
    assert repair["blocking_count"] == 0
    assert len(calls["ac"]) == 1
    call = calls["ac"][0]
    kwargs = call["kwargs"]
    assert kwargs["prior_synthesis"]["sections"][0]["paragraphs"][0]["text"].startswith(
        "BAD CLAIM")
    tickets = kwargs["repair_tickets"]
    assert len(tickets) == 1
    assert tickets[0]["stage"] == "synthesis"
    assert "Unsupported claim" in tickets[0]["title"]
    assert tickets[0]["clause"] and tickets[0]["evidence"] and tickets[0]["remediation"]
    tag = "task-repair-ok"
    task_dir = tmp_path / "tasks" / tag
    text = (task_dir / "report.md").read_text(encoding="utf-8")
    assert "BAD CLAIM" not in text
    assert "Metformin lowered HbA1c by 1.2 percentage points" in text
    session = json.loads((task_dir / "research_session.json").read_text(encoding="utf-8"))
    assert session["synthesis"]["sections"][0]["paragraphs"][0]["text"].startswith(
        "Metformin lowered")
    assert (task_dir / "repair_lineage.json").is_file()
    lineage = json.loads((task_dir / "repair_lineage.json").read_text(encoding="utf-8"))
    assert lineage["lineage_id"] == repair["lineage_id"]
    assert lineage["revisions"][0]["changed_stages"] == ["synthesis"]
    receipt = json.loads((task_dir / "adversarial_review.json").read_text(encoding="utf-8"))
    assert receipt["verdict"] == result["adversarial_review"]["verdict"]
    assert receipt["artifact"]["path"] == str(task_dir / "report.md")
    assert result["strategy_lead"]["decision"] == "approve"
    assert (task_dir / "strategy_charter.json").is_file()
    mailbox = [json.loads(line) for line in
               (task_dir / "strategy_mailbox.jsonl").read_text(encoding="utf-8").splitlines()
               if line.strip()]
    kinds = [row["kind"] for row in mailbox]
    assert "charter" in kinds and "gate_blocked" in kinds and "decision" in kinds


def test_run_pipeline_repair_stops_and_restores_best_when_findings_persist(tmp_path,
                                                                          monkeypatch):
    _config, calls = _setup_run(
        monkeypatch, tmp_path,
        initial_text="BAD CLAIM: metformin cured every patient in one week.",
        repaired_text="BAD CLAIM: metformin still cures every patient.")
    result = entry.run_pipeline("task-repair-stuck", "Does metformin reduce HbA1c?",
                                {"mode": "swarm_solo"})
    assert result["status"] == "blocked"
    assert result["adversarial_review"]["verdict"] == "FAIL"
    assert result["adversarial_review_blocked"] is True
    assert result["gate_repair"]["status"] == "no_progress"
    assert result["gate_repair"]["best_revision"] == 0
    assert len(calls["ac"]) == 1
    task_dir = tmp_path / "tasks" / "task-repair-stuck"
    text = (task_dir / "report.md").read_text(encoding="utf-8")
    assert "BAD CLAIM: metformin cured every patient in one week." in text
    assert "still cures" not in text
    session = json.loads((task_dir / "research_session.json").read_text(encoding="utf-8"))
    assert session["synthesis"]["sections"][0]["paragraphs"][0]["text"].startswith(
        "BAD CLAIM: metformin cured")


def test_run_pipeline_gate_repair_leaves_other_artifacts_blocked(tmp_path, monkeypatch):
    _config, calls = _setup_run(
        monkeypatch, tmp_path,
        initial_text="BAD CLAIM: metformin cured every patient in one week.",
        repaired_text="Metformin lowered HbA1c by 1.2 percentage points versus placebo.",
        final_output_is_report=False)
    result = entry.run_pipeline("task-repair-unowned", "Does metformin reduce HbA1c?",
                                {"mode": "swarm_solo"})
    assert result["status"] == "blocked"
    assert result["adversarial_review_blocked"] is True
    assert result["gate_repair"]["status"] == "unavailable"
    assert result["gate_repair"]["reason"] == "reviewed_artifact_not_report"
    assert calls["ac"] == []


def test_run_pipeline_gate_repair_can_be_disabled_and_stays_blocked(tmp_path, monkeypatch):
    _config, calls = _setup_run(
        monkeypatch, tmp_path,
        initial_text="BAD CLAIM: metformin cured every patient in one week.",
        repaired_text="Metformin lowered HbA1c by 1.2 percentage points versus placebo.",
        repair_enabled=False)
    result = entry.run_pipeline("task-repair-off", "Does metformin reduce HbA1c?",
                                {"mode": "swarm_solo"})
    assert result["status"] == "blocked"
    assert result["adversarial_review_blocked"] is True
    assert result["gate_repair"]["status"] == "skipped"
    assert result["gate_repair"]["reason"] == "config_disabled"
    assert calls["ac"] == []


def test_run_pipeline_repairs_content_gate_failure_via_owning_stage(tmp_path,
                                                                    monkeypatch):
    _config, calls = _setup_run(
        monkeypatch, tmp_path,
        initial_text="TODO: insert verified result here.",
        repaired_text=("Metformin lowered HbA1c by 1.2 percentage points versus placebo "
                       "in adults with type 2 diabetes over six months."),
        stub_report=True)
    result = entry.run_pipeline("task-content-repair", "Does metformin reduce HbA1c?",
                                {"mode": "swarm_solo"})
    assert result["gate_repair"]["initial_verdict"] == "FAIL"
    assert result["gate_repair"]["status"] == "passed"
    assert result["gate_repair"]["changed_stages"] == ["synthesis"]
    assert result["status"] == "completed"
    assert result["strategy_lead"]["decision"] == "approve"
    assert len(calls["ac"]) == 1
