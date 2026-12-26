"""The per-call ledger contract, pinned in the research panel.

The research promise is that a stage mode changes the run. The panel already
built its own row list; this suite pins the row shape the audit kernel validates
and the file it reads, so a run cannot claim a mode it did not spend.

Contract: ``mode-audit/CALL-LEDGER-CONTRACT.md`` (``adverge-call-ledger/1``).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
sys.path.insert(0, str(ROOT))

from adverge.retrieval import ac, call_ledger  # noqa: E402

REQUIRED = ("schema", "ts", "task_id", "stage", "mode", "mode_source", "role",
            "route", "provider_id", "model", "calls", "tokens", "usage",
            "usage_source", "latency_ms", "cost", "cost_state", "status")


def _route(role, ident):
    return {"role": role,
            "record": {"id": ident, "model": "m-" + ident, "key_required": False},
            "provider_id": ident, "model": "m-" + ident}


def _synthesize(config, mode):
    routes = [_route("draft-1", "a"), _route("draft-2", "b"), _route("rev", "c")]
    n = ac.stage_modes.CALLS["synthesis"][mode]
    return routes[:n], "model"


def _fake_run(question, records, config, **kwargs):
    return {"status": "ok", "sections": [{"heading": "A", "paragraphs": []}],
            "role": kwargs.get("role"), "provider_id": "p", "model": "m",
            "usage": {"input_tokens": 7, "output_tokens": 5},
            "duration_ms": 11, "cost": {"cost_usd": 0.001, "cost_state": "accounted"},
            "entailment": {"status": "skipped", "judge_calls_made": 0,
                           "judge_panel": []}}


def _run(monkeypatch, tmp_path, mode, *, source="override"):
    monkeypatch.setattr(ac, "resolve_panel", _synthesize)
    monkeypatch.setattr(ac.synthesize, "run", _fake_run)
    return ac.run_panel("q", [], {}, mode=mode, task_dir=tmp_path,
                        mode_source=source, task_id=tmp_path.name)


def _rows(tmp_path):
    path = tmp_path / call_ledger.FILENAME
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_every_row_carries_the_contract_keys(monkeypatch, tmp_path):
    out = _run(monkeypatch, tmp_path, "swarm_convergence")
    rows = _rows(tmp_path)
    assert rows and len(rows) == out["calls_made"]
    for row in rows:
        assert set(REQUIRED) <= set(row), sorted(set(REQUIRED) - set(row))
        assert row["schema"] == call_ledger.SCHEMA
        assert row["stage"] in {"synthesis", "entailment_judge"}
        assert row["mode"] == "swarm_convergence"
        assert row["mode_source"] == "override"
        assert row["route"] == "p/m"
        assert row["tokens"] == {"input": 7, "output": 5, "total": 12}
        assert row["usage_source"] == "provider"
        assert row["cost_state"] == "accounted"
        assert row["cost"] == pytest.approx(0.001)
        assert row["latency_ms"] == 11
        assert row["calls"] == 1


def test_two_modes_change_the_ledger_call_count(monkeypatch, tmp_path):
    solo_dir = tmp_path / "solo"
    conv_dir = tmp_path / "conv"
    solo_dir.mkdir()
    conv_dir.mkdir()
    _run(monkeypatch, solo_dir, "swarm_solo")
    _run(monkeypatch, conv_dir, "swarm_convergence")
    assert len(_rows(solo_dir)) == 1
    assert len(_rows(conv_dir)) == 3
    assert {row["mode"] for row in _rows(solo_dir)} == {"swarm_solo"}
    assert {row["mode"] for row in _rows(conv_dir)} == {"swarm_convergence"}


def test_an_unreported_usage_is_named_not_zeroed(tmp_path):
    row = call_ledger.row(stage="synthesis", mode="swarm_solo",
                          mode_source="global", usage={}, latency_ms=0,
                          task_id="t")
    assert row["tokens"] is None
    assert row["usage"] == {}
    assert row["usage_source"] == "unreported"
    assert row["cost"] is None
    assert row["cost_state"] == "unaccounted"


def test_a_wrong_mode_source_is_normalised_to_default():
    row = call_ledger.row(stage="synthesis", mode="swarm_solo",
                          mode_source="made up")
    assert row["mode_source"] == "default"


def test_no_task_directory_writes_nothing():
    assert call_ledger.write(None, [{"stage": "synthesis"}]) is None
    assert call_ledger.write("/tmp/never-written-by-this-test", []) is None
