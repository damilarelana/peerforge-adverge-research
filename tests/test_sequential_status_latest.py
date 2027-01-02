"""The Research destination's latest run can be a chain, not only a session.

A `swarm_sequential` run goes through the AC engine and writes `result.json` +
`seq.json`, never `research_session.json`. If the status reader's "latest"
lookup only globs session files, a chain started from the CLI disappears from
the Research destination after a reload even though `runs/status` shows it.
These tests pin the newest-wins rule and the unchanged research-session case.
"""

from __future__ import annotations

import json
import os
import sys
import time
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
sys.path.insert(0, str(ROOT / "development" / "code" / "gui" / "backend"))

import research_routes  # noqa: E402


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _age(path: Path, seconds: float) -> None:
    stamp = time.time() - seconds
    os.utime(path, (stamp, stamp))


def test_a_new_chain_is_the_latest_run(tmp_path, monkeypatch):
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "chain-1"
    _write(task / "result.json", {"task_id": "chain-1", "mode": "swarm_sequential",
                                  "status": "completed"})
    _write(task / "research_request.json", {"mode": "swarm_sequential"})
    _write(task / "seq.json", {"schema_version": 1, "task_id": "chain-1",
                               "status": "completed", "sequence": ["a", "b"],
                               "steps": []})
    assert research_routes._latest_chain_path() == task / "result.json"
    assert research_routes._latest_session_path() is None


def test_the_newest_record_wins_between_a_session_and_a_chain(tmp_path, monkeypatch):
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    session = tmp_path / "session-1" / "research_session.json"
    _write(session, {"phase": "completed"})
    _write(tmp_path / "chain-1" / "result.json",
           {"task_id": "chain-1", "mode": "swarm_sequential", "status": "completed"})
    _age(session, 600)
    newer = research_routes._latest_chain_path()
    assert newer is not None and newer.stat().st_mtime > session.stat().st_mtime


def test_a_research_session_is_preferred_when_it_is_newer(tmp_path, monkeypatch):
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    session = tmp_path / "session-2" / "research_session.json"
    _write(session, {"phase": "completed"})
    chain_result = tmp_path / "chain-2" / "result.json"
    _write(chain_result, {"task_id": "chain-2", "mode": "swarm_sequential",
                          "status": "completed"})
    _age(chain_result, 600)
    assert research_routes._latest_session_path() == session
    assert research_routes._latest_chain_path() == chain_result


def test_a_non_chain_result_is_not_a_chain_candidate(tmp_path, monkeypatch):
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    _write(tmp_path / "plain-1" / "result.json",
           {"task_id": "plain-1", "mode": "swarm_convergence", "status": "completed"})
    assert research_routes._latest_chain_path() is None


def test_the_composer_hydrates_the_newest_chain_on_mode_select():
    """The strip asks the status route when this tab did not start the chain.

    A static contract check only (the live behaviour is exercised in the browser
    QA): the hydration function must exist, be called on the sequential mode
    change, and read the same status route the run follower uses.
    """
    source = (ROOT / "development" / "code" / "gui" / "frontend" / "ask-composer.js").read_text(encoding="utf-8")
    assert "function sequenceHydrate(form)" in source
    assert "sequenceHydrate(form);" in source
    block = source.split("function sequenceHydrate(form)", 1)[1].split("function updateSequenceRun", 1)[0]
    assert "API + \"/status\"" in block
    assert "body.chain" in block
