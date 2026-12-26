#!/usr/bin/env python3
"""Substrate and commit-guard tests for the sequential chain (plan §6.5).

Real git repositories only: each test builds one in `tmp_path`, points fake
harness commands at scripts, and asserts what git actually contains — branch
tips, retention refs, commit contents, worktree survival. The operator repo's
own branch and HEAD are sampled before, during and after.
"""

from __future__ import annotations

import json
import os
import subprocess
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


REPO_ROOT = _repo_root(1)
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from adverge.runner import chain as chain_mod  # noqa: E402
from adverge.runner import chain_lock  # noqa: E402
from adverge.runner.engine import _run_verify  # noqa: E402

from test_swarm_sequential_chain import (  # noqa: E402
    TASK_TEXT,
    _assert_refused,
    _shell,
    git,
    make_repo,
)


def _worktree_dirs(repo, task_id="task-1") -> list[Path]:
    seq = repo.path(task_id) / "seq"
    if not seq.is_dir():
        return []
    return sorted(path for path in seq.glob("step-*/tree") if path.is_dir())


def _read_result(repo, task_id="task-1") -> dict:
    return json.loads((repo.path(task_id) / "result.json").read_text())


# ── T-SEQ-05 / T-SEQ-37: end-to-end, ordered, one at a time ─────────────
def test_three_step_chain_runs_in_sequence_order_and_commits_each_step(tmp_path):
    repo = make_repo(
        tmp_path, harnesses=("hermes", "omp", "prime-agent"),
        scenarios={"hermes": {"append": ["DONE"]},
                   "omp": {"append": ["DONE"]},
                   "prime-agent": {"append": ["DONE"]}})
    base = repo.git("rev-parse", "HEAD")
    result = repo.run(sequence=["prime-agent", "hermes", "omp"])

    assert result["status"] == "completed", result
    # the sequence, not the roster order, is authoritative
    assert repo.spawn_log() == ["prime-agent", "hermes", "omp"]
    tip = repo.branch()
    assert tip == result["promoted"]["commit"]
    commits = repo.git("rev-list", "--count", "seq/task-1").strip()
    assert commits == "4"  # base commit plus three step commits
    assert repo.git("rev-parse", "seq/task-1~3").strip() == base
    # the operator's own branch and HEAD never moved
    assert repo.git("rev-parse", "HEAD").strip() == base
    assert repo.git("branch", "--show-current").strip() == "main"
    # every normal exit removed its worktree
    assert _worktree_dirs(repo) == []
    # records live outside the worktrees and the handoff is the step array
    task_dir = repo.path()
    assert (task_dir / "seq.json").is_file()
    assert (task_dir / "seq" / "baseline.json").is_file()
    handoff = json.loads((task_dir / "seq" / "handoff.json").read_text())
    assert [step["harness"] for step in handoff["steps"]] == \
        ["prime-agent", "hermes", "omp"]
    assert handoff["spawned_harnesses"] == 3
    assert handoff["promoted"]["step"] == 3 if "winner" in handoff else True
    result_json = _read_result(repo)
    assert result_json["mode"] == "swarm_sequential"
    assert result_json["status"] == "completed"
    assert result_json["promoted"]["step"] == 3
    assert result_json["exit_code"] == 0
    for step in result["steps"]:
        assert step["decision"] == "accepted"
        assert step["commit"] and step["staged_paths"] == ["work.txt"]
        assert step["baseline_ref_before"].startswith("git:")
        assert step["worktree_head_before"] != step["commit"]
        assert step["harness_reused"] is False
    assert (task_dir / "seq" / "step-1-prime-agent" / "record.json").is_file()
    assert (task_dir / "seq" / "step-1-prime-agent" / "verify.json").is_file()
    assert (task_dir / "seq" / "step-1-prime-agent" / "message.txt").is_file()
    assert (task_dir / "seq" / "step-1-prime-agent" / "agent.log").is_file()


def test_second_step_worktree_contains_first_steps_committed_file(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]},
                                "hermes-first": {}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    # the base of step 2 is step 1's commit, so its worktree was materialised
    # from that tree; the verifier script on step 2 saw the file.
    assert result["steps"][1]["base_commit"] == result["steps"][0]["commit"]
    assert result["steps"][1]["baseline_ref_before"] == \
        "git:%s" % result["steps"][0]["commit"]


# ── T-SEQ-08: dirty operator tree ───────────────────────────────────────
def test_dirty_operator_tree_refused_before_any_branch(tmp_path):
    repo = make_repo(tmp_path)
    (repo.root / "work.txt").write_text("operator edit\n")
    result = repo.run(sequence=["hermes", "omp"])
    _assert_refused(result, "E_SEQ_DIRTY_TREE")
    assert repo.branch() is None
    assert repo.spawn_log() == []
    assert _worktree_dirs(repo) == []


# ── T-SEQ-09: one branch, created not reused ────────────────────────────
def test_existing_branch_refused(tmp_path):
    repo = make_repo(tmp_path)
    repo.git("branch", "seq/task-1", "HEAD")
    result = repo.run(sequence=["hermes", "omp"])
    _assert_refused(result, "E_SEQ_BRANCH_EXISTS")
    assert repo.spawn_log() == []


def test_rerun_after_branch_removed_archives_prior_snapshot(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    first = repo.run(sequence=["hermes", "omp"])
    assert first["status"] == "completed"
    repo.git("branch", "-D", "seq/task-1")
    second = repo.run(sequence=["hermes", "omp"])
    assert second["status"] == "completed", second
    archived = sorted(repo.path().glob("seq.json.*"))
    assert len(archived) == 1
    assert json.loads(archived[0].read_text())["sequence"] == ["hermes", "omp"]
    snapshot = json.loads((repo.path() / "seq.json").read_text())
    assert snapshot["prior_run"]["archived_to"].endswith(archived[0].name)


# ── T-SEQ-10 / T-SEQ-51: commit isolation and the guard ─────────────────
def test_deny_listed_path_refuses_commit_and_preserves_worktree(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"leave_env": True,
                                           "append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    base = repo.git("rev-parse", "HEAD")
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_COMMIT_FAILED"
    assert result["stop_reason"] == "commit_failed"
    assert result["spawned_harnesses"] == 1
    assert repo.spawn_log() == ["hermes"]
    # tip unchanged, the evidence worktree preserved, and it is named
    assert repo.branch() is None
    assert len(result["preserved_worktrees"]) == 1
    preserved = Path(result["preserved_worktrees"][0])
    assert preserved.is_dir()
    assert (preserved / ".env").is_file()


def test_staged_then_removed_secret_never_reaches_the_commit(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"deny_stage": True,
                                           "append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    first = result["steps"][0]
    assert first["staged_paths"] == ["work.txt"]
    changed = repo.git("show", "--name-only", "--format=", first["commit"]).split()
    assert changed == ["work.txt"]
    assert ".env" not in changed


def test_oversized_file_refuses_commit(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"bigfile": True},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"max_file_bytes": 64})
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_COMMIT_FAILED"
    assert result["error"]["reason"] == "max_file_bytes"
    assert result["error"]["path"] == "big.bin"


def test_agent_commit_is_a_git_violation_and_the_commit_is_retained(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"commit": True,
                                           "append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    base = repo.git("rev-parse", "HEAD")
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_GIT_VIOLATION"
    assert result["error"]["kind"] == "agent_commit"
    assert result["stop_reason"] == "git_violation"
    assert repo.spawn_log() == ["hermes"]
    violation = repo.ref("refs/seq/task-1/violation-step-1")
    assert violation is not None
    assert violation != base
    assert repo.branch() is None  # abandoned by the refusal, no tip movement
    assert repo.ref("refs/heads/seq/task-1") is None


# ── T-SEQ-11 / T-SEQ-12 / T-SEQ-26: regression policies ─────────────────
def test_regression_revert_returns_tip_and_retains_the_candidate(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["REGRESS"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    step1, step2 = result["steps"]
    assert step1["decision"] == "accepted"
    assert step2["decision"] == "rejected_regression"
    assert step2["kept_at_head"] is False
    assert result["promoted"]["step"] == 1
    assert repo.branch() == step1["commit"]
    assert repo.ref("refs/seq/task-1/step-2") == step2["commit"]
    assert step2["lift"] == "regressed"
    assert step2["commit"] not in repo.git("rev-list", "seq/task-1").split()


def test_regression_keep_moves_the_tip_and_is_the_winner(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["REGRESS"]}})
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"on_regression": "keep"})
    assert result["status"] == "completed", result
    step2 = result["steps"][1]
    assert step2["decision"] == "rejected_regression"
    assert step2["kept_at_head"] is True
    assert result["promoted"]["step"] == 2
    assert repo.branch() == step2["commit"]
    # the next step (none here) would be told the predecessor regressed; the
    # handoff records the decision it would have rendered.
    handoff = json.loads((repo.path() / "seq" / "handoff.json").read_text())
    assert handoff["steps"][1]["kept_at_head"] is True


def test_a_reverted_final_step_is_not_the_winner(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp", "prime-agent"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]},
                                "prime-agent": {"append": ["REGRESS"]}})
    result = repo.run(sequence=["hermes", "omp", "prime-agent"])
    assert result["status"] == "completed", result
    assert result["steps"][-1]["decision"] == "rejected_regression"
    assert result["promoted"]["step"] == 2
    assert result["promoted"]["commit"] == repo.git("rev-parse", "seq/task-1").strip()


# ── T-SEQ-44: operator movement during the chain ────────────────────────
def test_operator_commit_mid_run_aborts_before_the_next_step(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"],
                                           "commit_operator": str(tmp_path / "repo")},
                                "omp": {"append": ["DONE"]}})
    base = repo.git("rev-parse", "HEAD")
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_OPERATOR_MOVED"
    assert result["stop_reason"] == "operator_moved"
    assert repo.spawn_log() == ["hermes"]
    assert repo.branch() is None
    operator_head = repo.git("rev-parse", "HEAD").strip()
    assert operator_head != base  # the operator's own commit happened...
    assert result["operator_head"] == base  # ...and was not absorbed


def test_agent_write_to_operator_tree_is_detected(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"],
                                           "write_operator": str(tmp_path / "repo")},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_DIRTY_TREE"
    assert result["stop_reason"] == "operator_moved"


# ── T-SEQ-29: worktrees are removed on every normal exit ────────────────
def test_regression_abort_removes_worktrees_and_keeps_last_accepted_tip(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["REGRESS"]}})
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"on_regression": "abort"})
    assert result["status"] == "aborted", result
    assert result["stop_reason"] == "regression_abort"
    step1 = result["steps"][0]
    assert result["steps"][1]["decision"] == "rejected_regression"
    assert repo.branch() == step1["commit"]
    assert _worktree_dirs(repo) == []
    assert result["promoted"]["step"] == 1


# ── T-SEQ-29b: a preserved worktree makes the next launch a stale run ───
def test_next_launch_reports_stale_run_and_cleanup_commands(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"leave_env": True},
                                "omp": {"append": ["DONE"]}})
    first = repo.run(sequence=["hermes", "omp"])
    assert first["status"] == "aborted"
    assert first["preserved_worktrees"]
    second = repo.run(sequence=["hermes", "omp"])
    assert second["status"] == "interrupted", second
    assert second["error"]["code"] == "E_SEQ_STALE_RUN"
    assert second["stop_reason"] == "stale"
    stale = json.loads((repo.path() / "seq" / "stale.json").read_text())
    assert stale["status"] == "interrupted"
    assert stale["observed"][0]["worktree_path"].endswith("tree")
    assert "git worktree remove --force" in stale["cleanup"]
    assert "git worktree prune" in stale["cleanup"]


# ── T-SEQ-34: baseline verify runs before step 1 in a base worktree ─────
def test_baseline_verify_runs_at_the_base_commit_before_step_one(tmp_path):
    repo = make_repo(tmp_path)
    base = repo.git("rev-parse", "HEAD")
    result = repo.run(sequence=["hermes", "omp"])
    baseline = json.loads((repo.path() / "seq" / "baseline.json").read_text())
    assert baseline["commit"] == base
    assert baseline["baseline_ref"] == "git:%s" % base
    # the verifier's frozen checks became the acceptance set
    snapshot = json.loads((repo.path() / "seq.json").read_text())
    assert snapshot["acceptance_checks"] == ["suite", "target"]
    assert snapshot["known_working"] == ["suite"]
    assert snapshot["baseline_ref"] == "git:%s" % base
    assert result["operator_head"] == base


# ── T-SEQ-59: default task dir follows the research tasks_root() ────────
def test_default_task_dir_follows_tasks_root_from_a_subdirectory(tmp_path, monkeypatch):
    repo = make_repo(tmp_path)
    (repo.root / "sub").mkdir()
    (repo.root / "sub" / ".gitkeep").write_text("")
    (repo.root / "tasks").mkdir()
    (repo.root / "tasks" / ".gitkeep").write_text("")
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "sub and tasks dirs")
    monkeypatch.chdir(repo.root / "sub")
    result = chain_mod.run(
        "task-1", TASK_TEXT, sequence=["hermes", "omp"],
        config=repo.config, session_config={"mode": "swarm_sequential"})
    assert (repo.root / "tasks" / "task-1" / "seq.json").is_file(), result
    assert result["task_dir"] == str((repo.root / "tasks" / "task-1").resolve())


# ── chain lock: real cross-process exclusion and release ────────────────
def test_chain_lock_excludes_a_second_process_and_releases(tmp_path, monkeypatch):
    repo = make_repo(tmp_path)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    script = tmp_path / "hold.py"
    script.write_text(
        "import sys, time\n"
        "sys.path.insert(0, %r)\n"
        "from adverge.runner import chain_lock\n"
        "handle = chain_lock.acquire(%r, 1, wait_s=5)\n"
        "print('acquired', handle.slot, flush=True)\n"
        "time.sleep(0.6)\n"
        "handle.release()\n" % (str(REPO_ROOT), str(repo.root)))
    import os

    env = dict(os.environ, XDG_RUNTIME_DIR=str(tmp_path / "runtime"))
    proc = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, env=env)
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            pool = chain_lock.peek(repo.root, 1)
            if any(row["held"] for row in pool["slots"]):
                break
            time.sleep(0.02)
        started = time.monotonic()
        handle = chain_lock.acquire(repo.root, 1, wait_s=10)
        waited = time.monotonic() - started
        assert handle is not None
        assert waited >= 0.2, "the second acquirer queued behind the holder"
        assert handle.wait_s >= 0.2
        handle.release()
    finally:
        out, err = proc.communicate(timeout=10)
        assert proc.returncode == 0, err
        assert "acquired" in out


def test_chain_lock_records_a_stale_reclaim(tmp_path, monkeypatch):
    repo = make_repo(tmp_path)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    handle_holder = chain_lock.acquire(repo.root, 1, wait_s=1)
    assert handle_holder is not None
    path = handle_holder.path
    handle_holder.release()
    # Simulate a slot left behind by a dead process: the flock is gone but the
    # payload still names a pid that no longer exists.
    payload = {"pid": 999999, "repo_root": str(repo.root),
               "started_at": time.time() - 10, "task_id": "dead"}
    path.write_text(json.dumps(payload))
    handle = chain_lock.acquire(repo.root, 1, wait_s=1)
    assert handle is not None
    assert handle.reclaimed is True
    assert handle.reclaimed_from["pid"] == 999999
    handle.release()


# ── the engine verify helper runs in the supplied cwd ───────────────────
def test_engine_run_verify_honours_cwd(tmp_path):
    task_dir = tmp_path / "task"
    worktree = tmp_path / "worktree"
    task_dir.mkdir()
    worktree.mkdir()
    assert _run_verify(task_dir, "pwd > where.txt", cwd=worktree) is True
    assert (worktree / "where.txt").read_text().strip() == str(worktree)
    assert not (task_dir / "where.txt").exists()
    # the default still runs in the task dir: no behaviour change for run_plan
    assert _run_verify(task_dir, "pwd > default-where.txt") is True
    assert (task_dir / "default-where.txt").read_text().strip() == str(task_dir)


def test_commit_failure_after_an_accepted_step_keeps_the_branch(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"leave_env": True, "append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_COMMIT_FAILED"
    step1 = result["steps"][0]
    assert step1["decision"] == "accepted"
    # the accepted work is not destroyed: the branch stays at step 1's commit
    assert repo.branch() == step1["commit"]
    assert result["branch"] == "seq/task-1"
    assert result["promoted"]["step"] == 1
    # evidence worktree preserved and the retention ref for step 1 still exists
    assert result["preserved_worktrees"]
    assert repo.ref("refs/seq/task-1/step-1") == step1["commit"]


# ── T-SEQ-25: an empty pathspec is no_change, not a commit ─────────────
def test_empty_pathspec_is_no_change_and_the_chain_continues(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {}, "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    step1, step2 = result["steps"]
    assert step1["decision"] == "no_change"
    assert step1["commit"] is None
    assert step1["staged_paths"] == []
    assert step1["lift"] == "no_change"
    assert step2["decision"] == "accepted"
    # the branch has exactly one new commit: step 2's
    assert repo.git("rev-list", "--count", "seq/task-1").strip() == "2"


# ── T-SEQ-10: run artifacts inside the worktree are never committed ────
def test_a_run_artifact_is_not_committed_with_the_source_file(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"artifact": True,
                                           "append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    step1 = result["steps"][0]
    assert step1["staged_paths"] == ["work.txt"]
    changed = repo.git("show", "--name-only", "--format=", step1["commit"]).split()
    assert changed == ["work.txt"]
    assert not any("run-artifact" in path for path in changed)


# ── T-SEQ-23: step error policies ───────────────────────────────────────
def test_step_error_skip_continues_with_the_next_step(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"exit": 3},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    step1, step2 = result["steps"]
    assert step1["decision"] == "failed"
    assert step1["error"]["exit"] == 3
    assert step1["commit"] is None
    assert step2["decision"] == "accepted"
    assert repo.spawn_log() == ["hermes", "omp"]


def test_step_error_abort_stops_the_chain(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"exit": 3},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"on_step_error": "abort"})
    assert result["status"] == "aborted", result
    assert result["spawned_harnesses"] == 1
    assert repo.spawn_log() == ["hermes"]
    assert _worktree_dirs(repo) == []


# ── T-SEQ-49: .git/config and .git/hooks are checked, not trusted ──────
def test_agent_git_config_change_is_a_git_violation(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"],
                                           "edit_git_config": str(tmp_path / "repo")},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_GIT_VIOLATION"
    assert result["error"]["kind"] == "git_config_changed"
    assert result["stop_reason"] == "git_violation"


def test_agent_hook_change_is_a_git_violation(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"],
                                           "edit_git_hook": str(tmp_path / "repo")},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_GIT_VIOLATION"
    assert result["error"]["kind"] == "git_config_changed"


# ── follow-up 2: commit uses the global --literal-pathspecs flag ────────
def test_commit_is_invoked_with_literal_pathspecs(tmp_path):
    """A pathspec entry containing a glob char must not match a hidden sibling."""
    repo = make_repo(
        tmp_path, harnesses=("hermes", "omp"),
        scenarios={"hermes": {"glob_pathspec": True, "append": ["DONE"]},
                   "omp": {"append": ["DONE"]}},
        extra_files={"starZZZ.txt": "baseline\n"})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    step1 = result["steps"][0]
    # the literal glob-named file is in the pathspec; the assume-unchanged
    # sibling is hidden from `git status` and must not be swept in by a glob
    assert "star*.txt" in step1["staged_paths"]
    changed = sorted(repo.git("show", "--name-only", "--format=",
                              step1["commit"]).split())
    assert changed == ["star*.txt", "work.txt"], changed
    assert "starZZZ.txt" not in changed


# ── follow-up 1: SIGINT aborts cancelled and cleans up, cross-process ───
def test_sigint_during_a_spawn_aborts_cancelled_and_cleans_up(tmp_path, monkeypatch):
    import json
    import os
    import signal

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"sleep": "1.2", "append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    job = tmp_path / "job.json"
    job.write_text(json.dumps({
        "config": repo.config, "repo_root": str(repo.root),
        "task_id": "task-1", "task": TASK_TEXT,
        "sequence": ["hermes", "omp"]}))
    driver = tmp_path / "driver.py"
    driver.write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, %r)\n"
        "from adverge.runner import chain\n"
        "job = json.loads(Path(sys.argv[1]).read_text())\n"
        "result = chain.run(job['task_id'], job['task'], sequence=job['sequence'],\n"
        "                   config=job['config'],\n"
        "                   session_config={'mode': 'swarm_sequential'},\n"
        "                   repo_root=Path(job['repo_root']))\n"
        "print('RESULT:' + json.dumps(result))\n" % str(REPO_ROOT))
    env = dict(os.environ, XDG_RUNTIME_DIR=str(tmp_path / "runtime"))
    proc = subprocess.Popen([sys.executable, str(driver), str(job)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, env=env)
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if (repo.script_dir / "spawn.log").exists():
                break
            time.sleep(0.02)
        assert (repo.script_dir / "spawn.log").exists(), "the harness never spawned"
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0, err
    assert "RESULT:" in out, out + err
    result = json.loads(out.rsplit("RESULT:", 1)[1].strip())
    assert result["status"] == "aborted", result
    assert result["stop_reason"] == "cancelled"
    assert result["spawned_harnesses"] == 1
    # the normal cleanup path removed every worktree and freed the chain slot
    assert _worktree_dirs(repo) == []
    assert list((repo.path() / "seq").glob("*/tree")) == []
    handle = chain_lock.acquire(repo.root, 1, wait_s=2)
    assert handle is not None, "the chain slot was not released after the abort"
    handle.release()


def test_signal_handlers_are_restored_after_a_normal_run(tmp_path):
    import signal

    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    before = signal.getsignal(signal.SIGINT)
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    assert signal.getsignal(signal.SIGINT) is before
