"""Two-lead separation: strategy/publication approval boundary."""
import hashlib
import json

from adverge.pipeline import strategy_lead


SUBSTANTIVE_OUTPUT = (
    "# Verified result\n\n"
    "Metformin lowered HbA1c by 1.2 percentage points versus placebo in adults "
    "with type 2 diabetes over six months [1]. The trial record and the audit "
    "note were reviewed, and the verification result was recorded for publication.\n\n"
    "| Measure | Result |\n|---|---:|\n| HbA1c change | 1.2 percentage points |\n\n"
    "Source: [1] https://example.test/a\n"
)


def _receipt_for(path, verdict="PASS"):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "verdict": verdict,
        "artifact": {"path": str(path), "name": path.name, "sha256": digest},
    }


def test_incomplete_gate_cannot_be_promoted(tmp_path):
    path = tmp_path / "output.md"
    path.write_text("candidate", encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "FAIL")}
    out = strategy_lead.apply_strategy_lead(
        "task-1", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "hold"
    assert out["promotion"]["approved"] is False
    assert out["status"] == "blocked"
    saved = json.loads((tmp_path / "strategy_lead.json").read_text())
    assert saved["status"] == "held"


def test_passing_gate_is_approved_by_separate_lead(tmp_path):
    path = tmp_path / "output.md"
    path.write_text(SUBSTANTIVE_OUTPUT, encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS_WITH_NOTES")}
    out = strategy_lead.apply_strategy_lead(
        "task-2", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "approve"
    assert out["promotion"]["approved"] is True
    assert out["strategy_lead"]["lead"] == "strategy_publication"


def test_artifact_changed_after_gate_is_held(tmp_path):
    path = tmp_path / "output.md"
    path.write_text("original", encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS")}
    path.write_text("tampered after gate", encoding="utf-8")
    out = strategy_lead.apply_strategy_lead(
        "task-3", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "hold"
    assert out["promotion"]["approved"] is False
    assert any(b.get("code") == "STRATEGY_LEAD_HOLD"
               for b in out.get("blockers") or [])


def test_skipped_gate_records_not_gated_without_blocking(tmp_path):
    result = {"status": "completed",
              "adversarial_review": {"status": "skipped", "reason": "config_disabled"}}
    out = strategy_lead.apply_strategy_lead(
        "task-4", result, task_dir=tmp_path)
    assert out["strategy_lead"]["status"] == "not_gated"
    assert out["promotion"]["approved"] is False
    assert out["status"] == "completed"


def test_pass_without_artifact_hash_is_held(tmp_path):
    result = {"status": "completed", "adversarial_review": {"verdict": "PASS"}}
    out = strategy_lead.apply_strategy_lead(
        "task-4b", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "hold"
    assert out["promotion"]["approved"] is False
    assert out["status"] == "blocked"


def test_empty_artifact_is_not_promoted(tmp_path):
    path = tmp_path / "empty.md"
    path.write_text("   \n", encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS")}
    out = strategy_lead.apply_strategy_lead(
        "task-4c", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "hold"
    assert out["promotion"]["approved"] is False


def test_strategy_charter_and_mailbox_surround_the_run(tmp_path):
    charter = strategy_lead.open_strategy_charter(
        "task-5", "verify the result",
        config={
            "adversarial_gate": {"repair": {"max_rounds": 3}},
            "limits": {"time_limit_s": 120},
            "loop": {"max_rounds": 7},
        },
        task_dir=tmp_path)
    assert charter["written_before_dispatch"] is True
    assert charter["lead"] == "strategy_publication"
    assert charter["stopping_conditions"]["max_repair_rounds"] == 3
    assert charter["stopping_conditions"]["max_rounds"] == 7
    assert charter["stopping_conditions"]["human_contact"] == "strategy_lead_only"
    assert (tmp_path / "strategy_charter.json").is_file()

    path = tmp_path / "output.md"
    path.write_text(SUBSTANTIVE_OUTPUT, encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS")}
    out = strategy_lead.apply_strategy_lead(
        "task-5", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "approve"
    assert out["strategy_lead"]["charter_present"] is True
    mailbox = strategy_lead.read_mailbox(tmp_path)
    kinds = [row["kind"] for row in mailbox]
    assert kinds[0] == "charter"
    assert "gate_result" in kinds
    assert kinds[-1] == "decision"
    assert mailbox[-1]["sender"] == "strategy_publication"
    assert out["strategy_lead"]["mailbox_count"] == len(mailbox)


def test_stub_candidate_is_held_by_substantive_evidence(tmp_path):
    path = tmp_path / "output.md"
    path.write_text("verified candidate", encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS")}
    out = strategy_lead.apply_strategy_lead(
        "task-6", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "hold"
    assert out["strategy_lead"]["substantive_evidence"]["status"] == "fail"
    assert out["promotion"]["approved"] is False
    assert out["status"] == "blocked"
    assert any(b.get("code") == "SUBSTANTIVE_EVIDENCE_HOLD"
               for b in out.get("blockers") or [])


def test_no_research_placeholder_is_held(tmp_path):
    path = tmp_path / "output.md"
    path.write_text("No research was performed. No results found.", encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS")}
    out = strategy_lead.apply_strategy_lead(
        "task-7", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "hold"
    assert out["strategy_lead"]["substantive_evidence"]["status"] == "fail"
    assert any("no research" in r.lower()
               for r in out["strategy_lead"]["substantive_evidence"]["reasons"])


def test_substantive_report_with_citations_is_approved(tmp_path):
    path = tmp_path / "output.md"
    path.write_text(SUBSTANTIVE_OUTPUT, encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS_WITH_NOTES")}
    out = strategy_lead.apply_strategy_lead(
        "task-8", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "approve"
    assert out["strategy_lead"]["substantive_evidence"]["status"] == "pass"
    assert out["strategy_lead"]["substantive_evidence"]["metrics"]["citations"] >= 1


def test_code_artifact_with_test_file_is_approved(tmp_path):
    path = tmp_path / "solution.py"
    path.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (tmp_path / "test_solution.py").write_text(
        "from solution import add\n\ndef test_add():\n    assert add(1, 2) == 3\n",
        encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS")}
    out = strategy_lead.apply_strategy_lead(
        "task-9", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "approve"
    assert out["strategy_lead"]["substantive_evidence"]["metrics"]["kind"] == "code"


def test_negative_result_with_citation_is_allowed(tmp_path):
    path = tmp_path / "output.md"
    path.write_text(
        "# Search result\n\n"
        "No results were found for the exact phrase in the indexed trial corpus [1]. "
        "The query, date range, and excluded databases were recorded in the audit "
        "log so the negative result can be reproduced.\n\n"
        "Source: [1] https://example.test/search-audit\n",
        encoding="utf-8",
    )
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS")}
    out = strategy_lead.apply_strategy_lead(
        "task-10", result, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "approve"
    assert out["strategy_lead"]["substantive_evidence"]["status"] == "pass"


def test_substantive_evidence_can_be_disabled_by_config(tmp_path):
    path = tmp_path / "output.md"
    path.write_text("verified candidate", encoding="utf-8")
    result = {"status": "completed", "final_output": str(path),
              "adversarial_review": _receipt_for(path, "PASS")}
    out = strategy_lead.apply_strategy_lead(
        "task-11", result, task_dir=tmp_path,
        config={"strategy_lead": {"substantive_evidence": {"enabled": False}}})
    assert out["strategy_lead"]["decision"] == "approve"
    assert out["strategy_lead"]["substantive_evidence"]["status"] == "disabled"
