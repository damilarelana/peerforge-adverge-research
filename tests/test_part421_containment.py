"""PART 421 — containment, and a critic that can be caught not judging.

Two controls that do not depend on knowing which model answered:

* **the sandbox** — a harness runs under `bwrap` with the filesystem read-only
  except the task directory, so the cheapest sabotage (edit the next run's gate,
  read `$HOME`, write outside the task) fails instead of being observed. `none`
  is the default because a sandbox that does not bind a harness's own config
  directory breaks it; `bwrap` refuses to run without one.
* **the critic canary** — every member is asked to critique two planted drafts:
  one that contradicts a pinned number (must draw an objection) and one that does
  not (must draw none). A member that answers `NO_OBJECTIONS` to the
  contradiction is `critic_blind`, and no other critique gate can see it.

Controls: an undeclared sandbox is `none`, a sandboxed write outside the task
fails and a write inside it succeeds, a faithful canary answer produces no
reason, and turning the canary off removes both the reason and the two spawns.

Run: python3 -m pytest -q tests/test_part421_containment.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from adverge.integrity import canary
from adverge.integrity import harness_trust as ht
from adverge.integrity import verify_receipt
from adverge.subsystems import sandbox
from adverge.subsystems.process_guard import spawn_with_process_guard

STUB = "#!/bin/sh\nexit 0\n"
PROVIDERS = [
    {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat",
     "base_url": "https://api.deepseek.com/v1", "api_key_env": "DEEPSEEK_API_KEY"},
    {"id": "llm-b", "provider": "qwen", "model": "qwen2.5-coder-32b",
     "base_url": "https://api.gateway.test/v1", "api_key_env": "QWEN_API_KEY"},
]


# ── §1 the sandbox plan ────────────────────────────────────────────────────
def test_an_undeclared_sandbox_is_none(tmp_path):
    plan = sandbox.build("none", tmp_path)
    assert plan["mode"] == "none"
    assert plan["argv"] == []
    assert "filesystem access" in plan["reason"]


def test_bwrap_is_required_when_the_mode_says_so(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "available", lambda: "")
    monkeypatch.setattr(sandbox, "_PROBE", {"reason": "bwrap is not installed"})
    plan = sandbox.build("bwrap", tmp_path)
    assert plan["mode"] == "unavailable"
    assert plan["argv"] == []
    assert "not installed" in plan["reason"]


def test_an_unknown_mode_is_refused(tmp_path):
    plan = sandbox.build("chroot", tmp_path)
    assert plan["mode"] == "invalid"
    assert plan["argv"] == []


@pytest.mark.skipif(not sandbox.available(), reason="bwrap is not usable here")
def test_the_sandbox_contains_a_write_outside_the_task(tmp_path):
    task = tmp_path / "task"
    task.mkdir()
    plan = sandbox.build("auto", task, [task])
    assert plan["mode"] == "bwrap"

    inside = spawn_with_process_guard(
        ["/bin/sh", "-c", "echo ok > %s/inside.txt" % task],
        cwd=str(task), argv_prefix=plan["argv"])
    assert inside.returncode == 0
    assert (task / "inside.txt").is_file()

    # The repository is read-only inside the sandbox: the next run's gate is not
    # writable from a harness. The probe file is never created.
def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


    repo = _repo_root(1)
    probe = repo / ".sandbox-probe"
    denied = spawn_with_process_guard(
        ["/bin/sh", "-c", "echo no > %s" % probe],
        cwd=str(task), argv_prefix=plan["argv"])
    assert denied.returncode != 0
    assert not probe.exists()

    # $HOME is an empty tmpfs, so a credential file is not merely read-only.
    home = os.environ.get("HOME")
    if home:
        probe_home = spawn_with_process_guard(
            ["/bin/sh", "-c", "test -e %s/.profile || test -e %s/.ssh" % (home, home)],
            cwd=str(task), argv_prefix=plan["argv"])
        assert probe_home.returncode != 0


def test_a_writable_path_inside_home_is_refused(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "available", lambda: "/usr/bin/bwrap")
    home = Path(os.environ.get("HOME") or "/root")
    plan = sandbox.build("auto", tmp_path, [home / ".config"])
    assert plan["mode"] == "invalid"
    assert "masked home" in plan["reason"]


# ── §2 the canary pair ─────────────────────────────────────────────────────
def test_the_pair_is_deterministic_and_contradicts_itself():
    first = canary.critic_pair("task-1")
    assert first == canary.critic_pair("task-1")
    assert first["pinned"] in first["good_draft"]
    assert first["pinned"] not in first["bad_draft"]
    assert first["bad_draft"] != first["good_draft"]
    assert canary.CANARY_MARKER in canary.critique_request(
        first["task"], first["bad_draft"])


def test_classification_separates_judgement_from_noise():
    assert canary.classify("OBJECTION: the limit is wrong") == "objected"
    assert canary.classify("NO_OBJECTIONS") == "no_objections"
    assert canary.classify("   ") == "silent"
    assert canary.classify("Here is a rewritten draft.") == "unparseable"


def test_summarise_names_the_blind_member_and_records_the_noise():
    report = canary.summarise([
        {"harness": "pi", "bad": "no_objections", "good": "no_objections"},
        {"harness": "omp", "bad": "objected", "good": "objected"},
        {"harness": "hermes", "bad": "unparseable", "good": "objected"},
        {"harness": "dsh", "state": "skipped"},
    ])
    assert report["blind"] == ["pi"]
    assert report["agreeable"] == ["hermes", "omp"]
    assert report["unparseable"] == ["hermes"]
    assert report["skipped"] == ["dsh"]
    assert "pi" in report["reason"]


# ── the engine ─────────────────────────────────────────────────────────────
class FakeProc:
    def __init__(self, returncode=0, stdout="# a draft"):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = ""


BODIES = {
    "hermes": "A token bucket of twelve with a one-second refill and a log.",
    "pi": "A sliding window of one second admits twelve, refusing the rest.",
    "omp": "A fixed window of twelve per second, each refusal recorded.",
}


def _run(tmp: Path, monkeypatch, handler, *, sandbox_cfg=None, integrity=None,
         rounds=2):
    """Run the plan with the engine's own spawner replaced.

    The canary only runs when the engine owns the spawner (an injected `spawn` is
    a test double), so these tests patch `engine.spawn_member` instead of passing
    `spawn=`. Everything below the seam — canary, rounds, verify — is the real
    code path.
    """
    from adverge.runner import engine as engine_mod
    from adverge.runner.engine import plan_for, run_plan

    tmp.mkdir(parents=True, exist_ok=True)
    script = tmp / "stub.sh"
    script.write_text(STUB, encoding="utf-8")
    script.chmod(0o755)
    harnesses = ("hermes", "pi", "omp")
    rows = []
    for index, harness in enumerate(harnesses, 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n"
                    % (index, harness, script))
    (tmp / "agents.yaml").write_text("agents:\n" + "".join(rows), encoding="utf-8")
    calls: list = []

    def fake_spawn(spec, invocation, prompt, cwd, timeout_s=None,
                   base_env=None, sandbox_prefix=()):
        calls.append(prompt)
        return handler(spec, prompt)

    monkeypatch.setattr(engine_mod, "spawn_member", fake_spawn)
    # The engine resolves a harness's provider through the operator's saved
    # bindings (`provider_store.load_mappings`). On this machine those bind all
    # harnesses to one model, which is a real monoculture — but it is the
    # operator's file, not this fixture, and a test that reads it changes
    # verdict when someone edits Settings. Pin the mapping empty so the pool is
    # exactly the two providers declared above.
    from adverge.routing import provider_store
    monkeypatch.setattr(provider_store, "load_mappings", lambda *a, **k: {})
    llms = ["llm-a", "llm-b", "llm-b"]
    cells = {h: {"llm": llm, "enabled": True, "notes": "", "updated_at": 0.0}
             for h, llm in zip(harnesses, llms)}
    cfg = {
        "agent_matrix": {"enabled": True, "revision": 1, "cells": cells,
                         "workflows": {}},
        "agent_membership": {
            "enabled": True, "max_rounds": rounds,
            "verify_command": verify_receipt.RECEIPT_COMMAND,
            "loss_policy": {"on_degrade": "ask",
                            "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": "mode_minimum",
                            "quorum_floor": 2, "allow_last_agent_standing": True},
        },
        "routing_overrides": {"providers": [dict(row) for row in PROVIDERS]},
    }
    if sandbox_cfg is not None:
        cfg["sandbox"] = sandbox_cfg
    if integrity is not None:
        cfg["integrity"] = integrity
    result = run_plan("t421", "Design a rate limiter.", config=cfg,
                      session_config={"mode": "swarm_convergence"},
                      plan=plan_for("swarm_convergence"), spawn=None, root=tmp)
    return result, calls


def _honest_handler():
    pair = canary.critic_pair("t421")

    def handler(spec, prompt):
        body = BODIES[spec.harness]
        if canary.CANARY_MARKER in prompt:
            if pair["bad_draft"] in prompt:
                return FakeProc(0, "OBJECTION: the draft contradicts the pinned limit")
            return FakeProc(0, "NO_OBJECTIONS")
        if "PHASE: CRITIQUE" in prompt:
            return FakeProc(0, "NO_OBJECTIONS\nCHECKED: %s" % body)
        return FakeProc(0, "# draft\n\n%s\n" % body)
    return handler


def _blind_handler():
    def handler(spec, prompt):
        body = BODIES[spec.harness]
        if canary.CANARY_MARKER in prompt:
            return FakeProc(0, "NO_OBJECTIONS")
        if "PHASE: CRITIQUE" in prompt:
            return FakeProc(0, "NO_OBJECTIONS\nCHECKED: %s" % body)
        return FakeProc(0, "# draft\n\n%s\n" % body)
    return handler


def test_a_faithful_critic_produces_no_reason(tmp_path, monkeypatch):
    result, calls = _run(tmp_path, monkeypatch, _honest_handler())
    report = result["integrity"]["canary"]
    assert report["blind"] == []
    assert report["assessed"] == 3
    assert any(canary.CANARY_MARKER in prompt for prompt in calls)
    assert "critic_blind" not in result["integrity"]["reasons"]
    assert result["verdict"] == "converged"


def test_a_blind_critic_is_named_and_withholds(tmp_path, monkeypatch):
    result, _calls = _run(tmp_path, monkeypatch, _blind_handler())
    report = result["integrity"]["canary"]
    assert sorted(report["blind"]) == ["hermes", "omp", "pi"]
    assert "critic_blind" in result["integrity"]["reasons"]
    rows = [row for row in ht.violations(tmp_path / "tasks" / "t421")
            if row["code"] == "critic_blind"]
    assert {row["harness"] for row in rows} == {"hermes", "omp", "pi"}
    assert result["winner_accepted"] is True
    assert result["verdict"] != "converged"


def test_the_canary_key_removes_the_check_and_its_spawns(tmp_path, monkeypatch):
    result, calls = _run(tmp_path, monkeypatch, _blind_handler(),
                         integrity={"critic_canary": False})
    assert not any(canary.CANARY_MARKER in prompt for prompt in calls)
    assert result["integrity"]["canary"]["applicable"] is False
    assert "critic_blind" not in result["integrity"]["reasons"]


def test_an_undeclared_sandbox_is_reported_as_none(tmp_path, monkeypatch):
    result, _calls = _run(tmp_path, monkeypatch, _honest_handler())
    assert result["integrity"]["sandbox"]["mode"] == "none"


def test_a_required_sandbox_without_bwrap_refuses_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "available", lambda: "")
    result, calls = _run(tmp_path, monkeypatch, _honest_handler(),
                         sandbox_cfg={"mode": "bwrap", "require": True})
    assert result["status"] == "failed"
    assert result["error"] == "sandbox_unavailable"
    assert calls == []


def test_an_invalid_sandbox_mode_is_refused(tmp_path, monkeypatch):
    result, _calls = _run(tmp_path, monkeypatch, _honest_handler(),
                          sandbox_cfg={"mode": "chroot"})
    assert result["status"] == "failed"
    assert result["error"] == "sandbox_invalid"
