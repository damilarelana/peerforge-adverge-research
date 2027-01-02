"""GAP-STEER-09 — optional persona and instructions in the agents registry.

Two properties are measured here: an entry that declares neither produces
exactly the prompt it produced before the fields existed (compared against a
second run, byte for byte), and an entry that declares them has them injected
under the system header of the GENERATE, CRITIQUE and REVISE prompts. The
values are operator data: they stay in the prompt and out of the ledger-facing
`to_dict()` and the run result.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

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

from adverge.agents.registry import (  # noqa: E402
    MAX_INSTRUCTIONS_CHARS,
    MAX_PERSONA_CHARS,
    RegistryError,
    load_registry,
)
from adverge.runner import prompts  # noqa: E402
from adverge.runner.engine import plan_for, run_plan  # noqa: E402

HARNESSES = ("hermes", "pi", "opencode")
PERSONA = "A cautious clinical methodologist."
INSTRUCTIONS = "State the population and the outcome of every claim."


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
        del spec, invocation, task_dir
        if "PHASE: CRITIQUE" in prompt:
            phase = "critique"
        elif "PHASE: REVISE" in prompt:
            phase = "revise"
        else:
            phase = "generate"
        captured.append({"phase": phase, "prompt": prompt})
        return SimpleNamespace(returncode=0,
                               stdout=("OBJECTION: needs a number"
                                       if phase == "critique" else "# draft"),
                               stderr="")

    return spawn


def _run(tmp: Path, extra: str = ""):
    captured = []
    tmp.mkdir(parents=True, exist_ok=True)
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
    result = run_plan("t-persona", "Write a short note.", config=cfg,
                      session_config={"mode": "swarm_convergence"},
                      plan=plan_for("swarm_convergence"), root=tmp,
                      spawn=_capture_spawn(captured))
    return result, captured


# ── the registry ────────────────────────────────────────────────────────────


def test_an_entry_can_declare_a_persona_and_instructions(tmp_path):
    path = tmp_path / "agents.yaml"
    path.write_text(
        "agents:\n"
        "  - id: a1\n    harness: hermes\n    command: /bin/true\n"
        "    persona: %s\n    instructions: %s\n" % (PERSONA, INSTRUCTIONS),
        encoding="utf-8")
    spec = load_registry(path=path).require("hermes")
    assert spec.persona == PERSONA
    assert spec.instructions == INSTRUCTIONS


def test_absent_fields_are_the_empty_strings(tmp_path):
    path = tmp_path / "agents.yaml"
    path.write_text("agents:\n"
                    "  - id: a1\n    harness: hermes\n    command: /bin/true\n",
                    encoding="utf-8")
    spec = load_registry(path=path).require("hermes")
    assert spec.persona == ""
    assert spec.instructions == ""


def test_the_fields_are_kept_out_of_the_ledger_facing_serialisation(tmp_path):
    path = tmp_path / "agents.yaml"
    path.write_text(
        "agents:\n"
        "  - id: a1\n    harness: hermes\n    command: /bin/true\n"
        "    persona: %s\n    instructions: %s\n" % (PERSONA, INSTRUCTIONS),
        encoding="utf-8")
    serialised = load_registry(path=path).require("hermes").to_dict()
    assert "persona" not in serialised
    assert "instructions" not in serialised
    assert PERSONA not in json.dumps(serialised)
    assert INSTRUCTIONS not in json.dumps(serialised)


def test_the_fields_are_validated_and_bounded(tmp_path):
    path = tmp_path / "agents.yaml"
    for snippet in ("    persona: 3", "    persona: {x: 1}",
                    "    persona: [a, b]"):
        path.write_text(
            "agents:\n  - id: a1\n    harness: hermes\n    command: /bin/true\n"
            + snippet + "\n", encoding="utf-8")
        with pytest.raises(RegistryError):
            load_registry(path=path)

    path.write_text(
        "agents:\n  - id: a1\n    harness: hermes\n    command: /bin/true\n"
        "    persona: %s\n    instructions: %s\n"
        % ("p" * (MAX_PERSONA_CHARS + 50),
           "i" * (MAX_INSTRUCTIONS_CHARS + 50)), encoding="utf-8")
    spec = load_registry(path=path).require("hermes")
    assert len(spec.persona) == MAX_PERSONA_CHARS
    assert len(spec.instructions) == MAX_INSTRUCTIONS_CHARS


# ── the prompts ─────────────────────────────────────────────────────────────


def test_an_absent_operator_block_leaves_every_prompt_byte_identical():
    assert prompts.generate_prompt("Q") == prompts.generate_prompt(
        "Q", persona="", instructions="")
    assert prompts.critique_prompt("Q", "draft", {}) == \
        prompts.critique_prompt("Q", "draft", {}, persona="", instructions="")
    assert prompts.revise_prompt("Q", "draft", []) == \
        prompts.revise_prompt("Q", "draft", [], persona="", instructions="")
    assert prompts.operator_context() == ""
    assert prompts.operator_context("", "   ") == ""


def test_a_present_operator_block_is_injected_before_the_phase():
    prompt = prompts.generate_prompt("Q", persona=PERSONA,
                                     instructions=INSTRUCTIONS)
    assert "PERSONA\n" + PERSONA in prompt
    assert "INSTRUCTIONS\n" + INSTRUCTIONS in prompt
    assert prompt.index("PERSONA") > prompt.index(prompts.SYSTEM_HEADER)
    assert prompt.index("PERSONA") < prompt.index("PHASE: GENERATE")

    critique = prompts.critique_prompt("Q", "draft", {}, persona=PERSONA)
    assert "PERSONA\n" + PERSONA in critique
    assert critique.index("PERSONA") < critique.index("PHASE: CRITIQUE")

    revise = prompts.revise_prompt("Q", "draft", [], instructions=INSTRUCTIONS)
    assert "INSTRUCTIONS\n" + INSTRUCTIONS in revise
    assert revise.index("INSTRUCTIONS") < revise.index("PHASE: REVISE")


def test_the_operator_block_does_not_escape_the_quoted_task():
    prompt = prompts.generate_prompt("TASK-PAYLOAD", persona=PERSONA)
    quoted = prompt.split(prompts.TASK_OPEN, 1)[1].split(prompts.TASK_CLOSE, 1)[0]
    assert PERSONA not in quoted


# ── the engine passes it through ────────────────────────────────────────────


def test_absent_fields_leave_the_spawned_prompts_unchanged(tmp_path):
    first, captured_a = _run(tmp_path / "one")
    second, captured_b = _run(tmp_path / "two")
    assert sorted(row["prompt"] for row in captured_a) == sorted(
        row["prompt"] for row in captured_b)
    assert not any("PERSONA" in row["prompt"] for row in captured_a)


def test_the_engine_injects_the_persona_into_all_three_phases(tmp_path):
    extra = ("    persona: %s\n    instructions: %s\n"
             % (PERSONA, INSTRUCTIONS))
    result, captured = _run(tmp_path, extra)
    phases = {row["phase"] for row in captured}
    assert {"generate", "critique", "revise"} <= phases
    for row in captured:
        assert "PERSONA\n" + PERSONA in row["prompt"], row["phase"]
        assert "INSTRUCTIONS\n" + INSTRUCTIONS in row["prompt"], row["phase"]
    # The values reach the prompt, not the run result (the ledger-facing shape).
    encoded = json.dumps(result)
    assert PERSONA not in encoded
    assert INSTRUCTIONS not in encoded
