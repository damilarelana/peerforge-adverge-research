"""Bounded shared blackboard primitive tests."""
from __future__ import annotations

import pytest

from adverge.swarm.blackboard import Blackboard, BlackboardError


def test_message_contract_cursor_and_visibility():
    board = Blackboard("run-1")
    board.post("announce", "a", {"text": "hello"}, correlation_id="c1",
               trace_id="t1", evidence=["e1"])
    board.post("notes", "b", {"text": "private"}, dst="a")
    board.post("notes", "c", {"text": "other"}, dst="b")
    first = board.read("a", limit=1)
    assert first[0]["kind"] == "announce"
    assert first[0]["correlation_id"] == "c1"
    assert first[0]["trace_id"] == "t1"
    assert board.cursor("a") == first[0]["seq"]
    second = board.read("a", limit=10)
    assert [row["kind"] for row in second] == ["notes"]
    assert board.read("a", limit=10) == []
    # a's announce is broadcast, c's note targets b; b's own note targets a.
    assert [row["src"] for row in board.read("b", limit=10)] == ["a", "c"]


def test_unknown_kind_and_blocked_owner_lease():
    board = Blackboard("run-2")
    with pytest.raises(BlackboardError):
        board.post("unknown", "a")
    assert board.claim("a", "task-1", seconds=10, now=100)["ok"] is True
    blocked = board.claim("b", "task-1", seconds=10, now=105)
    assert blocked["ok"] is False and blocked["owner"] == "a"
    assert board.release("b", "task-1") is False
    assert board.release("a", "task-1") is True
    assert board.claim("b", "task-1", seconds=10, now=105)["ok"] is True


def test_control_pause_stop_resume_states():
    board = Blackboard("run-3")
    board.control("lead", "pause", target="*", reason="operator")
    assert board.state_for("a") == "pause"
    board.control("lead", "stop", target="a", reason="limit")
    assert board.state_for("a") == "stop"
    assert board.state_for("b") == "pause"
    board.control("lead", "resume", target="a")
    assert board.state_for("a") == "pause"
    board.control("lead", "resume", target="*")
    assert board.state_for("a") == "run"


def test_bounded_log_and_persistence(tmp_path):
    board = Blackboard("run-4", log_cap=2)
    for i in range(4):
        board.post("notes", "a", {"i": i})
    assert len(board.messages()) == 2
    assert board.summary()["dropped"] == 2
    board.claim("a", "item", seconds=60, now=1)
    board.control("a", "pause", target="*")
    path = tmp_path / "board.json"
    saved = board.save(path)
    assert saved["saved"] is True
    loaded = Blackboard.load(path)
    assert loaded.summary()["seq"] == 5  # four notes + one control entry
    assert loaded.state_for("b") == "pause"
    assert "item" in loaded.leases(now=1)
