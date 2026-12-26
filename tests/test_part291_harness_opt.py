"""CHK-346..375 (representative executable subset): PART 291 harness optimization."""
from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _sandbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "adverge" / "skills").mkdir(parents=True)
    return tmp_path


def _skills(tmp_path):
    d = tmp_path / "adverge" / "skills"
    (d / "file_read.json").write_text(json.dumps(
        {"name": "file_read", "description": "read", "schema": "file_read(p)->t"}))
    (d / "web_search.json").write_text(json.dumps(
        {"name": "web_search", "description": "search", "schema": "web_search(q)->h"}))
    return d


def test_context_exact_two_only(tmp_path):
    from adverge.core.skill_registry import assemble_context
    ctx = assemble_context(["file_read", "web_search"], _skills(tmp_path))
    assert "file_read" in ctx and "web_search" in ctx and "git_commit" not in ctx


def test_unknown_skill_fail_closed(tmp_path):
    from adverge.core.skill_registry import assemble_context
    with pytest.raises(ValueError):
        assemble_context(["git_commit"], _skills(tmp_path))


def test_traversal_rejected(tmp_path):
    from adverge.core.skill_registry import load_skill
    with pytest.raises(ValueError):
        load_skill("../evil", _skills(tmp_path))


def test_codeact_success_and_truncate(tmp_path):
    from adverge.tools.code_act import execute_code_act
    r = execute_code_act("print('hi')", tmp_path / "ws")
    assert r["success"] and "hi" in r["stdout"]
    r = execute_code_act("print('x' * 5000)", tmp_path / "ws")
    assert len(r["stdout"]) <= 2000
    assert list((tmp_path / "ws").glob("*.py")) == []


def test_codeact_blocked_import(tmp_path):
    from adverge.tools.code_act import execute_code_act
    r = execute_code_act("import requests", tmp_path / "ws")
    assert not r["success"] and "blocked token" in r["stderr"]


@pytest.mark.slow
def test_codeact_timeout(tmp_path):
    from adverge.tools.code_act import execute_code_act
    r = execute_code_act("import time; time.sleep(35)", tmp_path / "ws")
    assert not r["success"] and "timed out" in r["stderr"]


def test_state_roundtrip_secrets_oversize(tmp_path):
    from adverge.ledger.state_manager import serialize_state, load_state
    bd, lg = tmp_path / "b", tmp_path / "s.jsonl"
    s = serialize_state("a1", 3, {"current_goal": "g", "api_key": "X"}, bd, lg)
    assert s["ok"] is True
    loaded = load_state("a1", 3, bd, lg)
    assert loaded["current_goal"] == "g" and "api_key" not in loaded
    assert load_state("ghost", 9, bd, lg) is None
    assert serialize_state("a", 1, {"current_goal": "z" * 20000}, bd, lg)["ok"] is False


def test_micro_dedup_bound_escalate(tmp_path):
    from adverge.core.micro_correct import record_lesson, constraint_block, should_escalate
    ws = tmp_path / "ws"
    ws.mkdir()
    record_lesson(ws, "Err x", "do y")
    record_lesson(ws, "Err x", "do y")
    assert len(json.loads((ws / "task_context.json").read_text())["lessons"]) == 1
    assert len(constraint_block(ws)) <= 2000
    assert should_escalate(1) is False and should_escalate(2) is True
