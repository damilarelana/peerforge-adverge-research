"""CHK-113..115: isolation probe + contract drift (PART 280 §280.13)."""

from __future__ import annotations

from pathlib import Path

from adverge.doctor import check_phase_instruction_isolation, cmd_doctor_enforcement_contract


def test_chk113_planted_keyword_found(tmp_path):
    ws = tmp_path / "workspace_x_gen_0"
    ws.mkdir()
    (ws / "prompt.md").write_text("Do GENERATE. Note CRITIQUE comes later.")
    out = check_phase_instruction_isolation(tmp_path)
    assert out["passed"] is False and out["findings"][0]["forbidden"] == "CRITIQUE"


def test_chk114_contract_in_sync():
    assert cmd_doctor_enforcement_contract() == 0


def test_chk115_drift_detected(tmp_path):
    code = tmp_path / "adverge"
    code.mkdir()
    (code / "m.py").write_text("# probe\nINV-4831\n")
    doc = tmp_path / "doc.md"
    doc.write_text("## Runtime-enforced\n\n- Gate (INV-4821..4823).\n\n## Other\n")
    assert cmd_doctor_enforcement_contract(doc_path=str(doc), root=str(code)) == 1
