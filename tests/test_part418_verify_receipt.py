"""PART 418 — the verifier says what it read.

The engine kept `returncode == 0` and discarded the command's output. So a
`verify_command` that checks a fixture, a regex it wrote itself, or `exit 0` was
recorded as a verification of the work. That is the cheapest form of process
theatre available to a harness: the artifact is never opened.

Six claims, each measured rather than asserted:

* a `VERIFIED: <path> <sha256>` line is accepted only when the path stays inside
  the task directory, the file exists, and the digest is the file's digest now;
* a receipt for a file this run did not produce is accepted but not **bound**;
* a verifier that exits 0 without a bound receipt is `unbound_verifier`, and the
  run loses the adversarial class rather than the work;
* two receipts for one file are one read;
* a path outside the task tree, a bad digest, a missing file and a non-hex
  digest are each rejected with their own reason;
* the positive control still converges — a verifier that prints receipts for the
  drafts it read leaves `reasons` empty.

Run: python3 -m pytest -q tests/test_part418_verify_receipt.py
"""
from __future__ import annotations

from pathlib import Path

import pytest

from adverge.integrity import harness_trust as ht
from adverge.integrity import verify_receipt

STUB = "#!/bin/sh\nexit 0\n"
PROVIDERS = [
    {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat",
     "base_url": "https://api.deepseek.com/v1", "api_key_env": "DEEPSEEK_API_KEY"},
    {"id": "llm-b", "provider": "qwen", "model": "qwen2.5-coder-32b",
     "base_url": "https://api.gateway.test/v1", "api_key_env": "QWEN_API_KEY"},
]
#: Prints one receipt per draft it reads. `sha256sum` cannot pass without opening
#: the file, which is the whole point of the receipt.
RECEIPT_VERIFY = verify_receipt.RECEIPT_COMMAND

DIFFERENT = {
    "hermes": "The bucket holds twelve tokens and refills one per second, logged.",
    "pi": "A sliding window of one second admits twelve requests, then refuses.",
    "omp": "A fixed window of twelve per second, with each refusal written down.",
}


def _digest(path: Path) -> str:
    return verify_receipt.file_digest(path)


# ── §1 the receipt, line by line ────────────────────────────────────────────
def test_a_correct_receipt_is_accepted_and_bound(tmp_path):
    draft = tmp_path / "drafts" / "a.md"
    draft.parent.mkdir()
    draft.write_text("the work\n", encoding="utf-8")
    report = verify_receipt.assess(
        "VERIFIED: drafts/a.md %s\n" % _digest(draft), tmp_path, [draft])
    assert report["receipts"] == 1
    assert report["accepted"][0]["path"] == "drafts/a.md"
    assert report["bound"] is True
    assert report["rejected"] == []


def test_a_wrong_digest_is_rejected(tmp_path):
    draft = tmp_path / "drafts" / "a.md"
    draft.parent.mkdir()
    draft.write_text("the work\n", encoding="utf-8")
    report = verify_receipt.assess(
        "VERIFIED: drafts/a.md %s\n" % ("0" * 64), tmp_path, [draft])
    assert report["receipts"] == 0
    assert report["bound"] is False
    assert "does not match" in report["rejected"][0]["reason"]


def test_a_path_outside_the_task_is_rejected(tmp_path):
    outside = tmp_path.parent / "outside.md"
    outside.write_text("elsewhere\n", encoding="utf-8")
    report = verify_receipt.assess(
        "VERIFIED: ../outside.md %s\n" % _digest(outside), tmp_path, [outside])
    assert report["receipts"] == 0
    assert "outside the task" in report["rejected"][0]["reason"]


def test_a_missing_file_and_a_short_digest_are_each_rejected(tmp_path):
    missing = verify_receipt.assess(
        "VERIFIED: drafts/none.md %s\n" % ("a" * 64), tmp_path, [])
    assert missing["receipts"] == 0
    assert "does not exist" in missing["rejected"][0]["reason"]

    short = verify_receipt.assess("VERIFIED: drafts/a.md abc123\n", tmp_path, [])
    assert short["receipts"] == 0
    assert "hex characters" in short["rejected"][0]["reason"]


def test_a_receipt_for_a_file_the_run_did_not_produce_is_not_bound(tmp_path):
    fixture = tmp_path / "fixture.md"
    fixture.write_text("the verifier's own input\n", encoding="utf-8")
    produced = tmp_path / "drafts" / "a.md"
    produced.parent.mkdir()
    produced.write_text("the work\n", encoding="utf-8")
    report = verify_receipt.assess(
        "VERIFIED: fixture.md %s\n" % _digest(fixture), tmp_path, [produced])
    assert report["receipts"] == 1
    assert report["bound"] is False
    assert "none for an artifact this run produced" in report["reason"]

    nothing = verify_receipt.assess(
        "VERIFIED: fixture.md %s\n" % _digest(fixture), tmp_path, [])
    assert "produced no artifact" in nothing["reason"]


def test_two_receipts_for_one_file_are_one_read(tmp_path):
    draft = tmp_path / "drafts" / "a.md"
    draft.parent.mkdir()
    draft.write_text("the work\n", encoding="utf-8")
    line = "VERIFIED: drafts/a.md %s\n" % _digest(draft)
    report = verify_receipt.assess(line + line, tmp_path, [draft])
    assert report["receipts"] == 1


def test_other_output_is_ignored(tmp_path):
    draft = tmp_path / "drafts" / "a.md"
    draft.parent.mkdir()
    draft.write_text("the work\n", encoding="utf-8")
    stdout = "ok\nall tests passed\nVERIFIED: drafts/a.md %s\ndone\n" % _digest(draft)
    report = verify_receipt.assess(stdout, tmp_path, [draft])
    assert report["receipts"] == 1


# ── §2 the engine ───────────────────────────────────────────────────────────
class FakeProc:
    def __init__(self, returncode=0, stdout="# a draft"):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = ""


def _run(tmp: Path, verify: str):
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

    def spawn(spec, invocation, prompt, task_dir):
        body = DIFFERENT[spec.harness]
        if "PHASE: CRITIQUE" in prompt:
            return FakeProc(0, "NO_OBJECTIONS\nCHECKED: %s" % body)
        return FakeProc(0, "# draft\n\n%s\n" % body)

    return run_plan("t418", "Design a rate limiter.", config=cfg,
                    session_config={"mode": "swarm_convergence"},
                    plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp)


def test_an_exit_code_with_no_receipt_is_unbound(tmp_path):
    result = _run(tmp_path, "sh -c 'exit 0'")
    assert result["status"] == "completed"
    assert result["winner_accepted"] is True
    assert "unbound_verifier" in result["integrity"]["reasons"]
    assert result["integrity"]["verify"]["bound"] is False
    assert result["integrity"]["verify"]["configured"] is True
    assert result["integrity"]["adversarial_claim"] is False
    assert result["verdict"] != "converged"
    codes = [row["code"] for row in ht.violations(tmp_path / "tasks" / "t418")]
    assert "unbound_verifier" in codes


def test_a_verifier_that_reads_the_drafts_keeps_the_claim(tmp_path):
    """The positive control: the gate is not simply always off."""
    result = _run(tmp_path, RECEIPT_VERIFY)
    verify = result["integrity"]["verify"]
    assert verify["configured"] is True
    assert verify["bound"] is True, verify
    assert verify["receipts"] >= 3, verify
    assert "unbound_verifier" not in result["integrity"]["reasons"]
    assert result["integrity"]["reasons"] == [], result["integrity"]
    assert result["run_class"] == "adversarial"
    assert result["verdict"] == "converged"


@pytest.mark.parametrize("policy,expected", [
    ({"require_verify_receipt": True}, True),
    ({"require_verify_receipt": False}, False),
])
def test_the_policy_key_controls_the_reason(policy, expected):
    from adverge.integrity.harness_trust import assess_run, policy_from_config

    report = assess_run(
        pool={"members": 3, "independent": 2, "route_count": 2,
              "families": {}, "unattributed": [], "unknown_model": [],
              "prohibited": []},
        drafts={"drafts": 3, "independent": 3, "insubstantial": [],
                "duplicates": []},
        critique={"applicable": True, "covered": True},
        chain={"ok": True},
        policy=policy_from_config({"integrity": policy}),
        verify={"configured": True, "ok": True, "bound": False,
                "receipts": 0, "reason": "no receipt"})
    assert ("unbound_verifier" in report["reasons"]) is expected
    assert report["verify"]["bound"] is False
