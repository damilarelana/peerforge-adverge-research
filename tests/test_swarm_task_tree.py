"""Lead/helper task tree, claims, rollup, reminders and persistence."""
from __future__ import annotations

import pytest

from adverge.swarm.task_tree import TaskBoard, TaskBoardError


def test_roles_enforce_five_table_permissions_and_assignments():
    board = TaskBoard("run-roles", lead="captain")
    board.announce("captain", "prove the 60 statements")
    board.assign("captain", "h1", "statement-1")
    with pytest.raises(TaskBoardError):
        board.announce("h1", "not allowed")
    with pytest.raises(TaskBoardError):
        board.assign("h1", "h2", "statement-2")
    board.assign("captain", "h1", "statement-9", note="moved")
    board.note("h1", "difficulty: feasible")
    board.add_task("h1", "prove lemma")
    latest = board.assignments()
    assert latest["h1"]["target"] == "statement-9"
    assert latest["h1"]["note"] == "moved"
    kinds = board.summary()["board"]["kinds"]
    assert kinds["announce"] == 1
    assert kinds["assign"] == 2
    assert kinds["notes"] == 1
    assert kinds["subtasks"] == 1


def test_split_claim_land_rolls_up_to_root():
    board = TaskBoard("run-tree", lead="lead")
    root = board.add_task("lead", "Prove Langlands-Tunnell")
    children = board.split_task("lead", root["id"], ["area a", "area b"])
    assert len(children) == 2
    assert board.task(root["id"])["state"] == "split"
    ready = board.ready()
    assert [row["id"] for row in ready] == [child["id"] for child in children]

    first = board.claim("h1", children[0]["id"], seconds=30, now=100)
    assert first["ok"] is True
    blocked = board.claim("h2", children[0]["id"], seconds=30, now=101)
    assert blocked["ok"] is False and blocked["reason"] == "leased"
    assert blocked["owner"] == "h1"
    second = board.claim("h2", children[1]["id"], seconds=30, now=101)
    assert second["ok"] is True

    board.land("h1", children[0]["id"], evidence="checked by Lean")
    assert board.task(root["id"])["state"] == "split"
    board.land("h2", children[1]["id"], evidence="checked by Lean")
    assert board.task(root["id"])["state"] == "landed"
    assert board.task(root["id"])["landed_by"] == "h2"
    progress = board.progress()
    assert progress["complete"] is True
    assert progress["percent_landed"] == 100.0
    landed = board.messages(kinds=["landed"])
    assert len(landed) == 3
    assert any(row["payload"].get("rollup") is True for row in landed)


def test_helper_can_split_a_too_large_claimed_task_and_lease_expires():
    board = TaskBoard("run-expire", lead="lead")
    root = board.add_task("lead", "hard statement")
    assert board.claim("h1", root["id"], seconds=10, now=100)["ok"] is True
    children = board.split_task("h1", root["id"], ["part 1", "part 2"])
    assert board.task(root["id"])["state"] == "split"
    assert board.claim("h2", children[0]["id"], seconds=10, now=105)["ok"] is True
    # Lease expiry makes a claimed leaf ready again for another helper.
    assert board.claim("h3", children[0]["id"], seconds=10, now=111)["ok"] is False
    assert board.claim("h3", children[0]["id"], seconds=10, now=116)["ok"] is True
    reopened = board.refresh(now=127)
    assert {row["id"] for row in reopened} == {children[0]["id"]}
    assert {row["id"] for row in board.ready(now=127)} == {
        children[0]["id"], children[1]["id"]}


def test_tree_bounds_and_landed_tasks_are_not_split():
    board = TaskBoard("run-bounds", lead="lead", max_depth=1, max_nodes=5,
                      max_children=2)
    root = board.add_task("lead", "root")
    children = board.split_task("lead", root["id"], ["a", "b"])
    with pytest.raises(TaskBoardError):
        board.split_task("lead", root["id"], ["c"])
    with pytest.raises(TaskBoardError):
        board.split_task("lead", children[0]["id"], ["too deep"])
    board.land("lead", children[0]["id"])
    board.land("lead", children[1]["id"])
    with pytest.raises(TaskBoardError):
        board.split_task("lead", root["id"], ["after landed"])


def test_reminders_are_idempotent_and_bounded_to_budget():
    board = TaskBoard("run-clock", lead="lead")
    assert board.remind(elapsed_s=10, budget_s=100) == []
    first = board.remind(elapsed_s=26, budget_s=100)
    assert len(first) == 1
    assert first[0]["payload"]["reminder"] == "time_remaining"
    assert first[0]["payload"]["threshold"] == 0.25
    assert first[0]["payload"]["remaining_s"] == 74.0
    assert board.remind(elapsed_s=30, budget_s=100) == []
    later = board.remind(elapsed_s=91, budget_s=100)
    assert {row["payload"]["threshold"] for row in later} == {0.5, 0.75, 0.9}
    assert board.reminders_sent() == [
        "0.2500@100.000", "0.5000@100.000", "0.7500@100.000", "0.9000@100.000"]
    with pytest.raises(TaskBoardError):
        board.remind(elapsed_s=1, budget_s=0)
    with pytest.raises(TaskBoardError):
        board.remind(elapsed_s=1, budget_s=10, thresholds=[1.5])
    with pytest.raises(TaskBoardError):
        board.control("helper", "pause")


def test_board_persistence_round_trip(tmp_path):
    board = TaskBoard("run-save", lead="lead")
    root = board.add_task("lead", "root")
    board.split_task("lead", root["id"], ["a", "b"])
    board.claim("h1", board.ready()[0]["id"], seconds=30, now=1)
    board.remind(elapsed_s=60, budget_s=100)
    target = tmp_path / "coordination" / "board.json"
    saved = board.save(target)
    assert saved["saved"] is True
    loaded = TaskBoard.load(target)
    assert loaded.run_id == "run-save"
    assert loaded.progress(now=1)["total"] == 3
    assert loaded.progress(now=1)["split"] == 1
    assert loaded.progress(now=1)["claimed"] == 1
    assert loaded.reminders_sent() == board.reminders_sent()
    assert loaded.assignments() == board.assignments()
    assert len(loaded.ready(now=0)) == 1  # the other child is still leased
    assert len(loaded.messages(kinds=["subtasks"])) == 3
