#!/usr/bin/env python3
"""Behavioural tests for the swarm-sequential chain: validation and resolution.

Every test builds a real git repository in `tmp_path` and points a fake harness
command at an executable shell script. No test calls a model or the network; the
"agent" is a script that edits a file and prints, exactly like the plan's
T-SEQ fake-harness tests require.

This module also carries the shared fixture helpers imported by
`test_sequential_git.py` and `test_sequential_records.py`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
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
from adverge.runner import chain_lock, handoff  # noqa: E402
from adverge.runner.engine import _run_verify  # noqa: E402

pytestmark = pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning")

TASK_TEXT = "Improve the artifact described by the task, preserving what already works."

VERIFIER_WORKED = r"""#!/bin/sh
if grep -q REGRESS work.txt 2>/dev/null; then
  printf '%s\n' '{"passed": false, "exit": 1, "checks": {"target": "fail", "suite": "fail"}, "failing_tests": ["tests/test_work.py::test_regressed"]}'
  exit 1
fi
if grep -q DONE work.txt 2>/dev/null; then
  printf '%s\n' '{"passed": true, "exit": 0, "checks": {"target": "pass", "suite": "pass"}, "failing_tests": []}'
  exit 0
fi
printf '%s\n' '{"passed": false, "exit": 1, "checks": {"target": "fail", "suite": "pass"}, "failing_tests": ["tests/test_work.py::test_target"]}'
exit 1
"""

VERIFIER_PLAIN = r"""#!/bin/sh
if grep -q FAILVERIFY work.txt 2>/dev/null; then
  exit 1
fi
exit 0
"""

VERIFIER_BROKEN = r"""#!/bin/sh
exit 127
"""


def _shell(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                          check=check, env=_git_env())


def _git_env() -> dict:
    env = dict(os.environ)
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_SYSTEM"] = os.devnull
    env["GIT_AUTHOR_NAME"] = env["GIT_COMMITTER_NAME"] = "test"
    env["GIT_AUTHOR_EMAIL"] = env["GIT_COMMITTER_EMAIL"] = "test@example.invalid"
    return env


def git(repo: Path, *args: str, check: bool = True) -> str:
    return _shell(["git", *args], repo, check=check).stdout.strip()


def make_script(path: Path, name: str, scenario: dict, script_dir: Path) -> Path:
    """Write one executable fake harness script for `name`."""
    lines = ["#!/bin/sh", "set -u"]
    prompt_log = script_dir / ("%s.prompt" % name)
    lines += [
        'cat > "%s"' % prompt_log,
        'printf "%%s\\n" "%s" >> "%s"' % (name, script_dir / "spawn.log"),
    ]
    if scenario.get("message"):
        lines.append('if [ -n "${PEERFORGE_MESSAGE_PATH:-}" ]; then '
                     'printf "%s\\n" > "$PEERFORGE_MESSAGE_PATH"; fi'
                     % str(scenario["message"]).replace('"', '\\"'))
    if scenario.get("print_secret"):
        lines.append("printf '%s\\n' 'sk-abcdefghijklmnopqrstuvwx'")
    for text in scenario.get("append") or []:
        lines.append("printf '%%s\\n' '%s' >> work.txt" % (text.replace("'", ""),))
    for text in scenario.get("create") or []:
        lines.append("printf '%s\\n' '%s' > %s"
                     % (text.replace("'", ""),
                        str(scenario["create_name"] if "create_name" in scenario
                            else "new-file.txt").replace("'", "")))
    if scenario.get("artifact"):
        lines.append('printf "artifact\\n" > tasks/run-artifact.txt')
    if scenario.get("doc"):
        lines.append('printf "doc change\\n" > doc.md')
    if scenario.get("sleep"):
        lines.append("sleep %s" % scenario["sleep"])
    if scenario.get("glob_pathspec"):
        lines += ["git update-index --assume-unchanged starZZZ.txt",
                  "printf 'MUTATED\\n' >> starZZZ.txt",
                  "printf 'new file\\n' > 'star*.txt'"]
    if scenario.get("edit_git_config"):
        lines.append('printf "[user]\\n" >> "%s/.git/config"'
                     % scenario["edit_git_config"])
    if scenario.get("edit_git_hook"):
        lines.append('printf "#!/bin/sh\\nexit 0\\n" > "%s/.git/hooks/pre-commit"'
                     % scenario["edit_git_hook"])
    if scenario.get("delete_test"):
        lines.append('rm -f %s' % scenario["delete_test"])
    if scenario.get("add_test"):
        lines.append('mkdir -p tests; printf "def test_new():\n    assert True\n" '
                     '> %s' % scenario["add_test"])
    if scenario.get("spec_edit"):
        lines.append('printf "spec change\\n" >> spec.md')
    if scenario.get("contract_edit"):
        lines.append('printf "tampered\\n" >> adverge/contracts/sequential_handoff.md')
    if scenario.get("leave_env"):
        lines.append('printf "SECRET=1\\n" > .env')
    if scenario.get("bigfile"):
        lines.append('printf "x" > big.bin; i=0; while [ $i -lt 200 ]; do '
                     'printf "xxxxxxxxxxxxxxxx" >> big.bin; i=$((i+1)); done')
    if scenario.get("deny_stage"):
        lines += ['printf "SECRET=1\\n" > .env', 'git add -f .env',
                  'printf "source change\\n" >> work.txt', 'rm -f .env']
    if scenario.get("write_operator"):
        lines.append('printf "operator write\\n" > "%s/operator-extra.txt"'
                     % scenario["write_operator"])
    if scenario.get("expectations_edit"):
        payload = ('{"acceptance": ["suite", "target"], '
                   '"non_regression": ["suite"], "changed": true}')
        lines.append('printf %%s\\n \'%s\' > "%s"'
                     % (payload, scenario["expectations_edit"]))
    if scenario.get("commit"):
        lines += ['git -c user.name=fake -c user.email=fake@invalid add -A',
                  'git -c user.name=fake -c user.email=fake@invalid '
                  'commit -qm "agent commit"']
    if scenario.get("commit_operator"):
        lines.append('git -C "%s" -c user.name=op -c user.email=op@invalid '
                     'commit --allow-empty -qm "operator commit"'
                     % scenario["commit_operator"])
    if scenario.get("rename"):
        lines += ['git mv work.txt renamed.txt']
    code = int(scenario.get("exit", 0))
    lines += ["exit %d" % code, ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    path.chmod(0o755)
    return path


class Repo:
    def __init__(self, root: Path, script_dir: Path, config: dict,
                 verifier: Path | None):
        self.root = root
        self.script_dir = script_dir
        self.config = config
        self.verifier = verifier

    def spawn_log(self) -> list[str]:
        path = self.script_dir / "spawn.log"
        if not path.exists():
            return []
        return [line for line in path.read_text().splitlines() if line.strip()]

    def prompt(self, agent: str) -> str:
        path = self.script_dir / ("%s.prompt" % agent)
        return path.read_text() if path.exists() else ""

    def git(self, *args: str, check: bool = True) -> str:
        return git(self.root, *args, check=check)

    def branch(self, task_id: str = "task-1") -> str | None:
        code = _shell(["git", "rev-parse", "--verify", "--quiet",
                       "refs/heads/seq/%s" % task_id], self.root, check=False)
        return code.stdout.strip() or None

    def ref(self, ref: str) -> str | None:
        proc = _shell(["git", "rev-parse", "--verify", "--quiet", ref],
                      self.root, check=False)
        return proc.stdout.strip() or None

    def path(self, task_id: str = "task-1") -> Path:
        return self.root / "tasks" / task_id

    def run(self, *, task_id: str = "task-1", sequence=None, modes=None,
            session=None, config_extra=None, cost_tracker=None,
            task_description: str = TASK_TEXT, task_dir=None, repo_root=None):
        config = json.loads(json.dumps(self.config))
        if config_extra:
            config.update(config_extra)
        if modes is not None:
            config.setdefault("modes", {})["swarm_sequential"] = modes
        session_config = {"mode": "swarm_sequential"}
        if session is not None:
            session_config.update(session)
        return chain_mod.run(
            task_id, task_description, sequence=sequence, config=config,
            session_config=session_config, repo_root=repo_root or self.root,
            task_dir=task_dir, cost_tracker=cost_tracker)


def make_repo(tmp_path: Path, *,
              harnesses=("hermes", "omp", "prime-agent"),
              scenarios=None,
              verify: str = "worked",
              agents_yaml: str | None = None,
              matrix_pool=None,
              extra_files: dict | None = None,
              task_text: str = TASK_TEXT) -> Repo:
    """Build a real git repo with fake harness commands and a verifier."""
    root = tmp_path / "repo"
    root.mkdir(parents=True)
    _shell(["git", "init", "-q", "-b", "main"], root)
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "user.name", "test")
    (root / ".gitignore").write_text("tasks/\n")
    (root / "work.txt").write_text("ok\n")
    (root / "development" / "code" / "adverge" / "contracts").mkdir(parents=True)
    (root / "development" / "code" / "adverge" / "contracts" / "sequential_handoff.md").write_text(
        handoff.load_contract(), encoding="utf-8")
    (root / "spec.md").write_text("# Spec\n\nBaseline.\n")
    script_dir = tmp_path / "scripts"
    script_dir.mkdir()
    scenarios = dict(scenarios or {})
    agents = []
    if agents_yaml is not None:
        (root / "agents.yaml").write_text(agents_yaml)
    else:
        for harness in harnesses:
            scenario = dict(scenarios.get(harness) or {})
            scenario.setdefault("message", "changed work.txt for %s" % harness)
            script = make_script(script_dir / ("%s.sh" % harness), harness,
                                 scenario, script_dir)
            agents.append({
                "id": "%s-agent" % harness,
                "harness": harness,
                "command": ["/bin/sh", str(script), harness],
                "api_backend": "", "api_base": "",
            })
        (root / "agents.yaml").write_text(
            json.dumps({"agents": agents}, indent=2) + "\n")
    verifier = None
    config: dict = {"agents": agents} if agents else {}
    if verify == "worked":
        verifier = script_dir / "verify.sh"
        verifier.write_text(VERIFIER_WORKED)
        verifier.chmod(0o755)
        config["agent_membership"] = {"verify_command": "/bin/sh %s" % verifier}
    elif verify == "plain":
        verifier = script_dir / "verify-plain.sh"
        verifier.write_text(VERIFIER_PLAIN)
        verifier.chmod(0o755)
        config["agent_membership"] = {"verify_command": "/bin/sh %s" % verifier}
    elif verify == "broken":
        verifier = script_dir / "verify-broken.sh"
        verifier.write_text(VERIFIER_BROKEN)
        verifier.chmod(0o755)
        config["agent_membership"] = {"verify_command": "/bin/sh %s" % verifier}
    if matrix_pool:
        cells = {}
        for harness in ("hermes", "omp", "prime-agent"):
            cells[harness] = {"harness": harness, "llm": "llm-%s" % harness,
                              "enabled": True}
        config["agent_matrix"] = {
            "enabled": True, "revision": 1, "cells": cells,
            "workflows": {"default": {"members": {
                harness: "active" for harness in matrix_pool}}}}
    for name, content in (extra_files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    return Repo(root, script_dir, config, verifier)


def _assert_refused(result, code: str):
    assert result["status"] == "failed", result
    assert result["code"] == code, result
    assert result["error"]["code"] == code
    assert result["spawned_harnesses"] == 0


# ── the frozen vocabularies ─────────────────────────────────────────────
def test_error_code_vocabulary_is_the_24_from_the_plan_plus_the_prohibition():
    """PART 413 added one code, and the vocabulary stays closed.

    The plan's 24 are unchanged; `E_SEQ_PROHIBITED_HARNESS` is the refusal the
    chain needed and did not have — a chain edits a real worktree, so a registry
    entry naming an excluded vendor must fail there as it fails in `run_plan`.
    """
    assert len(chain_mod.ERROR_CODES) == 25
    assert len(set(chain_mod.ERROR_CODES)) == 25
    assert "E_SEQ_PROHIBITED_HARNESS" in chain_mod.ERROR_CODES
    assert "E_SEQ_SKIPPED" not in chain_mod.ERROR_CODES
    assert chain_mod.STATUSES == ("completed", "no_lift", "no_improvement",
                                  "skipped", "aborted", "failed", "interrupted")
    assert set(chain_mod.DECISIONS) == {"accepted", "rejected_regression",
                                        "no_change", "failed", "skipped"}
    assert set(chain_mod.LIFTS) == {"improved", "regressed", "flat", "unknown",
                                    "no_change", "skipped", "failed"}
    assert chain_mod.STOP_REASONS == (
        "stop_rule", "regression_abort", "commit_failed", "git_violation",
        "operator_moved", "chain_timeout", "worktree_failed", "budget",
        "step_budget", "cancelled", "health_skipped", "stale",
        "contract_invalid", None)


def test_exit_code_mapping():
    assert chain_mod.exit_code({"status": "completed"}) == 0
    assert chain_mod.exit_code({"status": "failed"}) == 2
    for status in ("no_lift", "no_improvement", "skipped", "aborted",
                   "interrupted"):
        assert chain_mod.exit_code({"status": status}) == 1


# ── T-SEQ-03: length and pool refusals ──────────────────────────────────
def test_single_entry_sequence_refuses_use_solo(tmp_path):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes"])
    _assert_refused(result, "E_SEQ_USE_SOLO")
    assert repo.branch() is None
    assert repo.spawn_log() == []
    assert not (repo.path() / "seq.json").exists()


def test_one_harness_pool_refuses_pool_too_small(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes",))
    result = repo.run(sequence=["hermes", "omp"])
    _assert_refused(result, "E_SEQ_POOL_TOO_SMALL")
    assert result["pool_size"] == 1
    assert result["error"]["pool"] == ["hermes"]


def test_empty_sequence_refuses_e_seq_empty(tmp_path):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=[])
    _assert_refused(result, "E_SEQ_EMPTY")


def test_sequence_longer_than_max_steps_refuses_too_long(tmp_path):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes", "omp", "prime-agent"],
                      modes={"max_steps": 2})
    _assert_refused(result, "E_SEQ_TOO_LONG")
    assert repo.spawn_log() == []


def test_max_steps_above_pool_is_clamped_not_refused(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"], modes={"max_steps": 99})
    assert result["status"] == "completed", result
    assert result["spawned_harnesses"] == 2
    snapshot = json.loads((repo.path() / "seq.json").read_text())
    assert snapshot["max_steps_effective"] == 2  # clamped to the pool, not refused


def test_omitted_max_steps_is_the_resolved_sequence_length(tmp_path):
    repo = make_repo(tmp_path, harnesses=("hermes", "omp", "prime-agent"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    snapshot = json.loads((repo.path() / "seq.json").read_text())
    assert snapshot["max_steps"] is None
    assert snapshot["max_steps_effective"] == 2
    assert result["status"] == "completed"


# ── T-SEQ-04 / T-SEQ-17: resolution, duplicates, membership, health ─────
def test_unknown_agent_refuses_unknown_agent(tmp_path):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes", "not-a-harness"])
    _assert_refused(result, "E_SEQ_UNKNOWN_AGENT")
    assert result["error"]["entry"] == "not-a-harness"
    assert repo.spawn_log() == []


def test_duplicate_by_agent_id_then_harness_refuses(tmp_path):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes-agent", "hermes"])
    _assert_refused(result, "E_SEQ_DUPLICATE_HARNESS")
    assert result["error"]["first_position"] == 1
    assert result["error"]["attempted_position"] == 2
    assert repo.spawn_log() == []


def test_case_sensitive_agent_names_are_unknown(tmp_path):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes", "Hermes"])
    _assert_refused(result, "E_SEQ_UNKNOWN_AGENT")


def test_known_harness_outside_workflow_pool_is_inactive(tmp_path):
    repo = make_repo(tmp_path, matrix_pool=("hermes", "omp"))
    result = repo.run(sequence=["hermes", "prime-agent"])
    _assert_refused(result, "E_SEQ_INACTIVE_HARNESS")
    assert result["error"]["harness"] == "prime-agent"
    assert set(result["error"]["pool"]) == {"hermes", "omp"}


def test_unhealthy_at_launch_refuses(tmp_path):
    repo = make_repo(tmp_path)
    # Replace one agent's command with an unset command_env, declared-but-unavailable.
    agents = json.loads((repo.root / "agents.yaml").read_text())
    for row in agents["agents"]:
        if row["harness"] == "omp":
            row.pop("command", None)
            row["command_env"] = "PF_SEQ_MISSING_COMMAND_ENV"
    (repo.root / "agents.yaml").write_text(json.dumps(agents))
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "mark omp unavailable")
    result = repo.run(sequence=["hermes", "omp"])
    _assert_refused(result, "E_SEQ_UNHEALTHY")
    assert result["error"]["health"]["command"] == "missing"
    assert "PF_SEQ_MISSING_COMMAND_ENV" in result["error"]["health"]["reason"]


def test_unhealthy_at_launch_skip_records_skipped_step_and_continues(tmp_path):
    repo = make_repo(tmp_path, scenarios={"omp": {"append": ["DONE"]},
                                          "hermes": {"append": ["DONE"]}})
    agents = json.loads((repo.root / "agents.yaml").read_text())
    for row in agents["agents"]:
        if row["harness"] == "hermes":
            row.pop("command", None)
            row["command_env"] = "PF_SEQ_MISSING_COMMAND_ENV"
    (repo.root / "agents.yaml").write_text(json.dumps(agents))
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "mark hermes unavailable")
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"on_unhealthy_at_launch": "skip"})
    assert result["spawned_harnesses"] == 1, result
    assert result["skipped_harnesses"] == 1
    assert result["steps"][0]["decision"] == "skipped"
    assert result["steps"][1]["decision"] == "accepted"
    assert result["status"] == "completed"
    assert repo.spawn_log() == ["omp"]


# ── T-SEQ-21: backend uniformity ────────────────────────────────────────
def _rewrite_agents(repo: Repo, mutate) -> None:
    data = json.loads((repo.root / "agents.yaml").read_text())
    mutate(data["agents"])
    (repo.root / "agents.yaml").write_text(json.dumps(data))
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "agents edit")


def test_mixed_backend_refused(tmp_path):
    repo = make_repo(tmp_path)
    _rewrite_agents(repo, lambda rows: [row.update(api_backend="deepseek-chat",
                                                  api_base="https://api.deepseek.com/v1")
                                        if row["harness"] == "hermes" else None
                                        for row in rows])
    result = repo.run(sequence=["hermes", "omp"])
    _assert_refused(result, "E_SEQ_MIXED_BACKEND")


def test_one_absent_backend_refused(tmp_path):
    repo = make_repo(tmp_path)
    _rewrite_agents(repo, lambda rows: [row.update(api_backend="deepseek-chat")
                                        if row["harness"] == "hermes" else None
                                        for row in rows])
    result = repo.run(sequence=["hermes", "omp"])
    _assert_refused(result, "E_SEQ_MIXED_BACKEND")


def test_both_absent_backend_is_vacuous_and_passes(tmp_path):
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    assert result["backend_control"] == "vacuous"


def test_require_uniform_backend_false_records_distinct(tmp_path):
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    _rewrite_agents(repo, lambda rows: [row.update(api_backend="deepseek-chat")
                                        if row["harness"] == "hermes" else None
                                        for row in rows])
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"require_uniform_backend": False})
    assert result["status"] == "completed", result
    assert result["backend_control"] == "distinct"


# ── T-SEQ-46/56: strict request + precedence ─────────────────────────────
def test_sequence_comes_from_strict_request_record(tmp_path):
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    task_dir = repo.path()
    task_dir.mkdir(parents=True)
    (task_dir / "research_request.json").write_text(json.dumps({
        "mode": "swarm_sequential", "sequence": ["omp", "hermes"]}))
    result = repo.run()
    assert repo.spawn_log() == ["omp", "hermes"], result
    assert result["sequence"] == ["omp", "hermes"]


def test_null_request_sequence_is_bad_config_not_a_fallback(tmp_path):
    repo = make_repo(tmp_path)
    task_dir = repo.path()
    task_dir.mkdir(parents=True)
    (task_dir / "research_request.json").write_text(json.dumps({
        "mode": "swarm_sequential", "sequence": None}))
    result = repo.run()
    _assert_refused(result, "E_SEQ_BAD_CONFIG")
    assert repo.spawn_log() == []


def test_malformed_request_sequence_is_bad_config(tmp_path):
    repo = make_repo(tmp_path)
    task_dir = repo.path()
    task_dir.mkdir(parents=True)
    (task_dir / "research_request.json").write_text(json.dumps({
        "mode": "swarm_sequential", "sequence": "hermes,omp"}))
    result = repo.run()
    _assert_refused(result, "E_SEQ_BAD_CONFIG")


def test_session_swarm_sequential_overrides_session_sequence(tmp_path):
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    result = repo.run(session={"sequence": ["hermes", "omp"],
                               "swarm_sequential": {"sequence": ["omp", "hermes"]}})
    assert repo.spawn_log() == ["omp", "hermes"], result


def test_mode_block_sequence_is_used_when_no_override(tmp_path):
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    repo.config.setdefault("modes", {})["swarm_sequential"] = {
        "sequence": ["omp", "hermes"]}
    result = repo.run()
    assert repo.spawn_log() == ["omp", "hermes"], result


def test_agents_flag_is_refused_for_sequential(tmp_path):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes", "omp"],
                      session={"agents": ["hermes", "omp"]})
    _assert_refused(result, "E_SEQ_BAD_CONFIG")
    assert "--agents" in result["error"]["message"]


# ── config shape / task-id safety / settings ────────────────────────────
@pytest.mark.parametrize("task_id", ["../escape", "bad/name", "trailing.", "x.lock"])
def test_unsafe_task_id_refused(tmp_path, task_id):
    repo = make_repo(tmp_path)
    result = repo.run(task_id=task_id, sequence=["hermes", "omp"])
    _assert_refused(result, "E_SEQ_INVALID_TASK_ID")
    assert repo.spawn_log() == []


@pytest.mark.parametrize("setting,value", [
    ("on_regression", "explode"),
    ("stop_after", 0),
    ("step_timeout_s", -1),
    ("commit_prefix", "Bad Prefix!"),
    ("baseline_adapter", "directory"),
])
def test_invalid_setting_refused(tmp_path, setting, value):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes", "omp"], modes={setting: value})
    code = ("E_SEQ_BASELINE_ADAPTER" if setting == "baseline_adapter"
            else "E_SEQ_BAD_CONFIG")
    _assert_refused(result, code)


def test_unknown_session_override_refused(tmp_path):
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes", "omp"],
                      session={"swarm_sequential": {"not_a_setting": 1}})
    _assert_refused(result, "E_SEQ_BAD_CONFIG")


def test_not_a_git_work_tree_refused(tmp_path, monkeypatch):
    outside = tmp_path / "plain"
    outside.mkdir()
    monkeypatch.chdir(outside)
    config = {"agents": [{"id": "hermes-agent", "harness": "hermes",
                          "command": ["/bin/sh", "-c", "true"]}]}
    result = chain_mod.run("task-1", TASK_TEXT, sequence=["hermes", "omp"],
                           config=config, session_config={"mode": "swarm_sequential"},
                           repo_root=None, task_dir=outside / "tasks" / "task-1")
    _assert_refused(result, "E_SEQ_BAD_CONFIG")
    assert "git work tree" in result["error"]["message"]


def test_contract_is_the_pinned_package_copy():
    sha, text = handoff.pinned_sha256()
    assert len(sha) == 64
    assert "## Prior work context" in text
    assert "{prior_state_lede}" in text
    assert handoff.contract_path() == handoff.Path(
        handoff.__file__).resolve().parents[1] / "contracts" / "sequential_handoff.md"


def test_a_no_change_chain_still_writes_the_answer(tmp_path):
    repo = make_repo(tmp_path, scenarios={"hermes": {}, "omp": {}})
    result = repo.run(sequence=["hermes", "omp"])

    assert result["status"] in ("no_improvement", "completed")
    final = repo.path() / "final" / "stage_output.md"
    assert final.exists()
    text = final.read_text(encoding="utf-8")
    assert "Sequential result" in text
    assert "changed work.txt for" in text
    assert result["final_output"] == str(final)

def test_an_aborted_chain_writes_no_final_answer(tmp_path):
    """Aborted is not completed: the earlier step must not become the answer."""
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"), verify="none")
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"chain_timeout_s": 0.000001})
    assert result["status"] == "aborted", result
    assert result["stop_reason"] == "chain_timeout"
    assert result["final_output"] is None
    assert not (repo.path() / "final" / "stage_output.md").exists()

def test_the_final_answer_is_the_committed_artifact_not_the_message(tmp_path):
    """A completed chain publishes what the winning commit changed."""
    repo = make_repo(tmp_path,
                     scenarios={"hermes": {"append": ["DONE FINAL-ARTIFACT-A"]},
                                "omp": {"append": ["DONE FINAL-ARTIFACT-B"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] == "completed", result
    text = Path(result["final_output"]).read_text(encoding="utf-8")
    assert "## Deliverable" in text
    assert "FINAL-ARTIFACT-B" in text
    assert "## Step report" in text



# ── PART 484: no sequence means E_SEQ_EMPTY, never a pool default ────────
def test_an_absent_sequence_is_refused_not_replaced_by_the_pool(tmp_path):
    """A bare `run --mode swarm_sequential` must not execute a chain nobody
    authored. The old fallback picked the first two pool harnesses; the
    documented contract is `E_SEQ_EMPTY`."""
    repo = make_repo(tmp_path)
    result = repo.run()          # no sequence anywhere
    _assert_refused(result, "E_SEQ_EMPTY")
    assert repo.spawn_log() == []


def test_the_launch_snapshot_is_finalised_with_its_terminal_state(tmp_path):
    """`seq.json` used to stay a launch record forever; it now names status,
    winner and the commits a reader needs after the run."""
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] in ("completed", "no_improvement")
    snapshot = json.loads(
        (Path(result["task_dir"]) / "seq.json").read_text(encoding="utf-8"))
    assert snapshot.get("status") == result["status"]
    assert "finished_at" in snapshot
    assert "winner" in snapshot


# ── the deliverable bounds (§483.1, PART 483) ─────────────────────────────
def _commit_files(tmp_path: Path, files: dict) -> tuple[Path, str]:
    """A repository with one commit containing `files` (name -> text)."""
    root = tmp_path / "bounded-repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "baseline.txt").write_text("baseline\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "baseline")
    for name, body in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "bounded files")
    return root, git(root, "rev-parse", "HEAD")


def _bounded_chain(root: Path) -> chain_mod.Chain:
    chain = chain_mod.Chain("t483", TASK_TEXT, repo_root=root,
                            task_dir=root / "tasks" / "t483")
    chain.repo_root = root.resolve()
    chain.task_dir = root / "tasks" / "t483"
    chain.task_dir.mkdir(parents=True, exist_ok=True)
    return chain


def test_the_deliverable_names_at_most_fifty_files(tmp_path):
    files = {"f%03d.txt" % index: "body\n" for index in range(55)}
    root, sha = _commit_files(tmp_path, files)
    rows = _bounded_chain(root)._committed_artifacts(sha)
    assert len(rows) == 50
    assert all(row["path"].startswith("f") for row in rows)


def test_the_deliverable_budget_omits_a_file_it_cannot_carry(tmp_path):
    root, sha = _commit_files(tmp_path, {"large.txt": "z" * 70_000,
                                         "small.txt": "ok\n"})
    rows = _bounded_chain(root)._committed_artifacts(sha)
    omitted = [row for row in rows if row.get("note")]
    assert omitted and omitted[0]["path"] == "large.txt"
    assert "budget is exhausted" in omitted[0]["note"]
    assert sum(len(row.get("text") or "") for row in rows) <= 60_000


def test_a_file_over_the_per_file_cap_is_truncated(tmp_path):
    root, sha = _commit_files(tmp_path, {"huge.txt": "h" * 250_000})
    rows = _bounded_chain(root)._committed_artifacts(sha, limit_chars=1_000_000)
    assert len(rows) == 1
    assert "[... file truncated at 200000 chars ...]" in rows[0]["text"]
    assert len(rows[0]["text"]) < 250_000


def test_a_no_improvement_chain_without_an_accepted_commit_reports_only(tmp_path):
    """No accepted commit: the last spawned step is a report, not an answer."""
    root, _sha = _commit_files(tmp_path, {"unused.txt": "unused\n"})
    chain = _bounded_chain(root)
    message = tmp_path / "message.md"
    message.write_text("A report, not an accepted answer\n", encoding="utf-8")
    chain.steps = [{"n": 1, "agent": "hermes", "harness": "hermes",
                    "decision": "rejected", "spawned": True, "commit": "",
                    "message_path": str(message)}]
    path = chain._write_final_answer("no_improvement", None)
    text = Path(path).read_text(encoding="utf-8")
    assert "## Step report" in text
    assert "## Deliverable" not in text
    assert "No step was accepted" in text


# ── PART 484: every step opens an invocation ledger ─────────────────────
def test_every_step_opens_an_invocation_ledger_and_records_its_context(tmp_path):
    """INV-6809: the identical InvocationScope every product ships is opened
    for a chain step, and the step record carries the composed-plan facts."""
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] in ("completed", "no_improvement")
    second = next(step for step in result["steps"] if step["n"] == 2)
    context = second.get("context") or {}
    assert context.get("schema_version") == 1
    assert "ladder" in (context.get("prior") or {}).get("triggers", [])
    ledger = (Path(result["task_dir"]) / "seq" / "invocations"
              / ("step-2-" + str(second["harness"])) / "context.jsonl")
    assert ledger.is_file(), "the step's invocation ledger was not written"
    assert "tokens_est" in ledger.read_text(encoding="utf-8")
