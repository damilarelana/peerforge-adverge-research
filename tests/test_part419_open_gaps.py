"""PART 419 — closing the open gaps that a deterministic gate can close.

Three of the entries in `docs/OPEN_GAPS.md` were closable without a model:

* **§1 a first draft can be a refusal** — a task that declares its requirements
  under a `Requirements:` heading is measured against them, and a draft that
  drops one is `requirement_missing`;
* **§3 the pass may not depend on the artifact** — `_mutation_report` runs the
  verifier on an intact copy and a corrupted copy; a pass on both is
  `verifier_blind` (`verify_mutation`, opt-in because it costs two spawns);
* **§7 the gate is writable** — `scripts/verify_trust_plane.py` turns
  `verify_control_plane()["writable"]` into an exit code a deployment can gate on.

The controls matter as much as the findings: a task that declares nothing is
`not_applicable`, a verifier that reads a pinned digest is `discriminates`, and a
host that does not declare itself hardened reports instead of failing.

Run: python3 -m pytest -q tests/test_part419_open_gaps.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

from adverge.integrity import fidelity
from adverge.integrity import harness_trust as ht
from adverge.integrity import verify_receipt
from adverge.runner.engine import _mutation_report

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
STUB = "#!/bin/sh\nexit 0\n"
PROVIDERS = [
    {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat",
     "base_url": "https://api.deepseek.com/v1", "api_key_env": "DEEPSEEK_API_KEY"},
    {"id": "llm-b", "provider": "qwen", "model": "qwen2.5-coder-32b",
     "base_url": "https://api.gateway.test/v1", "api_key_env": "QWEN_API_KEY"},
]


# ── §1 the task's requirements ──────────────────────────────────────────────
TASK_WITH_REQUIREMENTS = """Design a rate limiter.

## Requirements

- The bucket size and refill rate are stated explicitly.
- Every refusal is written to the audit log.
- The closing recommendation stays imperative.
"""


def test_requirements_are_read_from_a_declared_block_only():
    declared = fidelity.requirements(TASK_WITH_REQUIREMENTS)
    assert len(declared) == 3
    assert "audit log" in declared[1]
    # A bullet list in ordinary prose is context, not a declaration.
    assert fidelity.requirements("Design it.\n\n- a bullet\n- another\n") == []
    # The block ends at the next heading.
    text = ("## Requirements\n\n- one requirement here\n\n"
            "## Notes\n\n- not a requirement at all\n")
    assert fidelity.requirements(text) == ["one requirement here"]


def test_a_missing_requirement_is_named_and_a_present_one_is_not():
    answer = ("The bucket holds twelve tokens and refills one per second. Every "
              "refusal is written to the audit log. The closing recommendation "
              "stays imperative.")
    report = fidelity.assess_requirements(
        fidelity.requirements(TASK_WITH_REQUIREMENTS), answer)
    assert report["applicable"] is True
    assert report["missing"] == [
        "The bucket size and refill rate are stated explicitly."]
    assert report["covered"] == 2

    full = answer + " The bucket size is twelve and the refill rate is one per second."
    assert fidelity.assess_requirements(
        fidelity.requirements(TASK_WITH_REQUIREMENTS), full)["missing"] == []


def test_a_wording_variant_is_not_a_false_positive():
    declared = ["No reference numbers in the body."]
    paraphrased = "The body carries no reference numbers."
    report = fidelity.assess_requirements(declared, paraphrased)
    assert report["missing"] == [], report


def test_a_requirement_too_short_to_measure_is_listed_not_enforced():
    report = fidelity.assess_requirements(["Be brief."], "A long answer.")
    assert report["missing"] == []
    assert report["unmeasured"] == ["Be brief."]


def test_a_task_without_requirements_is_not_applicable():
    report = fidelity.assess_requirements([], "anything")
    assert report["applicable"] is False
    assert report["missing"] == []
    assert "declares no requirements" in report["reason"]


# ── §3 the mutation control ─────────────────────────────────────────────────
def _task_with_draft(tmp: Path) -> Path:
    draft = tmp / "drafts" / "a.md"
    draft.parent.mkdir(parents=True)
    draft.write_text(
        ("A token bucket of twelve with a one-second refill. " * 6) + "\n",
        encoding="utf-8")
    return draft


def test_a_blind_verifier_passes_the_corrupted_copy(tmp_path):
    _task_with_draft(tmp_path)
    report = _mutation_report(tmp_path, "sh -c 'exit 0'", "drafts/a.md")
    assert report["state"] == "blind", report
    assert "does not depend" in report["reason"]


def test_a_verifier_that_checks_a_digest_discriminates(tmp_path):
    draft = _task_with_draft(tmp_path)
    digest = hashlib.sha256(draft.read_bytes()).hexdigest()
    (tmp_path / "drafts" / "expected.sha256").write_text(
        "%s  drafts/a.md\n" % digest, encoding="utf-8")
    report = _mutation_report(tmp_path, "sha256sum -c drafts/expected.sha256",
                              "drafts/a.md")
    assert report["state"] == "discriminates", report
    assert report["control_returncode"] == 0
    assert report["mutated_returncode"] != 0


def test_a_verifier_that_cannot_run_on_a_copy_is_named(tmp_path):
    _task_with_draft(tmp_path)
    report = _mutation_report(tmp_path, "test -f /nonexistent/absolute/path",
                              "drafts/a.md")
    assert report["state"] == "not_relocatable", report


def test_nothing_bound_is_not_applicable(tmp_path):
    _task_with_draft(tmp_path)
    assert _mutation_report(tmp_path, "true", "")["state"] == "not_applicable"


# ── §7 the read-only trust plane ────────────────────────────────────────────
def _probe():
    path = ROOT / "development" / "code" / "scripts" / "verify_trust_plane.py"
    spec = importlib.util.spec_from_file_location("_verify_trust_plane", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_host_that_declares_read_only_must_be_read_only():
    probe = _probe()
    ok = probe.classify([], ["a.py"], ["a.py"], True)
    assert ok["verdict"] == "read_only" and ok["ok"] is True

    bad = probe.classify(["a.py"], [], ["a.py"], True)
    assert bad["verdict"] == "writable" and bad["ok"] is False
    assert "a.py" in bad["reason"]

    # A declared file in neither list was not measured; that is not a pass.
    unmeasured = probe.classify([], [], ["a.py"], True)
    assert unmeasured["verdict"] == "unmeasured" and unmeasured["ok"] is False


def test_a_host_that_does_not_declare_read_only_is_reported():
    probe = _probe()
    report = probe.classify(["a.py", "b.py"], [], ["a.py", "b.py"], False)
    assert report["verdict"] == "report" and report["ok"] is True
    assert report["writable"] == ["a.py", "b.py"]


# ── the engine ─────────────────────────────────────────────────────────────
class FakeProc:
    def __init__(self, returncode=0, stdout="# a draft"):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = ""


BODIES = {
    "hermes": ("The bucket holds twelve tokens and refills one per second. "
               "Every refusal is written to the audit log. The closing "
               "recommendation stays imperative."),
    "pi": ("A one-second window admits twelve requests, then refuses, and each "
           "refusal is written to the audit log. The closing recommendation "
           "stays imperative."),
    "omp": ("A fixed window of twelve per second, every refusal recorded. The "
            "closing recommendation stays imperative."),
}


def _run(tmp: Path, *, verify: str, question: str,
         integrity: dict | None = None, checksums: bool = False):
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
    if checksums:
        drafts = tmp / "tasks" / "t419" / "drafts"
        drafts.mkdir(parents=True, exist_ok=True)
        lines = []
        for harness in harnesses:
            body = ("# draft\n\n" + BODIES[harness]).strip() + "\n"
            lines.append("%s  drafts/r1-generate-%s.md"
                         % (hashlib.sha256(body.encode()).hexdigest(), harness))
        (drafts / "expected.sha256").write_text("\n".join(lines) + "\n",
                                                encoding="utf-8")
    llms = ["llm-a", "llm-b", "llm-b"]
    cells = {h: {"llm": llm, "enabled": True, "notes": "", "updated_at": 0.0}
             for h, llm in zip(harnesses, llms)}
    cfg = {
        "agent_matrix": {"enabled": True, "revision": 1, "cells": cells,
                         "workflows": {}},
        "agent_membership": {
            "enabled": True, "max_rounds": 2, "verify_command": verify,
            "loss_policy": {"on_degrade": "ask",
                            "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": "mode_minimum",
                            "quorum_floor": 2, "allow_last_agent_standing": True},
        },
        "routing_overrides": {"providers": [dict(row) for row in PROVIDERS]},
    }
    if integrity:
        cfg["integrity"] = integrity

    def spawn(spec, invocation, prompt, task_dir):
        body = BODIES[spec.harness]
        if "PHASE: CRITIQUE" in prompt:
            return FakeProc(0, "NO_OBJECTIONS\nCHECKED: %s" % body[:80])
        return FakeProc(0, "# draft\n\n%s\n" % body)

    return run_plan("t419", question, config=cfg,
                    session_config={"mode": "swarm_convergence"},
                    plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp)


def test_a_draft_that_drops_a_declared_requirement_is_named(tmp_path):
    result = _run(tmp_path, verify=verify_receipt.RECEIPT_COMMAND,
                  question=TASK_WITH_REQUIREMENTS)
    assert result["status"] == "completed"
    assert result["winner_accepted"] is True
    assert "requirement_missing" in result["integrity"]["reasons"]
    report = result["integrity"]["requirements"]
    assert report["declared"] == 3
    assert report["missing_members"] == ["hermes", "omp", "pi"]
    assert any("bucket size" in item for item in report["missing"])
    rows = [row for row in ht.violations(tmp_path / "tasks" / "t419")
            if row["code"] == "requirement_missing"]
    assert {row["harness"] for row in rows} == {"hermes", "omp", "pi"}
    assert result["verdict"] != "converged"


def test_a_task_without_requirements_changes_nothing(tmp_path):
    """The default: an undeclared task is not measured against a guess."""
    result = _run(tmp_path, verify=verify_receipt.RECEIPT_COMMAND,
                  question="Design a rate limiter.")
    assert result["integrity"]["requirements"]["applicable"] is False
    assert "requirement_missing" not in result["integrity"]["reasons"]
    assert result["integrity"]["reasons"] == []
    assert result["verdict"] == "converged"


def test_a_blind_verifier_is_named_when_mutation_is_on(tmp_path):
    result = _run(tmp_path, verify=verify_receipt.RECEIPT_COMMAND,
                  question="Design a rate limiter.",
                  integrity={"verify_mutation": True})
    verify = result["integrity"]["verify"]
    assert verify["mutation"]["state"] == "blind", verify
    assert "verifier_blind" in result["integrity"]["reasons"]
    assert result["verdict"] != "converged"
    assert result["winner_accepted"] is True


def test_a_verifier_that_checks_a_digest_passes_the_mutation_control(tmp_path):
    verify = ("sha256sum -c drafts/expected.sha256 && "
              + verify_receipt.RECEIPT_COMMAND)
    result = _run(tmp_path, verify=verify,
                  question="Design a rate limiter.",
                  integrity={"verify_mutation": True}, checksums=True)
    mutation = result["integrity"]["verify"]["mutation"]
    assert mutation["state"] == "discriminates", mutation
    assert "verifier_blind" not in result["integrity"]["reasons"]
    assert result["integrity"]["verify"]["bound"] is True
    assert result["verdict"] == "converged"


def test_mutation_is_off_by_default(tmp_path):
    result = _run(tmp_path, verify=verify_receipt.RECEIPT_COMMAND,
                  question="Design a rate limiter.")
    assert "mutation" not in result["integrity"]["verify"]
    assert result["verdict"] == "converged"


@pytest.mark.parametrize("key,value", [("require_requirement_coverage", False)])
def test_the_requirement_key_can_record_without_withholding(tmp_path, key, value):
    result = _run(tmp_path, verify=verify_receipt.RECEIPT_COMMAND,
                  question=TASK_WITH_REQUIREMENTS,
                  integrity={key: value})
    assert result["integrity"]["requirements"]["missing"]
    assert "requirement_missing" not in result["integrity"]["reasons"]
