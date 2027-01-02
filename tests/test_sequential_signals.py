#!/usr/bin/env python3
"""Child-process SIGINT/SIGTERM integration test for `swarm_sequential` (§6.5 rule 7).

This is the observable-behaviour test the plan asks for, not a unit test of the
handler: it runs a **real** chain in a subprocess — a temporary git repository
as the operator tree, a fake harness shell script that edits the worktree and
then sleeps, the production CLI entry (`python3 -m peerforge.cli research run
--mode swarm_sequential --sequence ...`) with `PYTHONPATH` pointing at this
repository and `cwd` at the temporary repository — waits until the step is
actually running, then sends the signal to the child's **process group**.

It asserts the persisted contract, not the handler's internals:

* the child exits (non-zero; an aborted chain is exit 1);
* `result.json` / the CLI payload carry `status: aborted` and
  `stop_reason: "cancelled"` (the terminal record, not a guess);
* the step record shows the spawn happened and the abort was taken at a safe
  point (the step was not committed);
* no `tasks/<id>/seq/step-*/tree` worktree survives, and `git worktree list`
  has no chain worktree left behind;
* the chain lock slot under `${XDG_RUNTIME_DIR}/peerforge-chain-locks/` is not
  held: a second acquisition succeeds.

A second test covers the other half of the documented signal contract: a hard
kill (SIGKILL) leaves the run's worktree behind, and a relaunch on the same task
id writes `seq/stale.json` and refuses with `E_SEQ_STALE_RUN` plus the exact
cleanup commands. SIGINT is the new integration path; the hard-kill test keeps
the "stale run refuses with cleanup" sentence in the docs honest.

The fake harness never calls a model and never uses the network. The fake
commands and the config live *outside* the operator tree so the launch's
"operator tree is clean" precondition holds; the worktree is the only thing the
harness edits.
"""
from __future__ import annotations

import json
import os
import shlex
import signal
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


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.runner import chain_lock  # noqa: E402

TASK_TEXT = "Improve the artifact, preserving what already works."
#: Long enough that the signal arrives while the step is running; the chain's
#: own step timeout (3 s, configured below) bounds the spawn after the signal.
SLEEP_S = 8
STEP_TIMEOUT_S = 3
SIGNAL_TIMEOUT_S = 90


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=str(repo), capture_output=True,
                          text=True, timeout=60)
    if check:
        assert proc.returncode == 0, (args, proc.stdout, proc.stderr)
    return proc


def _rev(repo: Path, ref: str = "HEAD") -> str:
    return _git(repo, "rev-parse", ref).stdout.strip()


def _build_operator(tmp_path: Path) -> dict:
    """A real git repo as the operator tree, plus the out-of-tree fixtures."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "seq-signals@example.invalid")
    _git(repo, "config", "user.name", "SEQ Signals")
    # tasks/ is gitignored in the real tree; without it the chain's own records
    # would make the operator tree dirty and the launch would refuse.
    (repo / ".gitignore").write_text("tasks/\n", encoding="utf-8")
    (repo / "work.txt").write_text("baseline\n", encoding="utf-8")
    (repo / "task.md").write_text(TASK_TEXT + "\n", encoding="utf-8")

    marker = tmp_path / "started.marker"
    harness = tmp_path / "fake-harness.sh"
    harness.write_text(
        "#!/bin/sh\n"
        "set -u\n"
        "printf 'DONE\\n' >> work.txt\n"
        "printf 'started\\n' > %s\n"
        "sleep %d\n" % (shlex.quote(str(marker)), SLEEP_S),
        encoding="utf-8")
    harness.chmod(0o755)
    (repo / "agents.yaml").write_text(json.dumps({"agents": [
        {"id": "hermes-agent", "harness": "hermes",
         "command": ["/bin/sh", str(harness)],
         "api_backend": "", "api_base": ""},
        {"id": "omp-agent", "harness": "omp",
         "command": ["/bin/sh", str(harness)],
         "api_backend": "", "api_base": ""},
    ]}, indent=2), encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({
        # The v9.6 dispatch gate is not part of this test; keep it from walking
        # an architecture manifest that the temporary repository does not have.
        "architecture_gate": False,
        "modes": {"swarm_sequential": {
            "step_timeout_s": STEP_TIMEOUT_S,
            "chain_timeout_s": 120,
        }},
    }, indent=2), encoding="utf-8")
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    return {"repo": repo, "marker": marker, "config": config,
            "runtime": runtime, "base": _rev(repo)}


def _child_env(fixture: dict) -> dict:
    env = dict(os.environ)
    existing = env.get("PYTHONPATH") or ""
    env["PYTHONPATH"] = str(ROOT) + (
        os.pathsep + existing if existing else "")
    env["ADVERGE_CONFIG"] = str(fixture["config"])
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["XDG_RUNTIME_DIR"] = str(fixture["runtime"])
    # The lock directory is per repository key; a stale value inherited from
    # the operator's shell would make the release assertion read a different
    # pool from the child.
    env.pop("PYTEST_CURRENT_TEST", None)
    return env


def _chain_command(*extra: str) -> list:
    return [sys.executable, "-m", "peerforge.cli", "research", "run",
            "--file", "task.md", "--mode", "swarm_sequential",
            "--sequence", "hermes,omp", "--json", *extra]


def _spawn(fixture: dict, *extra: str) -> subprocess.Popen:
    return subprocess.Popen(
        _chain_command(*extra), cwd=str(fixture["repo"]),
        env=_child_env(fixture), start_new_session=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _wait_until_running(proc: subprocess.Popen, fixture: dict) -> None:
    """Block until the fake harness is inside the step, or fail with evidence."""
    deadline = time.monotonic() + SIGNAL_TIMEOUT_S
    while time.monotonic() < deadline:
        if fixture["marker"].exists():
            return
        if proc.poll() is not None:
            break
        time.sleep(0.05)
    out, err = _reap(proc)
    pytest.fail("the chain never reached a running step: rc=%r\nstdout:\n%s\n"
                "stderr:\n%s" % (proc.returncode, out, err))


def _reap(proc: subprocess.Popen, timeout: float = SIGNAL_TIMEOUT_S):
    try:
        return proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        return proc.communicate()


def _task_dir(fixture: dict) -> Path:
    dirs = [path for path in (fixture["repo"] / "tasks").iterdir()
            if path.is_dir()]
    assert len(dirs) == 1, "expected exactly one task directory: %r" % dirs
    return dirs[0]


def _assert_lock_released(fixture: dict) -> None:
    repo = fixture["repo"]
    slot = chain_lock.slot_path(repo, 1)
    expected = (fixture["runtime"] / "peerforge-chain-locks"
                / chain_lock.repo_key(repo) / "slot-1.lock")
    assert slot == expected, (slot, expected)
    assert slot.is_file(), "the chain never created its lock slot at %s" % slot
    peek = chain_lock.peek(repo, 1)
    assert peek["slots"][0]["held"] is False, peek
    handle = chain_lock.acquire(repo, 1, task_id="second-acquisition-after-signal",
                                wait_s=0)
    assert handle is not None, "the chain lock slot is still held after the exit"
    handle.release()


@pytest.mark.parametrize("signum", [signal.SIGINT, signal.SIGTERM],
                         ids=["sigint", "sigterm"])
def test_signal_aborts_at_a_safe_boundary_cleans_up_and_releases_the_lock(
        tmp_path, monkeypatch, signum):
    fixture = _build_operator(tmp_path)
    # The lock pool path is read from XDG_RUNTIME_DIR in both processes; pin it
    # for this test process too, or the "not held" assertion would read the
    # operator's real runtime directory instead of the child's tmpdir.
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(fixture["runtime"]))
    repo = fixture["repo"]
    base = fixture["base"]
    proc = _spawn(fixture)
    try:
        _wait_until_running(proc, fixture)
        # The workspace landed: send the signal to the child's process group,
        # exactly as a Ctrl-C at the terminal would.
        os.killpg(proc.pid, signum)
        out, err = _reap(proc)
    finally:
        if proc.poll() is None:  # pragma: no cover - a hung child must not leak
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()

    # ── the child exits, with the chain's aborted exit code (never a signal
    # death: the handler owns SIGINT/SIGTERM during the run). ──
    assert proc.returncode == 1, (proc.returncode, out, err)
    payload = json.loads(out)
    assert payload["status"] == "aborted", payload
    assert payload["stop_reason"] == "cancelled", payload
    assert payload["spawned_harnesses"] == 1, payload

    # ── the persisted terminal record says the same thing ──
    task_dir = _task_dir(fixture)
    result = json.loads((task_dir / "result.json").read_text(encoding="utf-8"))
    assert result["status"] == "aborted", result
    assert result["stop_reason"] == "cancelled", result
    steps = result["steps"]
    assert len(steps) == 1 and steps[0]["spawned"] is True, steps
    assert steps[0]["decision"] == "failed", steps
    assert "cancelled by signal %d" % signum in steps[0]["error"]["message"]
    # The abort was taken at a safe point: the step was not committed.
    assert steps[0]["commit"] is None, steps[0]
    # A clean signal abort is not a stale run.
    assert not (task_dir / "seq" / "stale.json").exists()

    # ── no per-step worktree survives ──
    assert list((task_dir / "seq").glob("step-*/tree")) == []
    worktree_list = _git(repo, "worktree", "list", "--porcelain").stdout
    assert "seq/step-" not in worktree_list, worktree_list

    # ── the operator's branch never moved ──
    assert _rev(repo) == base
    assert _git(repo, "rev-list", "--count", "HEAD").stdout.strip() == "1"

    # ── the cross-process chain slot is released ──
    _assert_lock_released(fixture)


def test_hard_kill_leaves_a_stale_run_that_refuses_with_cleanup(tmp_path,
                                                                monkeypatch):
    """SIGKILL cannot run cleanup: the relaunch must refuse with the commands.

    This pins the documented companion statement: a clean signal aborts at a
    safe point, while a hard kill leaves the step worktree behind and the next
    launch on the same task id refuses `E_SEQ_STALE_RUN` — it does not silently
    resume or overwrite the evidence.
    """
    fixture = _build_operator(tmp_path)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(fixture["runtime"]))
    proc = _spawn(fixture)
    try:
        _wait_until_running(proc, fixture)
        os.killpg(proc.pid, signal.SIGKILL)
        _reap(proc)
    finally:
        if proc.poll() is None:  # pragma: no cover
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
    assert proc.returncode == -signal.SIGKILL

    task_dir = _task_dir(fixture)
    task_id = task_dir.name
    survivors = list((task_dir / "seq").glob("step-*/tree"))
    assert survivors and all(path.is_dir() for path in survivors), survivors

    # Relaunch on the *same* task id: the stale worktree is refused, not taken.
    relaunch = _spawn(fixture, "--task-id", task_id)
    out, err = _reap(relaunch)
    assert relaunch.returncode == 1, (relaunch.returncode, out, err)
    payload = json.loads(out)
    assert payload["status"] == "interrupted", payload
    assert payload["stop_reason"] == "stale", payload
    assert payload["error"]["code"] == "E_SEQ_STALE_RUN", payload
    assert payload["spawned_harnesses"] == 0, payload

    stale_path = task_dir / "seq" / "stale.json"
    stale = json.loads(stale_path.read_text(encoding="utf-8"))
    assert stale["status"] == "interrupted"
    assert stale["stop_reason"] == "stale"
    assert [row["worktree_path"] for row in stale["observed"]] == \
        [str(path) for path in survivors]
    # The record carries the exact cleanup commands, not a vague instruction.
    assert "git worktree remove --force" in stale["cleanup"]
    assert "git worktree prune" in stale["cleanup"]
    assert "git branch -D seq/%s" % task_id in stale["cleanup"]

    _assert_lock_released(fixture)
