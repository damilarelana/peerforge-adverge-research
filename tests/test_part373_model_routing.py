"""PART 373 GAP-STEER-06 / GAP-STEER-04 — reasoning model and per-phase models.

Two optional registry fields, with one rule between them: an absent block must
leave every spawn exactly as it was, and a present one may only change the
model of the phase it names. These tests drive a real `run_plan` with a stub
harness and capture the `Invocation` each spawn received, so "used in CRITIQUE
and VERIFY only" is measured, not read off the source.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT))

from adverge.agents.registry import (  # noqa: E402
    AgentSpec,
    Invocation,
    RegistryError,
    load_registry,
)
from adverge.runner.engine import (  # noqa: E402
    apply_model_override,
    model_for_phase,
    plan_for,
    run_plan,
)

HARNESSES = ("hermes", "pi", "opencode")


def _stub_script(tmp: Path) -> Path:
    script = tmp / "stub.sh"
    script.write_text(
        "#!/bin/sh\n"
        "prompt=$(cat)\n"
        'case "$prompt" in\n'
        '  *"PHASE: CRITIQUE"*) echo "OBJECTION: needs a number"; exit 0 ;;\n'
        "esac\n"
        'echo "# draft"\n',
        encoding="utf-8")
    script.chmod(0o755)
    return script


def _write_agents(tmp: Path, extra: str = "") -> Path:
    script = _stub_script(tmp)
    rows = "".join(
        "  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
        "    timeout_seconds: 20\n%s"
        % (index, harness, script, extra)
        for index, harness in enumerate(HARNESSES, 1))
    path = tmp / "agents.yaml"
    path.write_text("agents:\n" + rows, encoding="utf-8")
    return path


def _capture_spawn(captured):
    def spawn(spec, invocation, prompt, task_dir):
        del task_dir
        if "PHASE: CRITIQUE" in prompt:
            phase = "critique"
        elif "PHASE: REVISE" in prompt:
            phase = "revise"
        else:
            phase = "generate"
        captured.append({"harness": spec.harness, "phase": phase,
                         "model": invocation.model,
                         "env_model": invocation.env.get("PEERFORGE_MODEL")})
        return SimpleNamespace(returncode=0,
                               stdout=("OBJECTION: needs a number"
                                       if phase == "critique" else "# draft"),
                               stderr="")

    return spawn


def _run(tmp: Path, extra: str = "", captured=None):
    """One round of the convergence plan, with the stubbed harness.

    The provider seam is process state and a developer machine may have a real
    harness mapping (opencode → deepseek). These tests measure the model a
    *config* field produces, so the seam is pointed at the empty temp directory;
    a real mapping would otherwise add a model to GENERATE and the assertion
    would be about the operator's machine, not the field.
    """
    captured = captured if captured is not None else []
    import os

    os.environ["ADVERGE_STATE_DIR"] = str(tmp)
    _write_agents(tmp, extra)
    cells = {harness: {"llm": "llm-a", "enabled": True, "notes": "",
                       "updated_at": 0.0} for harness in HARNESSES}
    cfg = {
        "agent_matrix": {"enabled": True, "revision": 1, "cells": cells,
                         "workflows": {}},
        "agent_membership": {
            "enabled": True, "max_rounds": 1,
            "verify_command": "sh -c 'exit 0'",
            "loss_policy": {"on_degrade": "ask",
                            "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": "mode_minimum",
                            "quorum_floor": 2,
                            "allow_last_agent_standing": True}},
        "routing_overrides": {"providers": []},
    }
    result = run_plan("t-model-routing", "Write a short note.", config=cfg,
                      session_config={"mode": "swarm_convergence"},
                      plan=plan_for("swarm_convergence"), root=tmp,
                      spawn=_capture_spawn(captured))
    return result, captured


def _by_phase(captured):
    rows = {}
    for row in captured:
        rows.setdefault(row["phase"], set()).add(row["model"])
    return rows


# ── GAP-STEER-06: reasoning_model ───────────────────────────────────────────


def test_absent_reasoning_fields_leave_every_spawn_unchanged(tmp_path):
    result, captured = _run(tmp_path)
    assert result["status"] == "completed"
    assert captured, "the stub harnesses must have spawned"
    assert all(row["model"] == "" for row in captured), captured
    spec = load_registry(None, path=tmp_path / "agents.yaml").require("hermes")
    assert spec.reasoning_model == ""
    assert spec.phase_models == {}
    payload = spec.to_dict()
    assert payload["reasoning_model"] == ""
    assert payload["phase_models"] == {}


def test_reasoning_model_is_used_only_by_critique_and_verify(tmp_path, monkeypatch):
    verify_envs = []
    import adverge.subsystems.process_guard as guard

    def fake_guard(argv, **kwargs):
        verify_envs.append(dict(kwargs.get("env") or {}))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(guard, "spawn_with_process_guard", fake_guard)
    result, captured = _run(tmp_path, "    reasoning_model: acme-reasoner-1\n")
    assert result["status"] == "completed"
    phases = _by_phase(captured)
    assert phases["generate"] == {""}, "GENERATE must not take the reasoning model"
    assert phases["critique"] == {"acme-reasoner-1"}, phases
    assert phases.get("revise", set()) == {""}, "REVISE must not take it either"
    assert verify_envs, "the configured verifier must have run"
    assert verify_envs[0].get("PEERFORGE_MODEL") == "acme-reasoner-1"


def test_an_absent_reasoning_model_adds_nothing_to_the_verify_environment(tmp_path, monkeypatch):
    verify_envs = []
    import adverge.subsystems.process_guard as guard

    def fake_guard(argv, **kwargs):
        verify_envs.append(dict(kwargs.get("env") or {}))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(guard, "spawn_with_process_guard", fake_guard)
    _run(tmp_path)
    assert verify_envs
    assert "PEERFORGE_MODEL" not in verify_envs[0]


# ── GAP-STEER-04: phase_models ──────────────────────────────────────────────


def test_phase_models_resolve_per_phase_with_the_reasoning_fallback(tmp_path, monkeypatch):
    verify_envs = []
    import adverge.subsystems.process_guard as guard

    def fake_guard(argv, **kwargs):
        verify_envs.append(dict(kwargs.get("env") or {}))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(guard, "spawn_with_process_guard", fake_guard)
    extra = ("    reasoning_model: reason-fallback\n"
             "    phase_models:\n"
             "      generate: gen-model\n"
             "      revise: rev-model\n")
    result, captured = _run(tmp_path, extra)
    assert result["status"] == "completed"
    phases = _by_phase(captured)
    assert phases["generate"] == {"gen-model"}
    assert phases["critique"] == {"reason-fallback"}
    assert phases["revise"] == {"rev-model"}
    assert verify_envs and verify_envs[0].get("PEERFORGE_MODEL") == "reason-fallback"


def test_a_phase_map_alone_is_enough(tmp_path, monkeypatch):
    import adverge.subsystems.process_guard as guard

    monkeypatch.setattr(guard, "spawn_with_process_guard",
                        lambda argv, **kwargs: SimpleNamespace(returncode=0))
    result, captured = _run(tmp_path,
                            "    phase_models:\n      critique: crit-only\n")
    assert result["status"] == "completed"
    phases = _by_phase(captured)
    assert phases["generate"] == {""}
    assert phases["critique"] == {"crit-only"}


def test_the_registry_validates_the_routing_fields(tmp_path):
    # An unknown phase is refused by name rather than silently ignored.
    with pytest.raises(RegistryError) as err:
        load_registry(None, path=_write_agents(
            tmp_path, "    phase_models:\n      generat: typo\n"))
    assert "generat" in str(err.value)

    # An empty model is refused; omit the phase instead.
    with pytest.raises(RegistryError) as err:
        load_registry(None, path=_write_agents(
            tmp_path, "    phase_models:\n      critique: \"\"\n"))
    assert "phase_models.critique" in str(err.value)

    # A model that is not a string is refused too.
    with pytest.raises(RegistryError):
        load_registry(None, path=_write_agents(
            tmp_path, "    phase_models:\n      critique: [a, b]\n"))


def test_the_registry_reads_and_serialises_both_fields(tmp_path):
    path = _write_agents(
        tmp_path,
        "    reasoning_model: acme-reasoner-1\n"
        "    phase_models:\n"
        "      generate: acme-fast-1\n"
        "      verify: acme-verifier-1\n")
    spec = load_registry(None, path=path).require("hermes")
    assert spec.reasoning_model == "acme-reasoner-1"
    assert spec.phase_models == {"generate": "acme-fast-1",
                                 "verify": "acme-verifier-1"}
    payload = spec.to_dict()
    assert payload["reasoning_model"] == "acme-reasoner-1"
    assert payload["phase_models"] == {"generate": "acme-fast-1",
                                       "verify": "acme-verifier-1"}
    # The mapping returned by the registry is a copy: mutating it cannot edit
    # the loaded spec.
    payload["phase_models"]["generate"] = "tampered"
    assert spec.phase_models["generate"] == "acme-fast-1"


# ── the resolution helper's own rules ──────────────────────────────────────


def _invocation(model: str = "") -> Invocation:
    return Invocation(argv=["true"],
                      env={"PEERFORGE_MODEL": model, "PEERFORGE_HARNESS": "h1"},
                      allow_env_keys=(), timeout_s=5, llm_id="", model=model)


def test_model_for_phase_precedence_and_apply_model_override():
    spec = AgentSpec(id="a", harness="h", command="true",
                     reasoning_model="reason", phase_models={"generate": "gen"})
    assert model_for_phase(spec, "generate") == "gen"
    assert model_for_phase(spec, "critique") == "reason"
    assert model_for_phase(spec, "enumerate") == ""
    bare = AgentSpec(id="b", harness="h2", command="true")
    assert model_for_phase(bare, "critique") == ""

    original = _invocation()
    assert apply_model_override(original, "") is original
    changed = apply_model_override(original, "m1")
    assert changed.model == "m1"
    assert changed.env["PEERFORGE_MODEL"] == "m1"
    assert changed.env["PEERFORGE_HARNESS"] == "h1"  # untouched
    assert original.model == "", "the input invocation is not mutated"


def test_the_example_and_the_providers_page_document_the_fields():
    example = (CHECKOUT / "agents.example.yaml").read_text(encoding="utf-8")
    assert "reasoning_model:" in example
    assert "phase_models:" in example
    docs = (ROOT / "docs/providers.md").read_text(encoding="utf-8")
    for word in ("reasoning_model", "phase_models", "CRITIQUE", "VERIFY"):
        assert word in docs, word
    assert "fallback" in docs.lower()
