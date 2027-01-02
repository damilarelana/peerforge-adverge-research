"""Tests for :mod:`adverge.assurance.generator_contract` and its two wirings.

The unit half exercises the parser, the exact contract text, the receipt check
(missing / foreign / disallowed / clean) and the statement hook with tiny
throwaway artifacts under ``tmp_path`` — no network, no Lean toolchain, nothing
written outside the fixture.  The wiring half pins that the pipeline gate adds
the contract only when ``assurance.require_axiom_receipt`` is true and that the
GENERATE prompt gains the contract only when a main theorem is declared (absent
= byte-identical prompt).

Run: python3 -m pytest -q tests/assurance/test_generator_contract.py
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from adverge.assurance import generator_contract as contract
from adverge.runner import prompts
from adverge.runner.engine import plan_for, run_plan

THEOREM = "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True"
LEAN_DECL = THEOREM + " := by\n  trivial\n"
CLEAN_OUTPUT = "'Main.main_thm' does not depend on any axioms"
STANDARD_AXIOMS = "'Main.main_thm' depends on axioms: [propext, Classical.choice, Quot.sound]"


def _artifact(tmp_path: Path, files, name="artifact") -> Path:
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def _kinds(report) -> set:
    return {blocker["kind"] for blocker in report["blockers"]}


# ---------------------------------------------------------------------------
# parse_axiom_receipts
# ---------------------------------------------------------------------------

def test_parse_depends_output_records_theorem_axioms_and_line():
    report = contract.parse_axiom_receipts(
        "some preamble\n" + STANDARD_AXIOMS + "\n")
    assert report["receipts"] == [{
        "theorem": "Main.main_thm",
        "axioms": ["propext", "Classical.choice", "Quot.sound"],
        "line": 2,
        "verbatim": STANDARD_AXIOMS,
    }]
    assert report["unparsed"] == []


def test_parse_does_not_depend_output_is_an_empty_axiom_list():
    report = contract.parse_axiom_receipts(CLEAN_OUTPUT)
    assert len(report["receipts"]) == 1
    receipt = report["receipts"][0]
    assert receipt["theorem"] == "Main.main_thm"
    assert receipt["axioms"] == []
    assert receipt["line"] == 1


def test_parse_malformed_receipt_line_is_recorded_not_dropped():
    text = ("'broken' depends on axioms without a bracketed list\n"
            "'wrapped' depends on axioms: [propext\n"
            "'more' does not depend on any axioms\n")
    report = contract.parse_axiom_receipts(text)
    # The unterminated list did not swallow the next valid receipt.
    assert [receipt["theorem"] for receipt in report["receipts"]] == ["more"]
    unparsed = report["unparsed"]
    assert [entry["line"] for entry in unparsed] == [1, 2]
    assert all(entry["reason"] for entry in unparsed)
    assert "'wrapped'" in unparsed[1]["text"]
    assert "'more'" not in unparsed[1]["text"]


def test_parse_multiple_receipts_in_one_transcript():
    text = "\n".join([CLEAN_OUTPUT, STANDARD_AXIOMS,
                      "'other' depends on axioms: [sorryAx]"])
    report = contract.parse_axiom_receipts(text)
    assert [receipt["theorem"] for receipt in report["receipts"]] == [
        "Main.main_thm", "Main.main_thm", "other"]
    assert report["receipts"][0]["line"] == 1
    assert report["receipts"][2]["line"] == 3
    assert report["receipts"][2]["axioms"] == ["sorryAx"]


def test_parse_wrapped_axiom_list_is_joined_and_attributed_to_its_first_line():
    text = ("'Main.main_thm' depends on axioms: [propext,\n"
            " Classical.choice,\n"
            " Quot.sound]")
    report = contract.parse_axiom_receipts(text)
    assert report["unparsed"] == []
    (receipt,) = report["receipts"]
    assert receipt["line"] == 1
    assert receipt["axioms"] == ["propext", "Classical.choice", "Quot.sound"]


def test_parse_records_commands_and_ignores_unrelated_prose():
    text = ("-- a build log\n"
            "#print axioms main_thm\n"
            "Build completed in 2.3s\n")
    report = contract.parse_axiom_receipts(text)
    assert report["receipts"] == []
    assert report["commands"] == [{"theorem": "main_thm", "line": 2,
                                   "verbatim": "#print axioms main_thm"}]
    assert report["unparsed"] == []


def test_parse_placeholder_axiom_list_is_not_a_receipt():
    text = "'Main.main_thm' depends on axioms: [<comma-separated axiom names>]"
    report = contract.parse_axiom_receipts(text)
    assert report["receipts"] == []
    assert len(report["unparsed"]) == 1
    assert "placeholder" in report["unparsed"][0]["reason"]


def test_parse_rejects_non_string_text():
    with pytest.raises(TypeError):
        contract.parse_axiom_receipts(None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# contract_text
# ---------------------------------------------------------------------------

def test_contract_text_names_the_theorem_marker_and_both_output_forms():
    text = contract.contract_text("main_thm")
    assert contract.PROOF_RECEIPT_MARKER == "#print axioms"
    assert "#print axioms main_thm" in text
    assert "main_thm" in text
    assert "does not depend on any axioms" in text
    assert "depends on axioms" in text
    # The instruction is explicit that a weaker claim is refused.
    assert "weaker claim" in text
    assert text == contract.contract_text("main_thm"), "deterministic"


def test_contract_text_requires_a_non_empty_theorem():
    for value in (None, "", "   ", 3):
        with pytest.raises(contract.GeneratorContractError):
            contract.contract_text(value)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# require_receipt: the receipt itself
# ---------------------------------------------------------------------------

def test_clean_receipt_is_ok():
    report = contract.require_receipt("main_thm",
                                      {"Main.lean": LEAN_DECL + CLEAN_OUTPUT})
    assert report["ok"] is True
    assert report["blockers"] == []
    assert report["missing"] == []
    assert report["proof_shaped"] is True
    assert [receipt["theorem"] for receipt in report["receipts"]] == ["Main.main_thm"]


def test_missing_receipt_for_the_main_theorem_is_a_blocker():
    report = contract.require_receipt("main_thm", {"Main.lean": LEAN_DECL})
    assert report["ok"] is False
    assert _kinds(report) == {"axiom_receipt_missing"}
    assert [item["theorem"] for item in report["missing"]] == ["main_thm"]
    assert "no '#print axioms main_thm' receipt output" in report["reasons"][0]


def test_command_line_without_output_is_not_a_receipt():
    report = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"})
    assert report["ok"] is False
    assert _kinds(report) == {"axiom_receipt_missing"}
    assert "command line alone is not a receipt" in report["reasons"][0]


def test_receipt_for_another_theorem_does_not_satisfy_the_main_theorem():
    report = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + "'other_thm' does not depend on any axioms"})
    assert report["ok"] is False
    assert _kinds(report) == {"axiom_receipt_missing"}
    reason = report["reasons"][0]
    assert "other_thm" in reason
    assert "another theorem" in reason


@pytest.mark.parametrize("axiom", ["sorryAx", "Lean.ofReduceBool",
                                   "Lean.trustCompiler"])
def test_disallowed_axiom_in_the_receipt_is_a_blocker(axiom):
    text = LEAN_DECL + ("'Main.main_thm' depends on axioms: [%s]" % axiom)
    report = contract.require_receipt("main_thm", {"Main.lean": text})
    assert report["ok"] is False
    assert _kinds(report) == {"disallowed_axiom"}
    assert axiom in report["reasons"][0]
    assert report["blockers"][0]["axiom"] == axiom


def test_standard_mathlib_axioms_are_allowed():
    report = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + STANDARD_AXIOMS})
    assert report["ok"] is True
    assert report["receipts"][0]["axioms"] == [
        "propext", "Classical.choice", "Quot.sound"]


def test_a_namespace_qualified_receipt_satisfies_the_short_declaration_name():
    report = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + CLEAN_OUTPUT})
    assert report["ok"] is True


def test_missing_main_theorem_is_itself_a_blocker():
    for value in (None, "", "   "):
        report = contract.require_receipt(value, {"Main.lean": LEAN_DECL})
        assert report["ok"] is False
        assert _kinds(report) == {"main_theorem_missing"}


def test_no_formal_source_is_not_treated_as_a_broken_proof(tmp_path):
    empty = contract.require_receipt("main_thm", {})
    assert empty["ok"] is True
    assert empty["proof_shaped"] is False
    assert empty["blockers"] == []

    # A directory with notes but no readable formal source is not proof-shaped.
    notes_only = _artifact(tmp_path, {"notes.txt": "scratch notes, no declaration"})
    report = contract.require_receipt("main_thm", notes_only)
    assert report["ok"] is True
    assert report["proof_shaped"] is False


def test_directory_artifact_reads_a_sidecar_receipt_file(tmp_path):
    root = _artifact(tmp_path, {"Main.lean": LEAN_DECL,
                                "axioms.txt": CLEAN_OUTPUT + "\n"})
    report = contract.require_receipt("main_thm", root)
    assert report["ok"] is True
    assert report["receipts"][0]["path"] == "axioms.txt"


def test_mapping_and_pair_iterable_artifact_shapes_are_equivalent():
    files = {"Main.lean": LEAN_DECL + CLEAN_OUTPUT}
    assert contract.require_receipt("main_thm", files)["ok"] is True
    assert contract.require_receipt(
        "main_thm", [("Main.lean", LEAN_DECL + CLEAN_OUTPUT)])["ok"] is True
    assert contract.require_receipt(
        "main_thm", [{"path": "Main.lean", "text": LEAN_DECL + CLEAN_OUTPUT}]
    )["ok"] is True


def test_conflicting_receipts_for_the_same_theorem_are_a_blocker():
    text = LEAN_DECL + CLEAN_OUTPUT + "\n" + STANDARD_AXIOMS
    report = contract.require_receipt("main_thm", {"Main.lean": text})
    assert report["ok"] is False
    assert "conflicting_receipts" in _kinds(report)


# ---------------------------------------------------------------------------
# require_receipt: the statement hook
# ---------------------------------------------------------------------------

def test_expected_statement_match_is_reported():
    report = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + CLEAN_OUTPUT},
        expected_statement=THEOREM)
    assert report["ok"] is True
    assert report["statement"]["match"] is True
    assert report["statement"]["declarations"] == 1
    assert report["statement"]["frozen_sha256"]


def test_expected_statement_mismatch_is_a_blocker():
    report = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + CLEAN_OUTPUT},
        expected_statement="theorem main_thm (s : ℂ) (hs : s.re = 1 / 3) : True")
    assert report["ok"] is False
    assert _kinds(report) == {"statement_mismatch"}
    assert report["statement"]["match"] is False
    assert report["statement"]["frozen_sha256"] != report["statement"]["declared_sha256"]


def test_expected_statement_accepts_a_frozen_record():
    frozen = contract.statement_fidelity.freeze(THEOREM)
    report = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + CLEAN_OUTPUT},
        expected_statement=frozen)
    assert report["ok"] is True
    assert report["statement"]["match"] is True


def test_expected_statement_requires_exactly_one_declaration():
    twice = (LEAN_DECL + "\n" + LEAN_DECL + CLEAN_OUTPUT)
    report = contract.require_receipt(
        "main_thm", {"Main.lean": twice, "Copy.lean": LEAN_DECL},
        expected_statement=THEOREM)
    assert report["ok"] is False
    assert "statement_ambiguous" in _kinds(report)
    assert "exactly one theorem" in report["reasons"][0]


def test_expected_statement_missing_declaration_is_a_blocker():
    report = contract.require_receipt(
        "main_thm", {"Main.lean": "theorem something_else : True := by trivial\n"},
        expected_statement=THEOREM)
    assert report["ok"] is False
    assert "statement_not_found" in _kinds(report)


def test_expected_statement_on_a_non_theorem_declaration_is_a_blocker():
    decl = "def main_thm : True := True.intro\n"
    report = contract.require_receipt(
        "main_thm", {"Main.lean": decl + CLEAN_OUTPUT},
        expected_statement="def main_thm : True")
    assert report["ok"] is False
    assert "statement_not_a_theorem" in _kinds(report)


# ---------------------------------------------------------------------------
# Prompt assembly: contract only when a main theorem is declared
# ---------------------------------------------------------------------------

def test_absent_main_theorem_leaves_the_generate_prompt_byte_identical():
    baseline = prompts.generate_prompt(
        "Prove it", role="generator", round_num=2,
        prior_objections=["name the axiom"], persona="", instructions="")
    assert baseline == prompts.generate_prompt(
        "Prove it", role="generator", round_num=2,
        prior_objections=["name the axiom"], persona="", instructions="",
        main_theorem="")
    assert baseline == prompts.generate_prompt(
        "Prove it", role="generator", round_num=2,
        prior_objections=["name the axiom"], main_theorem="   ")
    assert "AXIOM RECEIPT CONTRACT" not in baseline


def test_declared_main_theorem_appends_the_exact_contract_block():
    prompt = prompts.generate_prompt("Prove it", main_theorem="main_thm")
    expected = contract.contract_text("main_thm")
    assert expected in prompt
    # Instructions, not task data: it sits outside the quoted task block.
    quoted = prompt.split(prompts.TASK_OPEN, 1)[1].split(prompts.TASK_CLOSE, 1)[0]
    assert "AXIOM RECEIPT CONTRACT" not in quoted
    assert prompt.index("AXIOM RECEIPT CONTRACT") < prompt.index("OUTPUT")


def test_declared_main_theorem_resolution_order():
    assert prompts.declared_main_theorem() == ""
    assert prompts.declared_main_theorem({}, {}) == ""
    assert prompts.declared_main_theorem(
        {"assurance": {"main_theorem": "cfg_thm"}}, {}) == "cfg_thm"
    assert prompts.declared_main_theorem(
        {"assurance": {"main_theorem": "cfg_thm"}},
        {"main_theorem": "session_thm"}) == "session_thm"
    # Absent / malformed values are the empty string, never a contract.
    assert prompts.declared_main_theorem({"assurance": {"main_theorem": 3}}, {}) == ""
    assert prompts.declared_main_theorem({"assurance": {"main_theorem": "  "}}, {}) == ""
    assert prompts.declared_main_theorem({"assurance": None}, {"main_theorem": None}) == ""


# ---------------------------------------------------------------------------
# Engine wiring: the contract reaches GENERATE only when configured
# ---------------------------------------------------------------------------

_HARNESSES = ("hermes", "pi", "opencode")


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
        return SimpleNamespace(
            returncode=0,
            stdout="OBJECTION: needs a number" if phase == "critique" else "# draft",
            stderr="")

    return spawn


def _run_engine(tmp: Path, config=None, session=None):
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "agents.yaml").write_text("agents:\n" + "".join(
        "  - id: a%d\n    harness: %s\n    command: /bin/true\n"
        "    timeout_seconds: 20\n" % (index, harness)
        for index, harness in enumerate(_HARNESSES, 1)), encoding="utf-8")
    cells = {harness: {"llm": "llm-a", "enabled": True, "notes": "",
                       "updated_at": 0.0} for harness in _HARNESSES}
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
    cfg.update(config or {})
    captured = []
    session_config = {"mode": "swarm_convergence"}
    session_config.update(session or {})
    run_plan("t-contract", "Prove the theorem.", config=cfg,
             session_config=session_config,
             plan=plan_for("swarm_convergence"), root=tmp,
             spawn=_capture_spawn(captured))
    return captured


def test_engine_contract_injection_only_when_a_main_theorem_is_configured(tmp_path):
    absent_a = _run_engine(tmp_path / "a")
    absent_b = _run_engine(tmp_path / "b")
    assert sorted(row["prompt"] for row in absent_a) == sorted(
        row["prompt"] for row in absent_b), "absent config is byte-identical"
    assert all("AXIOM RECEIPT CONTRACT" not in row["prompt"] for row in absent_a)

    configured = _run_engine(tmp_path / "c",
                             {"assurance": {"main_theorem": "main_thm"}})
    generate = [row for row in configured if row["phase"] == "generate"]
    assert generate, "the engine spawned a generator"
    for row in generate:
        assert contract.contract_text("main_thm") in row["prompt"]
    for row in configured:
        if row["phase"] != "generate":
            assert "AXIOM RECEIPT CONTRACT" not in row["prompt"], (
                "the contract is for generators, not critics/revisers")


def test_engine_session_override_declares_the_main_theorem(tmp_path):
    # The session field is the other documented declaration site.
    captured = _run_engine(tmp_path / "session",
                           session={"main_theorem": "session_thm"})
    generate = [row for row in captured if row["phase"] == "generate"]
    assert generate
    for row in generate:
        assert contract.contract_text("session_thm") in row["prompt"]


# ---------------------------------------------------------------------------
# Pipeline-gate wiring
# ---------------------------------------------------------------------------

def _gate(tmp_path, artifact, block, *, status="completed"):
    from adverge.assurance.pipeline_gate import apply_assurance_gate

    result = {"task_id": "t", "status": status}
    apply_assurance_gate(artifact, result, {"assurance": block})
    return result


def _enabled(**overrides):
    block = {"enabled": True, "strict": True}
    block.update(overrides)
    return block


def test_gate_enabled_strict_missing_receipt_contract_blocks(tmp_path):
    artifact = _artifact(tmp_path, {"Main.lean": LEAN_DECL})
    result = _gate(tmp_path, artifact, _enabled(
        main_theorem="main_thm", require_axiom_receipt=True))

    attachment = result["assurance"]
    assert attachment["state"] == "failed"
    assert attachment["blocked"] is True
    assert result["status"] == "failed"
    assert attachment["generator_contract"]["ok"] is False
    assert attachment["generator_contract"]["missing"][0]["theorem"] == "main_thm"
    report = json.loads((artifact / "assurance_report.json").read_text())
    assert report["state"] == "failed"
    assert report["generator_contract"]["ok"] is False


def test_gate_requires_the_output_not_just_the_command(tmp_path):
    # The pre-existing `assess()` receipt check is satisfied by the command
    # line; the generator contract is what refuses a command without output.
    artifact = _artifact(
        tmp_path, {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"})
    result = _gate(tmp_path, artifact, _enabled(
        main_theorem="main_thm", require_axiom_receipt=True))

    attachment = result["assurance"]
    assert attachment["blocked"] is True
    assert attachment["state"] == "failed"
    assert attachment["verdict"] == "clean", (
        "the lexical assess() verdict is preserved; the contract is the failure")
    assert any("command line alone is not a receipt" in reason
               for reason in attachment["reasons"])


def test_gate_enabled_with_a_real_receipt_is_not_blocked(tmp_path):
    # Both layers must be present: assess() matches the emitted command, the
    # generator contract matches the parsed output.
    artifact = _artifact(
        tmp_path, {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"
                   + CLEAN_OUTPUT + "\n"})
    result = _gate(tmp_path, artifact, _enabled(
        main_theorem="main_thm", require_axiom_receipt=True))

    attachment = result["assurance"]
    assert attachment["state"] == "clean"
    assert attachment["blocked"] is False
    assert result["status"] == "completed"
    assert attachment["generator_contract"]["ok"] is True


def test_gate_statement_hook_uses_the_claim_file(tmp_path):
    artifact = _artifact(
        tmp_path, {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"
                   + CLEAN_OUTPUT + "\n",
                   "claim.txt": THEOREM})

    matching = _gate(tmp_path, artifact, _enabled(
        main_theorem="main_thm", require_axiom_receipt=True,
        claim_file="claim.txt"))
    assert matching["assurance"]["state"] == "clean"
    assert matching["assurance"]["generator_contract"]["statement"]["match"] is True

    (artifact / "claim.txt").write_text(
        "theorem main_thm (s : ℂ) (hs : s.re = 1 / 3) : True", encoding="utf-8")
    mismatched = _gate(tmp_path, artifact, _enabled(
        main_theorem="main_thm", require_axiom_receipt=True,
        claim_file="claim.txt"))
    assert mismatched["assurance"]["state"] == "failed"
    assert mismatched["assurance"]["blocked"] is True
    assert mismatched["assurance"]["generator_contract"]["statement"]["match"] is False


def test_gate_receipt_requirement_off_never_runs_the_contract(tmp_path):
    # Pre-contract behaviour is preserved: without require_axiom_receipt the
    # command-only artifact still reads clean and no contract key appears.
    artifact = _artifact(
        tmp_path, {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"})
    result = _gate(tmp_path, artifact, _enabled(main_theorem="main_thm"))

    attachment = result["assurance"]
    assert attachment["state"] == "clean"
    assert "generator_contract" not in attachment
    report = json.loads((artifact / "assurance_report.json").read_text())
    assert "generator_contract" not in report


def test_gate_default_off_is_unchanged(tmp_path):
    artifact = _artifact(
        tmp_path, {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"})
    result = _gate(tmp_path, artifact, {})

    assert "assurance" not in result
    assert not (artifact / "assurance_report.json").exists()


def test_gate_non_strict_contract_failure_reports_without_downgrade(tmp_path):
    artifact = _artifact(tmp_path, {"Main.lean": LEAN_DECL})
    result = _gate(tmp_path, artifact, _enabled(
        strict=False, main_theorem="main_thm", require_axiom_receipt=True))

    attachment = result["assurance"]
    assert attachment["state"] == "failed"
    assert attachment["blocked"] is False
    assert result["status"] == "completed"
    assert attachment["generator_contract"]["ok"] is False


def test_gate_receipt_for_another_theorem_folds_into_reasons(tmp_path):
    artifact = _artifact(
        tmp_path,
        {"Main.lean": LEAN_DECL + "'other_thm' does not depend on any axioms\n"})
    result = _gate(tmp_path, artifact, _enabled(
        main_theorem="main_thm", require_axiom_receipt=True))

    attachment = result["assurance"]
    assert attachment["blocked"] is True
    assert any("another theorem" in reason for reason in attachment["reasons"])
