"""CHK-94..97: cross-round hygiene (PART 280 §280.13)."""

from __future__ import annotations

from adverge.integrity.cross_round_hygiene import hygiene_gate


def _ws(tmp_path, name, files):
    ws = tmp_path / name
    ws.mkdir()
    for fname, text in files.items():
        (ws / fname).write_text(text)
    return ws


def test_chk94_no_prev_round(tmp_path):
    ws = _ws(tmp_path, "ws", {"a.py": "x = 1"})
    out = hygiene_gate(tmp_path / "t94", ws, None, 0)
    assert out["drift"] is False and (tmp_path / "t94" / "hygiene" / "manifest_round_0.json").exists()


def test_chk95_modified_file_drifts(tmp_path):
    ws = _ws(tmp_path, "ws", {"a.py": "x = 1"})
    task_dir = tmp_path / "t95"
    hygiene_gate(task_dir, ws, None, 0)
    (ws / "a.py").write_text("x = 2")
    out = hygiene_gate(task_dir, ws, 0, 1)
    assert out["drift"] is True and out["diff"]["changed"] == ["a.py"]


def test_chk96_enforce_blocks(tmp_path):
    ws = _ws(tmp_path, "ws", {"a.py": "x = 1"})
    task_dir = tmp_path / "t96"
    hygiene_gate(task_dir, ws, None, 0)
    (ws / "a.py").write_text("x = 2")
    out = hygiene_gate(task_dir, ws, 0, 1, enforce=True)
    assert out["blocked"] is True


def test_chk97_drift_ledger(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ws = _ws(tmp_path, "ws", {"a.py": "x = 1"})
    task_dir = tmp_path / "tasks" / "t97"
    hygiene_gate(task_dir, ws, None, 0)
    (ws / "b.py").write_text("y = 1")
    hygiene_gate(task_dir, ws, 0, 1)
    ledger = tmp_path / "ledger" / "hygiene_drift.jsonl"
    assert ledger.exists() and len(ledger.read_text().splitlines()) == 1
