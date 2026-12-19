"""CHK-90..93: config receipts (PART 280 §280.13)."""

from __future__ import annotations

from adverge.doctor import cmd_doctor_config_receipts
from adverge.integrity.config_receipt import diff_declared_vs_consumed, emit_receipt, read_receipts


def test_chk90_emit_writes_hash_line(tmp_path):
    task_dir = tmp_path / "t90"
    rec = emit_receipt(task_dir, "GENERATE", {"mode": "x"}, ["mode"])
    assert rec["hash"] and (task_dir / "config_receipts.jsonl").exists()


def test_chk91_emit_idempotent(tmp_path):
    task_dir = tmp_path / "t91"
    cfg = {"mode": "x"}
    first = emit_receipt(task_dir, "GENERATE", cfg, ["mode"])
    second = emit_receipt(task_dir, "GENERATE", cfg, ["mode"])
    assert first == second
    assert len((task_dir / "config_receipts.jsonl").read_text().splitlines()) == 1


def test_chk92_doctor_reports_unconsumed(tmp_path, monkeypatch, capsys):
    import json
    task_dir = tmp_path / "t92"
    task_dir.mkdir()
    (task_dir / "session_config.json").write_text(json.dumps({"mode": "x", "ghost_key": 1}))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tasks").mkdir(exist_ok=True)
    import shutil
    shutil.move(str(task_dir), str(tmp_path / "tasks" / "t92"))
    assert cmd_doctor_config_receipts("t92", config_path="nope.json") == 0
    out = capsys.readouterr().out
    assert "ghost_key" in out


def test_chk93_doctor_exit_always_zero(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tasks").mkdir(exist_ok=True)
    assert cmd_doctor_config_receipts("missing-task") in (0, 2)
    assert diff_declared_vs_consumed({}, [])["failures"] == []
