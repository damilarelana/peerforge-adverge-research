#!/usr/bin/env python3
"""Records, handoff, verification, decisions and events (plan §6.6–§6.13).

Everything asserted here is a recorded artifact or an observed side effect of a
real chain run: prompts saved by the fake harness, `record.json` / `verify.json`
/ `handoff.json` / `result.json`, bus events, commit messages, and the honest
`unverified` / `unknown` states the plan requires when a verifier has no ids.
"""

from __future__ import annotations

import json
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

from adverge.bus import events as bus  # noqa: E402
from adverge.runner import chain as chain_mod  # noqa: E402
from adverge.runner import handoff  # noqa: E402

from test_swarm_sequential_chain import (  # noqa: E402
    TASK_TEXT,
    _assert_refused,
    git,
    make_repo,
)

PLACEHOLDERS_VALUES = {
    "prior_state_lede": handoff.PRIOR_STATE_LEDE_WITH_PRIOR,
    "prev_step_agent": "hermes", "prev_step_decision": "accepted",
    "head_owner_agent": "hermes", "head_commit": "a" * 40,
    "step_n": 2, "step_total": 3, "expectations_ref": "task+verify",
    "expectations_sha256": "b" * 64, "acceptance_checks": "pytest",
    "baseline_ref": "git:" + "a" * 40, "known_working": "none recorded",
    "base_commit": "a" * 40, "prev_commit": "a" * 40,
    "diff_stat": "1 file changed, 2 insertions(+)",
    "verification_summary": "passed", "remaining_pool": "omp",
    "prior_state_note": "Previous step outcome: accepted.",
    "message_path": "/tmp/work/message.txt",
    "acceptance_state": "known", "spec_ref": "none",
    # PART 479: the earlier steps' own reports, already quoted and bounded by
    # `handoff.render_prior_outputs`.
    "prior_outputs": "### Step 1 \u2014 hermes (accepted, aaaaaaaaaaaa)\n\n> first report",
}


def _load(path: Path) -> dict:
    return json.loads(Path(path).read_text())


# ── T-SEQ-13: no verifier is `unverified`, never `passed` ───────────────
def test_no_verifier_records_unverified_and_never_passed(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"), verify="none",
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    for step in result["steps"]:
        assert step["verification"]["state"] == "unverified"
        assert step["verification"]["passed"] is None
        assert step["lift"] == "unknown"
        assert step["decision"] == "accepted"  # acceptance unknown + non-empty diff
        assert step["acceptance"]["state"] == "unknown"
    baseline = _load(repo.path() / "seq" / "baseline.json")
    assert baseline["report"]["state"] == "unverified"
    assert baseline["report"]["passed"] is None


def test_configured_verifier_that_cannot_start_refuses_before_any_spawn(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"), verify="broken")
    result = repo.run(sequence=["hermes", "omp"])
    _assert_refused(result, "E_SEQ_VERIFY_UNAVAILABLE")
    assert result["error"]["report"]["reason"] == "cannot_start"
    assert repo.spawn_log() == []
    assert repo.branch() is None


def test_verifier_timeout_after_a_step_aborts_and_never_passes(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"), verify="none",
                     scenarios={"hermes": {"append": ["DONE", "SLEEP"]},
                                "omp": {"append": ["DONE"]}})
    verifier = repo.script_dir / "verify-slow.sh"
    verifier.write_text(
        "#!/bin/sh\n"
        "if grep -q SLEEP work.txt 2>/dev/null; then sleep 5; fi\n"
        'printf \'%s\\n\' \'{"passed": true, "exit": 0, "checks": {"target": "pass"}, "failing_tests": []}\'\n'
        "exit 0\n")
    verifier.chmod(0o755)
    repo.config["agent_membership"] = {"verify_command": "/bin/sh %s" % verifier}
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"verify_timeout_s": 1})
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_VERIFY_UNAVAILABLE"
    assert result["error"]["report"]["reason"] == "verify_timeout"
    assert result["spawned_harnesses"] == 1


# ── T-SEQ-19: no test ids means lift unknown, and it never stops early ──
def test_plain_verifier_gives_unknown_lift_and_never_trips_the_stop_rule(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp", "prime-agent"),
                     verify="plain",
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]},
                                "prime-agent": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp", "prime-agent"],
                      modes={"stop_on_no_lift": True, "stop_after": 2})
    assert result["status"] == "completed", result
    assert result["spawned_harnesses"] == 3
    assert [step["lift"] for step in result["steps"]] == ["unknown"] * 3
    assert result["stop_reason"] is None


# ── T-SEQ-18: the stop rule and its resets ──────────────────────────────
def test_two_flat_steps_trip_the_stop_rule(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp", "prime-agent"),
                     verify="worked",
                     scenarios={"hermes": {"append": ["MARK"]},
                                "omp": {"append": ["MARK"]},
                                "prime-agent": {"append": ["MARK"]}})
    result = repo.run(sequence=["hermes", "omp", "prime-agent"],
                      modes={"stop_on_no_lift": True, "stop_after": 2})
    assert result["status"] == "no_lift", result
    assert result["stop_reason"] == "stop_rule"
    assert result["spawned_harnesses"] == 2
    assert repo.spawn_log() == ["hermes", "omp"]
    assert [step["lift"] for step in result["steps"]] == ["flat", "flat"]


def test_regressed_step_resets_the_stop_rule_counter(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp", "prime-agent"),
                     verify="worked",
                     scenarios={"hermes": {"append": ["MARK"]},
                                "omp": {"append": ["REGRESS"]},
                                "prime-agent": {"append": ["MARK"]}})
    result = repo.run(sequence=["hermes", "omp", "prime-agent"],
                      modes={"stop_on_no_lift": True, "stop_after": 2,
                             "on_regression": "revert"})
    # flat, regressed (resets), flat -> counter is 1, so the chain runs to its end
    assert result["status"] in ("no_improvement", "completed"), result
    assert result["spawned_harnesses"] == 3
    assert result["stop_reason"] is None
    assert [step["lift"] for step in result["steps"]] == ["flat", "regressed",
                                                         "flat"]


# ── T-SEQ-27: lift compares against the last accepted step ──────────────
def test_lift_after_a_rejected_step_compares_against_the_last_accepted(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp", "prime-agent"),
                     verify="worked",
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["REGRESS"]},
                                "prime-agent": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp", "prime-agent"])
    step1, rejected, step3 = result["steps"]
    assert step1["decision"] == "accepted"
    assert rejected["decision"] == "rejected_regression"
    assert step3["baseline_step"] == 1
    assert step3["baseline_commit"] == step1["commit"]
    assert step3["lift"] == "flat"


# ── T-SEQ-52: acceptance when the checks cannot answer ─────────────────
def test_unknown_acceptance_default_accepts_a_non_regressing_diff(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"), verify="plain",
                     scenarios={"hermes": {"doc": True},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    assert result["steps"][0]["decision"] == "accepted"
    assert result["steps"][0]["acceptance"]["state"] == "unknown"
    assert result["steps"][0]["acceptance"]["result"] == "accepted"


def test_unknown_acceptance_reject_refuses_the_step(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"), verify="plain",
                     scenarios={"hermes": {"doc": True},
                                "omp": {"doc": True}})
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"on_unknown_acceptance": "reject"})
    assert result["status"] == "no_improvement", result
    assert all(step["decision"] == "rejected_regression"
               for step in result["steps"])
    assert result["promoted"] is None


# ── T-SEQ-06 / T-SEQ-07: the prompts ────────────────────────────────────
def test_step_one_prompt_is_system_prompt_plus_task_verbatim(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    prompt = repo.prompt("hermes")
    message_path = repo.path() / "seq" / "step-1-hermes" / "message.txt"
    expected = handoff.system_prompt(str(message_path)) + "\n\n" + TASK_TEXT
    assert prompt.strip() == expected.strip()
    assert "## Prior work context" not in prompt
    assert "no add, commit, push" in prompt  # the no-git rule is in the prompt


def test_step_two_prompt_is_the_pinned_handoff_block(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    prompt = repo.prompt("omp")
    step1 = result["steps"][0]
    assert "## Prior work context" in prompt
    assert "| Previous step | hermes (accepted) |" in prompt
    assert "| Head owner | hermes at %s |" % step1["commit"] in prompt
    assert "| Step | 2 of 2 |" in prompt
    assert "| Base commit | %s |" % step1["commit"] in prompt
    assert "| Verification | passed |" in prompt
    # the block is the pinned contract with substitutions, byte-for-byte modulo
    # the substituted values and the escaped cells.
    assert handoff.load_contract().split("\n")[0] in prompt
    assert result["contract_sha256"] == handoff.pinned_sha256()[0]
    snapshot = _load(repo.path() / "seq.json")
    assert snapshot["contract_sha256"] == result["contract_sha256"]


def test_step_two_prompt_uses_none_lede_when_no_prior_spawn(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    agents = json.loads((repo.root / "agents.yaml").read_text())
    for row in agents["agents"]:
        if row["harness"] == "hermes":
            row.pop("command", None)
            row["command_env"] = "PF_SEQ_MISSING_COMMAND_ENV"
    (repo.root / "agents.yaml").write_text(json.dumps(agents))
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "hermes unavailable")
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"on_unhealthy_at_launch": "skip",
                             "on_unhealthy": "skip"})
    assert result["spawned_harnesses"] == 1, result
    prompt = repo.prompt("omp")
    assert "No earlier step produced a commit" in prompt
    assert "| Previous step | hermes (skipped) |" in prompt


# ── T-SEQ-36: the contract is pinned outside the worktree ──────────────
def test_worktree_contract_edit_does_not_change_the_next_prompt_or_commit(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"contract_edit": True,
                                           "append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    step1 = result["steps"][0]
    assert step1["staged_paths"] == ["work.txt"]
    changed = repo.git("show", "--name-only", "--format=", step1["commit"]).split()
    assert "adverge/contracts/sequential_handoff.md" not in changed
    prompt = repo.prompt("omp")
    assert "tampered" not in prompt
    pinned_tail = handoff.load_contract().strip().splitlines()[-1]
    pinned_tail = pinned_tail.replace("{head_owner_agent}", "hermes")
    assert pinned_tail in prompt
    # the chain's record still names the pinned copy
    assert step1["contract_sha256"] == handoff.pinned_sha256()[0]


# ── T-SEQ-57: the handoff caps ─────────────────────────────────────────
def test_handoff_caps_thousands_of_ids_to_8kib_with_an_overflow_note():
    values = dict(PLACEHOLDERS_VALUES)
    values["known_working"], _ = handoff.render_ids(
        ["tests/test_%d.py::test_%d" % (n, n) for n in range(5000)])
    values["verification_summary"], _ = handoff.render_ids(
        ["tests/test_x.py::test_fail_%d" % n for n in range(500)])
    block, truncated = handoff.render(handoff.load_contract(), values)
    assert truncated is True
    assert len(block.encode("utf-8")) <= handoff.CAP_BYTES
    assert "more in record.json" in block
    # the full sets are not in the block
    assert "test_4999" not in block


def test_handoff_escapes_table_delimiters_and_newlines():
    values = dict(PLACEHOLDERS_VALUES)
    hostile = "tests/test_a.py::test_|_pipe\n## injected heading `code`"
    values["verification_summary"], _ = handoff.render_ids([hostile])
    block, _truncated = handoff.render(handoff.load_contract(), values)
    assert not any(line.startswith("## injected") for line in block.splitlines())
    assert "\\|" in block
    assert "\\`" in block
    table_rows = [line for line in block.splitlines() if line.startswith("|")]
    assert len(table_rows) == 14


# ── events ─────────────────────────────────────────────────────────────
def test_chain_emits_started_decided_and_done_events(tmp_path):
    captured = []

    def sink(event, payload):
        captured.append((event, payload))

    bus.register_subscriber(sink)
    try:
        repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                         scenarios={"hermes": {"append": ["DONE"]},
                                    "omp": {"append": ["DONE"]}})
        result = repo.run(sequence=["hermes", "omp"])
    finally:
        bus.unregister_subscriber(sink)
    assert result["status"] == "completed"
    started = [p for e, p in captured if e == "seq_step_started"]
    decided = [p for e, p in captured if e == "seq_step_decided"]
    done = [p for e, p in captured if e == "seq_done"]
    assert [p["agent"] for p in started] == ["hermes", "omp"]
    assert all(p["mode"] == "swarm_sequential" for p in started)
    assert [p["decision"] for p in decided] == ["accepted", "accepted"]
    assert done and done[-1]["status"] == "completed"
    assert done[-1]["promoted"]["step"] == 2
    assert done[-1]["spawned_harnesses"] == 2
    json.dumps(captured)  # every payload is JSON-safe


# ── records ────────────────────────────────────────────────────────────
def test_records_carry_the_documented_fields(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    task_dir = repo.path()
    snapshot = _load(task_dir / "seq.json")
    for key in ("schema_version", "task_id", "mode", "workflow", "active_pool",
                "pool_size", "sequence", "sequence_length", "sequence_source",
                "max_steps", "settings", "expectations_ref",
                "expectations_resolved", "expectations_sha256",
                "expectations_mode", "acceptance_checks", "baseline_ref",
                "baseline_adapter", "known_working", "operator_head",
                "contract_sha256", "test_tamper", "test_roots",
                "pin_test_config", "max_concurrent_chains", "lock_slot",
                "backend_control", "created_at"):
        assert key in snapshot, key
    assert snapshot["sequence"] == ["hermes", "omp"]
    assert snapshot["pool_size"] == 2
    record = _load(task_dir / "seq" / "step-1-hermes" / "record.json")
    for key in ("schema_version", "n", "agent", "harness", "spawned",
                "api_backend", "api_base", "api_backend_observed",
                "base_commit", "commit", "baseline_ref_before",
                "baseline_ref_after", "expectations_sha256",
                "worktree_head_before", "worktree_head_after",
                "operator_head_before", "operator_head_after",
                "remaining_pool_before", "remaining_pool_after",
                "harness_reused", "diff_stat", "staged_paths",
                "message_sha256", "verification", "acceptance",
                "known_working_preserved", "decision", "kept_at_head", "lift",
                "baseline_step", "baseline_commit", "health", "error",
                "seconds", "worktree_path", "prompt_sha256",
                "contract_sha256", "tests_added", "tests_removed",
                "tests_modified", "tamper_check", "spec_modified",
                "budget_before", "budget_after", "step_budget",
                "step_budget_overshoot", "lock_wait_s"):
        assert key in record, key
    assert record["known_working_preserved"]["checked"] == ["suite"]
    assert record["baseline_step"] is None  # step 1 compares to the baseline
    run_record = _load(task_dir / "result.json")
    assert run_record["mode"] == "swarm_sequential"
    assert run_record["status"] == "completed"
    assert run_record["promoted"]["commit"] == repo.branch()
    assert run_record["record_tampered"] is False
    assert set(run_record["record_hashes"]) >= {
        str(task_dir / "seq.json"), str(task_dir / "seq" / "handoff.json"),
        str(task_dir / "seq" / "step-1-hermes" / "record.json")}
    handoff_doc = _load(task_dir / "seq" / "handoff.json")
    assert handoff_doc["steps"] == result["steps"]
    assert handoff_doc["spawned_harnesses"] == 2
    assert handoff_doc["stop_reason"] is None


def test_remaining_pool_dwindles_and_a_full_pool_ends_the_chain(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    step1, step2 = result["steps"]
    # the pool's own order is ROSTER order (omp before hermes), not sequence order
    assert step1["remaining_pool_before"] == ["omp", "hermes"]
    assert step1["remaining_pool_after"] == ["omp"]
    assert step2["remaining_pool_before"] == ["omp"]
    assert step2["remaining_pool_after"] == []
    assert result["pool_size"] == 2
    assert result["spawned_harnesses"] + result["skipped_harnesses"] == 2


def test_agent_log_is_redacted_and_capped(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"print_secret": True,
                                           "append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    log = (repo.path() / "seq" / "step-1-hermes" / "agent.log").read_text()
    assert "[REDACTED]" in log
    assert "sk-abcdefghijklmnopqrstuvwx" not in log


def test_agent_message_trailers_are_stripped_from_the_commit_body(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"],
                                           "message": "Agent: spoofed attribution"},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    body = repo.git("show", "-s", "--format=%B", result["steps"][0]["commit"])
    assert "Agent: spoofed attribution" not in body
    assert "Agent: hermes" in body
    assert "Run: swarm_sequential" in body
    assert "Base: %s" % result["steps"][0]["base_commit"] in body


# ── T-SEQ-39: spec edits are task artifacts, recorded ──────────────────
def test_spec_edit_is_committed_and_recorded(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"spec_edit": True,
                                           "append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"spec_path": "spec.md"})
    assert result["status"] == "completed", result
    step1 = result["steps"][0]
    assert step1["spec_modified"] is True
    assert step1["spec_sha256_after"]
    assert "spec.md" in step1["staged_paths"]
    snapshot = _load(repo.path() / "seq.json")
    assert snapshot["spec_path"] == "spec.md"
    assert snapshot["spec_sha256"] != step1["spec_sha256_after"]


# ── T-SEQ-42/43/45: chain timeout, all-skipped, stop file ──────────────
def test_chain_timeout_aborts_before_the_first_spawn(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"))
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"chain_timeout_s": 0.000001})
    assert result["status"] == "aborted", result
    assert result["stop_reason"] == "chain_timeout"
    assert repo.spawn_log() == []
    assert list((repo.path() / "seq").glob("step-*/tree")) == []


def test_all_steps_health_skipped_gives_status_skipped(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"))
    agents = json.loads((repo.root / "agents.yaml").read_text())
    for row in agents["agents"]:
        row.pop("command", None)
        row["command_env"] = "PF_SEQ_MISSING_COMMAND_ENV"
    (repo.root / "agents.yaml").write_text(json.dumps(agents))
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "all unavailable")
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"on_unhealthy": "skip",
                             "on_unhealthy_at_launch": "skip"})
    assert result["status"] == "skipped", result
    assert result["stop_reason"] == "health_skipped"
    assert result["spawned_harnesses"] == 0
    assert result["skipped_harnesses"] == 2
    assert result["promoted"] is None
    # the branch stays at the base commit for inspection; nothing was applied
    assert repo.branch() == repo.git("rev-parse", "HEAD").strip()
    assert repo.spawn_log() == []


def test_operator_stop_file_cancels_at_the_step_boundary(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    task_dir = repo.path()
    task_dir.mkdir(parents=True)
    (task_dir / "research_stop.json").write_text("{}")
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "aborted", result
    assert result["stop_reason"] == "cancelled"
    assert repo.spawn_log() == []


# ── T-SEQ-55: per-step budget keeps the later share ────────────────────
def _cost_agents(repo, costs):
    data = json.loads((repo.root / "agents.yaml").read_text())
    for row in data["agents"]:
        if row["harness"] in costs:
            row["cost_per_call_usd"] = costs[row["harness"]]
    (repo.root / "agents.yaml").write_text(json.dumps(data))
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "prices")


def test_step_budget_skip_continues_and_later_share_is_intact(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    _cost_agents(repo, {"hermes": 0.06, "omp": 0.02})
    from adverge.subsystems.cost_tracker import CostTracker

    tracker = CostTracker("task-1")
    result = repo.run(sequence=["hermes", "omp"], cost_tracker=tracker,
                      session={"max_cost_usd": 0.10})
    assert result["status"] == "completed", result
    first, second = result["steps"]
    assert first["decision"] == "failed"
    assert first["error"]["reason"] == "step_budget"
    assert first["step_budget_overshoot"] is True
    assert first["step_budget"] == 0.05
    assert second["spawned"] is True
    assert second["decision"] == "accepted"
    assert result["spawned_harnesses"] == 2


def test_step_budget_abort_stops_the_chain(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    _cost_agents(repo, {"hermes": 0.06, "omp": 0.02})
    from adverge.subsystems.cost_tracker import CostTracker

    tracker = CostTracker("task-1")
    result = repo.run(sequence=["hermes", "omp"], cost_tracker=tracker,
                      session={"max_cost_usd": 0.10},
                      modes={"on_step_budget": "abort"})
    assert result["status"] == "aborted", result
    assert result["stop_reason"] == "step_budget"
    assert repo.spawn_log() == ["hermes"]


# ── handoff JSON is valid even with control characters in a message ────
def test_handoff_json_is_valid_with_hostile_message_text(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"],
                                           "message": "line|pipe `tick` \x1b[31mred"},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    _load(repo.path() / "seq" / "handoff.json")
    _load(repo.path() / "result.json")


# ── T-SEQ-40: expectations immutability vs baseline mode ───────────────
def _expectations_repo(tmp_path, scenario_extra):
    repo = make_repo(
        tmp_path, harnesses=("hermes", "omp"),
        scenarios={"hermes": dict({"append": ["DONE"]}, **scenario_extra),
                   "omp": {"append": ["DONE"]}},
        extra_files={
            ".gitignore": "tasks/\nexpectations.json\n",
            "expectations.json": json.dumps(
                {"acceptance": ["target"], "non_regression": ["suite"]}),
        })
    return repo


def test_expectations_change_in_immutable_mode_aborts(tmp_path):
    repo = _expectations_repo(
        tmp_path, {"expectations_edit": str(tmp_path / "repo" / "expectations.json")})
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"expectations": "expectations.json"})
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_EXPECTATIONS_CHANGED"
    assert result["spawned_harnesses"] == 1
    # step 1 ran and committed; the abort happened at step 2's boundary
    assert result["steps"][0]["decision"] == "accepted"


def test_expectations_change_in_baseline_mode_is_recorded_and_continues(tmp_path):
    repo = _expectations_repo(
        tmp_path, {"expectations_edit": str(tmp_path / "repo" / "expectations.json")})
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"expectations": "expectations.json",
                             "expectations_mode": "baseline"})
    assert result["status"] == "completed", result
    assert result["expectations_modified"] is True
    handoff_doc = _load(repo.path() / "seq" / "handoff.json")
    assert handoff_doc["expectations_modified"] is True


def test_worktree_creation_failure_aborts_with_worktree_failed(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"))
    seq_dir = repo.path() / "seq"
    seq_dir.mkdir(parents=True)
    seq_dir.chmod(0o500)
    try:
        result = repo.run(sequence=["hermes", "omp"])
    finally:
        seq_dir.chmod(0o700)
    assert result["status"] == "aborted", result
    assert result["error"]["code"] == "E_SEQ_WORKTREE_FAILED"
    assert result["stop_reason"] == "worktree_failed"
    assert repo.spawn_log() == []


# ── T-SEQ-35: a deleted test is a regression; an added one is not lift ──
def test_deleting_a_baseline_test_is_classified_as_a_regression(tmp_path):
    repo = make_repo(
        tmp_path, harnesses=("hermes", "omp"), verify="plain",
        scenarios={"hermes": {"delete_test": "tests/test_work.py",
                              "append": ["MARK"]},
                   "omp": {"append": ["MARK"]}},
        extra_files={"tests/test_work.py": "def test_work():\n    assert True\n"})
    result = repo.run(sequence=["hermes", "omp"])
    step1 = result["steps"][0]
    assert "tests/test_work.py" in step1["tests_removed"]
    assert step1["lift"] == "regressed"
    assert step1["decision"] == "rejected_regression"
    assert step1["kept_at_head"] is False


def test_adding_a_passing_test_alone_is_not_improved(tmp_path):
    repo = make_repo(
        tmp_path, harnesses=("hermes", "omp"), verify="worked",
        scenarios={"hermes": {"add_test": "tests/test_new.py",
                              "append": ["MARK"]},
                   "omp": {"append": ["MARK"]}},
        extra_files={"tests/test_work.py": "def test_work():\n    assert True\n"})
    result = repo.run(sequence=["hermes", "omp"])
    step1 = result["steps"][0]
    assert "tests/test_new.py" in step1["tests_added"]
    assert step1["lift"] == "flat"  # the baseline failing set did not shrink


def test_every_placeholder_row_in_the_table_is_substitutable():
    template = "\n".join("{%s}" % name for name in handoff.PLACEHOLDERS)
    block, _truncated = handoff.render(template, PLACEHOLDERS_VALUES)
    for name in handoff.PLACEHOLDERS:
        assert "{%s}" % name not in block
    assert "{" not in block


# ── T-SEQ-41: the BaselineStore adapter contract (§6.0) ─────────────────
def test_directory_baseline_runs_the_interface_without_git(tmp_path):
    from adverge.runner import baseline as baseline_mod

    root = tmp_path / "doc_baseline"
    root.mkdir()
    (root / "a.txt").write_text("alpha\n")
    (root / "prompt.md").write_text("# prompt\n")
    store = baseline_mod.DirectoryBaseline(root)
    assert isinstance(store, baseline_mod.BaselineStore)

    base = store.snapshot(None)
    assert base.startswith("dir:")
    assert store.exists(base)

    work = tmp_path / "work"
    store.materialize(base, work)
    assert (work / "a.txt").read_text() == "alpha\n"

    (work / "a.txt").write_text("alpha improved\n")
    (work / "extra.txt").write_text("added\n")
    store.stage(work, ["a.txt"])
    committed = store.commit(work, "improve a")
    assert committed.startswith("dir:")
    assert store.exists(committed)

    change = store.diff(base, committed)
    assert [row["path"] for row in change["paths"]] == ["a.txt"]
    assert change["paths"][0]["status"] == "M"

    store.restore(base)
    assert (root / "a.txt").read_text() == "alpha\n"


def test_git_worktree_baseline_implements_the_protocol(tmp_path):
    from adverge.runner import baseline as baseline_mod

    repo = make_repo(tmp_path, harnesses=("hermes", "omp"))
    base_sha = repo.git("rev-parse", "HEAD")
    store = baseline_mod.GitWorktreeBaseline(repo.root)
    assert isinstance(store, baseline_mod.BaselineStore)
    ref = store.snapshot("HEAD")
    assert ref == "git:%s" % base_sha
    assert store.exists(ref)

    tree = tmp_path / "baseline-tree"
    store.materialize(ref, tree)
    (tree / "work.txt").write_text("changed in the working copy\n")
    store.stage(tree, ["work.txt"])
    committed = store.commit(tree, "adapter commit", pathspec=["work.txt"])
    assert committed.startswith("git:")
    assert store.exists(committed)
    change = store.diff(ref, committed)
    assert [row["path"] for row in change["paths"]] == ["work.txt"]
    assert store.restore(ref) == repo.root
    repo.git("worktree", "remove", "--force", str(tree))
    repo.git("worktree", "prune")


def test_chain_records_baseline_ref_through_the_adapter(tmp_path):
    from adverge.runner import baseline as baseline_mod

    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    base_sha = repo.git("rev-parse", "HEAD")
    assert isinstance(baseline_mod.build_baseline("git-worktree", repo.root),
                      baseline_mod.GitWorktreeBaseline)
    assert isinstance(baseline_mod.build_baseline("directory", repo.root),
                      baseline_mod.DirectoryBaseline)
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    snapshot = _load(repo.path() / "seq.json")
    assert snapshot["baseline_adapter"] == "git-worktree"
    # the "git:" prefix is the adapter's, not a constant in the chain
    assert snapshot["baseline_ref"] == "git:%s" % base_sha
    assert result["baseline_ref"] == "git:%s" % base_sha
    for step in result["steps"]:
        assert step["baseline_ref_before"].startswith("git:")
        assert step["baseline_ref_after"].startswith("git:")
    assert result["promoted"]["ref"] == "git:%s" % result["promoted"]["commit"]
