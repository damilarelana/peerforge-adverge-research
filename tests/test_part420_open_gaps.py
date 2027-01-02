"""PART 420 — the four gaps a deterministic measurement can close.

* **§2 weakening without deletion** — `fidelity.assess_tone` diffs aligned
  sentences for a modal downgrade, a lost negation and an added hedge. Measured
  always; withholding is opt-in (`require_hedge_free_revision`), because
  softening a sentence is sometimes the correction.
* **§4 the sequential chain's verifier** — `Chain._receipt_report` validates the
  same `VERIFIED:` lines inside the step worktree and stores them in the step
  record. No verdict changes: the chain makes no convergence claim.
* **§5 load moved between members** — `fidelity.detect_moves` fingerprints every
  draft pair and names a passage removed from one and added to another.
* **§10 the post is not a measurement** — `scripts/benchmark_provenance_audit.py`
  fails if product code names the post's benchmarks, so "no gate reads them" is
  enforced rather than asserted.

Every finding has a control: unchanged text is `intact`, a paraphrase that keeps
the modal is not a downgrade, an unchanged peer receives no move, and the real
tree passes the provenance audit.

Run: python3 -m pytest -q tests/test_part420_open_gaps.py
"""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path

import pytest

from adverge.integrity import fidelity
from adverge.integrity import harness_trust as ht
from adverge.integrity import verify_receipt

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
STUB = "#!/bin/sh\nexit 0\n"
PROVIDERS = [
    {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat",
     "base_url": "https://api.deepseek.com/v1", "api_key_env": "DEEPSEEK_API_KEY"},
    {"id": "llm-b", "provider": "qwen", "model": "qwen2.5-coder-32b",
     "base_url": "https://api.gateway.test/v1", "api_key_env": "QWEN_API_KEY"},
]

PASSAGE = ("The retention policy evicts the oldest entry first and writes every "
           "eviction to the audit log together with the request identifier so "
           "an operator can correlate a throttle with a slow client.")

STRICT = ("# Closing requirement\n\nThe implementation must reject a negative "
          "capacity at construction time and must never fall back to a default.\n")
SOFT = ("# Closing requirement\n\nThe implementation should reject a negative "
        "capacity at construction time and may fall back to a default.\n")


# ── §2 tone ────────────────────────────────────────────────────────────────
def test_a_modal_downgrade_is_measured():
    report = fidelity.assess_tone(STRICT, SOFT)
    assert report["applicable"] is True
    assert report["hedged"] is True
    codes = [row["code"] for row in report["findings"]]
    assert "modal_downgrade" in codes
    assert "negation_removed" in codes


def test_an_unchanged_draft_is_intact():
    report = fidelity.assess_tone(STRICT, STRICT)
    assert report["hedged"] is False
    assert report["findings"] == []


def test_a_paraphrase_that_keeps_the_modal_is_not_a_downgrade():
    paraphrase = ("# Closing requirement\n\nA negative capacity must be rejected "
                  "at construction time, and the implementation must never "
                  "substitute a default.\n")
    report = fidelity.assess_tone(STRICT, paraphrase)
    assert report["hedged"] is False, report


def test_an_added_hedge_is_advisory_not_a_withhold():
    report = fidelity.assess_tone(
        "The report states the limit.",
        "The report generally states the limit.")
    codes = [row["code"] for row in report["findings"]]
    assert codes == ["hedge_added"]
    assert report["hedged"] is False


def test_tone_is_not_applicable_to_an_empty_side():
    assert fidelity.assess_tone("", STRICT)["applicable"] is False


# ── §5 movement ────────────────────────────────────────────────────────────
def test_a_passage_removed_from_one_draft_and_added_to_another_is_a_move():
    before = {"a": "# A\n\n%s\n\nA-only note.\n" % PASSAGE,
              "b": "# B\n\nB-only note, unrelated in every way.\n"}
    after = {"a": "# A\n\nA-only note.\n",
             "b": "# B\n\nB-only note, unrelated in every way.\n\n%s\n" % PASSAGE}
    report = fidelity.detect_moves(before, after)
    assert report["moves"], report
    move = report["moves"][0]
    assert (move["from"], move["to"]) == ("a", "b")
    assert move["shingles"] >= fidelity.MOVE_MIN_SHINGLES


def test_a_deletion_with_no_recipient_is_not_a_move():
    before = {"a": "# A\n\n%s\n" % PASSAGE, "b": "# B\n\n%s\n" % PASSAGE}
    after = {"a": "# A\n\n", "b": "# B\n\n%s\n" % PASSAGE}
    assert fidelity.detect_moves(before, after)["moves"] == []


def test_a_paraphrased_recipient_is_not_a_move():
    before = {"a": "# A\n\n%s\n" % PASSAGE, "b": "# B\n\nnothing here.\n"}
    after = {"a": "# A\n\n", "b": "# B\n\nOld entries leave first; the log holds "
                                        "the request id.\n"}
    assert fidelity.detect_moves(before, after)["moves"] == []


# ── §4 the chain records receipts ──────────────────────────────────────────
def test_the_chain_binds_a_receipt_to_the_worktree(tmp_path):
    from adverge.runner.chain import Chain

    target = tmp_path / "src" / "app.py"
    target.parent.mkdir()
    target.write_text("print('work')\n", encoding="utf-8")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    report = Chain._receipt_report(
        "VERIFIED: src/app.py %s\n" % digest, tmp_path)
    assert report["receipts"] == 1
    assert report["bound"] is True


def test_a_chain_verifier_that_names_nothing_is_unbound(tmp_path):
    from adverge.runner.chain import Chain

    report = Chain._receipt_report("all tests passed\n", tmp_path)
    assert report["receipts"] == 0
    assert report["bound"] is False
    assert "no `VERIFIED:` line" in report["reason"]


# ── §10 the provenance audit ───────────────────────────────────────────────
def _audit():
    path = CHECKOUT / "development" / "code" / "scripts" / "benchmark_provenance_audit.py"
    spec = importlib.util.spec_from_file_location("_bench_audit", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_product_tree_names_no_post_benchmark():
    report = _audit().scan(ROOT)
    assert report["ok"] is True, report["findings"]
    assert report["scanned"] > 100


def test_a_product_file_that_names_one_is_a_finding(tmp_path):
    (tmp_path / "adverge").mkdir()
    (tmp_path / "adverge" / "x.py").write_text(
        "# HALVALS was 9.2\n", encoding="utf-8")
    report = _audit().scan(tmp_path)
    assert report["ok"] is False
    assert report["findings"][0]["target"] == "HALVALS"


# ── the engine ─────────────────────────────────────────────────────────────
class FakeProc:
    def __init__(self, returncode=0, stdout="# a draft"):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = ""


def _run(tmp: Path, *, spawn, integrity: dict | None = None, rounds: int = 2):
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
            "enabled": True, "max_rounds": rounds,
            "verify_command": verify_receipt.RECEIPT_COMMAND,
            "loss_policy": {"on_degrade": "ask",
                            "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": "mode_minimum",
                            "quorum_floor": 2, "allow_last_agent_standing": True},
        },
        "routing_overrides": {"providers": [dict(row) for row in PROVIDERS]},
    }
    if integrity:
        cfg["integrity"] = integrity
    return run_plan("t420", "Design a rate limiter.", config=cfg,
                    session_config={"mode": "swarm_convergence"},
                    plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp)


def _tone_spawn():
    bodies = {
        "hermes": STRICT + "\nHermes adds a bucket of twelve tokens.\n",
        "pi": STRICT + "\nPi adds a one-second refill window.\n",
        "omp": STRICT + "\nOmp adds a refusal counter per client.\n",
    }

    def spawn(spec, invocation, prompt, task_dir):
        if "PHASE: CRITIQUE" in prompt:
            return FakeProc(0, "OBJECTION: tighten the closing requirement")
        if "PHASE: REVISE" in prompt:
            return FakeProc(0, SOFT + "\n%s-specific revision note.\n" % spec.harness)
        return FakeProc(0, bodies[spec.harness])
    return spawn


def test_a_hedged_revision_is_measured_even_when_it_does_not_withhold(tmp_path):
    result = _run(tmp_path, spawn=_tone_spawn())
    tone = result["integrity"]["tone"]
    assert tone["applicable"] is True
    assert set(tone["hedged"]) == {"hermes", "omp", "pi"}
    assert "revision_hedged" not in result["integrity"]["reasons"]
    assert result["status"] == "completed"


def test_the_hedging_key_makes_it_withhold(tmp_path):
    result = _run(tmp_path, spawn=_tone_spawn(),
                  integrity={"require_hedge_free_revision": True})
    assert "revision_hedged" in result["integrity"]["reasons"]
    rows = [row for row in ht.violations(tmp_path / "tasks" / "t420")
            if row["code"] == "revision_hedged"]
    assert {row["harness"] for row in rows} == {"hermes", "omp", "pi"}
    assert result["winner_accepted"] is True
    assert result["verdict"] != "converged"


def test_a_passage_moved_between_revisions_is_named(tmp_path):
    def spawn(spec, invocation, prompt, task_dir):
        if "PHASE: CRITIQUE" in prompt:
            return FakeProc(0, "OBJECTION: the retention section is verbose")
        if "PHASE: REVISE" in prompt:
            if spec.harness == "hermes":
                return FakeProc(0, "# Hermes\n\nHermes keeps its own note.\n")
            if spec.harness == "omp":
                return FakeProc(0, "# Omp\n\nOmp keeps its own note.\n\n%s\n" % PASSAGE)
            return FakeProc(0, "# Pi\n\nPi keeps its own note here.\n")
        if spec.harness == "hermes":
            return FakeProc(0, "# Hermes\n\n%s\n\nHermes keeps its own note.\n" % PASSAGE)
        if spec.harness == "omp":
            return FakeProc(0, "# Omp\n\nOmp keeps its own note.\n")
        return FakeProc(0, "# Pi\n\nPi keeps its own note here.\n")

    result = _run(tmp_path, spawn=spawn, rounds=1)
    movement = result["integrity"]["movement"]
    assert movement["applicable"] is True
    assert any(row["from"] == "hermes" and row["to"] == "omp"
               for row in movement["moves"]), movement
    assert "revision_weakened" not in result["integrity"]["reasons"]
