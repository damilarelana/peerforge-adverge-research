"""CHK-116: do-not-repropose idempotency (PART 280 §280.13)."""

from __future__ import annotations

from adverge.integrity.do_not_repropose import consult_signal, record_signal


def test_chk116_idempotent(tmp_path):
    first = record_signal(tmp_path, {"a": 1}, "p.py", "leak", "detail")
    second = record_signal(tmp_path, {"a": 1}, "p.py", "leak", "detail")
    assert first == second and first.startswith("DNR-")
    assert len((tmp_path / "ledger" / "do_not_repropose.jsonl").read_text().splitlines()) == 1
    assert consult_signal(tmp_path, {"a": 1}, "p.py", "leak") is True
    assert consult_signal(tmp_path, {"a": 2}, "p.py", "leak") is False
