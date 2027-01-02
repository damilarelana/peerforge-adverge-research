"""PART 374 T-SEQ-33/45/47/58/59: the production entry, stop, status and events.

The chain is a real mode, but it is reached through the same dispatcher every
other AC mode uses: `peerforge research run --mode swarm_sequential --sequence
a,b` must write the ordered list into `research_request.json`, call
`adverge.pipeline.entry.run_pipeline` — never `pre_generate` as well — and map
the chain status to the documented exit codes. These tests stub the chain
(`adverge.runner.chain.run`) rather than spawn a harness: the entry contract is
what is under test, and the chain's own behaviour has its own tests.
"""
from __future__ import annotations

import importlib
import json
import urllib.error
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


ROOT = _repo_root(1)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "development" / "code" / "gui" / "backend"))

from adverge.bus import events  # noqa: E402
from adverge.retrieval import cli  # noqa: E402

import ask_routes  # noqa: E402
import research_routes  # noqa: E402
import research_ux_routes  # noqa: E402
import runs_routes  # noqa: E402

SEQ_MODE = "swarm_sequential"


@pytest.fixture()
def tasks(monkeypatch, tmp_path):
    root = tmp_path / "tasks"
    root.mkdir()
    monkeypatch.setattr(cli, "tasks_root", lambda: root)
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: root)
    monkeypatch.setattr(runs_routes, "_tasks_root", lambda: root)
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: root)
    # research_ux_routes imported `_tasks_dir` by value at import time.
    monkeypatch.setattr(research_ux_routes, "_tasks_dir", lambda: root)
    return root


def _chain_result(**overrides) -> dict:
    result = {
        "schema_version": 1,
        "task_id": "t",
        "mode": SEQ_MODE,
        "status": "completed",
        "stop_reason": None,
        "error": None,
        "code": None,
        "promoted": {"step": 2, "agent": "omp", "ref": "git:beef",
                   "commit": "beefbeef"},
        "steps": [{"n": 1, "agent": "hermes", "decision": "accepted"},
                  {"n": 2, "agent": "omp", "decision": "accepted"}],
        "sequence": ["hermes", "omp"],
        "pool_size": 6,
        "spawned_harnesses": ["hermes", "omp"],
        "skipped_harnesses": [],
        "branch": "seq/t",
        "contract_sha256": "cafe",
    }
    result.update(overrides)
    return result


def _record_pipeline(monkeypatch, recorded: dict, result: dict | None = None):
    """Replace the pipeline entry with a recorder for the AC branch."""
    import adverge.pipeline.entry as entry_mod
    import adverge.retrieval.pipeline_hook as hook

    monkeypatch.setattr(
        hook, "pre_generate",
        lambda *args, **kwargs: {"research": {"phase": "absent"}})

    def run_pipeline(task_id, task_description, session_config=None):
        recorded.update(task_id=task_id, task=task_description,
                        session_config=session_config, cwd=Path.cwd())
        out = _chain_result(task_id=task_id)
        if result:
            out.update(result)
        return out

    monkeypatch.setattr(entry_mod, "run_pipeline", run_pipeline)


class _Boom:
    """A monkeypatched function that fails the test if it is ever called."""

    def __init__(self, name: str):
        self.name = name
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("%s must not run in this branch" % self.name)


# ── T-SEQ-33: the AC branch ─────────────────────────────────────────────────


def test_run_sequence_reaches_run_pipeline_with_research_evidence(tasks, monkeypatch, capsys):
    import adverge.retrieval.pipeline_hook as hook

    recorded: dict = {}
    _record_pipeline(monkeypatch, recorded)
    calls = []

    def fake_pre_generate(task_id, task, category, config, force=False, options=None):
        calls.append({"task_id": task_id, "options": dict(options or {})})
        return {"research": {"phase": "absent"}}

    monkeypatch.setattr(hook, "pre_generate", fake_pre_generate)

    code = cli.main(["run", "Does X work?", "--mode", SEQ_MODE,
                     "--sequence", "hermes,omp"])
    assert code == 0, capsys.readouterr().out
    assert len(calls) == 1
    assert calls[0]["options"].get("research_for_ac") is True

    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == SEQ_MODE
    assert payload["status"] == "completed"
    # §6.8: the --json payload always carries these four names.
    for key in ("status", "stop_reason", "error", "steps"):
        assert key in payload, key
    assert payload["promoted"]["agent"] == "omp"

    session_config = recorded["session_config"]
    assert session_config["mode"] == SEQ_MODE
    assert session_config["sequence"] == ["hermes", "omp"]
    task_id = recorded["task_id"]
    task_dir = tasks / task_id
    assert Path(session_config["task_dir"]) == task_dir
    assert session_config["task_id"] == task_id
    request = json.loads((task_dir / "research_request.json").read_text())
    assert request["mode"] == SEQ_MODE
    assert request["sequence"] == ["hermes", "omp"]


@pytest.fixture()
def stubbed_chain(monkeypatch):
    """A stub for `adverge.runner.chain.run`, installed on the real module.

    Patching the attribute (not just `sys.modules`) is what makes this work when
    an earlier test has already imported the chain: the mode module holds the
    module object and looks `run` up at call time, exactly as production does.
    The mode module is also reloaded so a direct `from ... import run` would bind
    the stub, and both the module and the stub are restored at teardown — a
    stubbed chain must not leak into the chain's own tests.
    """
    try:
        import adverge.runner.chain as chain_mod
    except ImportError as exc:  # core/task-1's deliverable
        pytest.skip("adverge/runner/chain.py not importable yet: %s" % exc)
    recorded: dict = {}

    def run(task_id, task_description, **kwargs):
        recorded.update(kwargs)
        recorded["task_id"] = task_id
        recorded["task_description"] = task_description
        return _chain_result(task_id=task_id, sequence=kwargs.get("sequence"))

    monkeypatch.setattr(chain_mod, "run", run)
    name = "adverge.modes.swarm_sequential"
    before = sys.modules.get(name)
    sys.modules.pop(name, None)
    importlib.invalidate_caches()
    try:
        yield recorded
    finally:
        if before is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = before


def test_entry_reaches_the_chain_through_the_dispatcher(tasks, stubbed_chain,
                                                       monkeypatch, capsys, tmp_path):
    """T-SEQ-33: the real mode module -> `chain.run`, with `pre_generate` untouched."""
    try:
        importlib.import_module("adverge.modes.swarm_sequential")
    except Exception as exc:  # the mode module is core/task-1's deliverable
        pytest.skip("adverge/modes/swarm_sequential.py not importable: %s" % exc)
    import adverge.orchestrator as orch
    import adverge.retrieval.pipeline_hook as hook

    monkeypatch.setattr(orch, "_MODES_REGISTRY", orch._build_modes_registry())
    pre_calls = []

    def fake_pre_generate(task_id, task, category, config, force=False, options=None):
        pre_calls.append(task_id)
        return {"research": {"phase": "absent"}}

    monkeypatch.setattr(hook, "pre_generate", fake_pre_generate)
    # `run_pipeline` resolves `Path("tasks")`, so run from the tasks root's parent
    # and the chain stub receives an explicit task directory from session_config.
    monkeypatch.chdir(tmp_path)

    code = cli.main(["run", "Does X work?", "--mode", SEQ_MODE,
                     "--sequence", "hermes,omp"])
    assert code == 0, capsys.readouterr().out
    assert len(pre_calls) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "completed"
    # The chain resolves its precedence chain from `session_config`; the CLI
    # transport's job is to put the ordered, explicit sequence there.
    assert stubbed_chain["session_config"]["sequence"] == ["hermes", "omp"]
    assert stubbed_chain["task_id"] == payload["task_id"]
    assert Path(stubbed_chain["task_dir"]) == tasks / payload["task_id"]
    assert stubbed_chain["session_config"]["mode"] == SEQ_MODE


def test_deep_research_mode_still_uses_pre_generate_only(tasks, monkeypatch, capsys):
    import adverge.pipeline.entry as entry_mod
    import adverge.retrieval.pipeline_hook as hook

    calls = {"pre_generate": 0}
    run_pipeline = _Boom("run_pipeline")

    def fake_pre_generate(task_id, task, category, config, force=False, options=None):
        calls["pre_generate"] += 1
        return {"research": {"phase": "completed", "round": 2, "records": 3}}

    monkeypatch.setattr(hook, "pre_generate", fake_pre_generate)
    monkeypatch.setattr(entry_mod, "run_pipeline", run_pipeline)

    code = cli.main(["run", "Does X work?", "--mode", "swarm_convergence"])
    assert code == 0
    assert calls["pre_generate"] == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["phase"] == "completed"
    assert "status" not in payload


@pytest.mark.parametrize("status,expected", [
    ("completed", 0),
    ("failed", 2),
    ("no_lift", 1),
    ("no_improvement", 1),
    ("skipped", 1),
    ("aborted", 1),
    ("interrupted", 1),
])
def test_exit_code_follows_the_chain_status(tasks, monkeypatch, capsys,
                                            status, expected):
    recorded: dict = {}
    _record_pipeline(monkeypatch, recorded, {"status": status})
    code = cli.main(["run", "q", "--mode", SEQ_MODE,
                     "--sequence", "hermes,omp"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == status
    assert code == expected


def test_a_pre_spawn_refusal_leaves_the_status_in_the_payload(tasks, monkeypatch, capsys):
    recorded: dict = {}
    _record_pipeline(monkeypatch, recorded, {
        "status": "failed", "stop_reason": None,
        "error": {"code": "E_SEQ_DIRTY_TREE", "message": "tree is dirty"},
        "steps": [], "spawned_harnesses": [], "promoted": None})
    code = cli.main(["run", "q", "--mode", SEQ_MODE,
                     "--sequence", "hermes,omp"])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"]["code"] == "E_SEQ_DIRTY_TREE"
    assert payload["steps"] == []


def test_pre_generate_delegates_a_sequential_request(tmp_path, monkeypatch):
    """One request, one engine: the hook refuses to run the deep-research loop."""
    import adverge.retrieval.pipeline_hook as hook

    tasks_root = tmp_path / "tasks"
    task_dir = tasks_root / "task-1"
    task_dir.mkdir(parents=True)
    (task_dir / "research_request.json").write_text(json.dumps({
        "mode": SEQ_MODE, "sequence": ["hermes", "omp"]}), encoding="utf-8")
    monkeypatch.setattr(hook, "tasks_root", lambda: tasks_root)

    summary = hook.pre_generate("task-1", "Does X work?", "general",
                                {"retrieval": {"enabled": True}}, force=True)
    assert summary["research"]["phase"] == "delegated"
    assert summary["research"]["delegated_to"] ==         "adverge.pipeline.entry.run_pipeline"
    assert summary["research"]["session"] == "task-1"
    # No research session or lock was created by the delegated call.
    assert not (task_dir / "research_session.json").exists()
    assert not (task_dir / "research.lock").exists()


# ── T-SEQ-59: the task directory the console reads ─────────────────────────


def test_run_from_a_subdirectory_uses_the_resolved_tasks_root(tmp_path, monkeypatch, capsys):
    repo = tmp_path / "repo"
    tasks_root = repo / "tasks"
    subdir = repo / "pkg"
    tasks_root.mkdir(parents=True)
    subdir.mkdir()
    monkeypatch.setattr(cli, "tasks_root", lambda: tasks_root)
    monkeypatch.chdir(subdir)
    recorded: dict = {}
    _record_pipeline(monkeypatch, recorded)

    code = cli.main(["run", "Does X work?", "--mode", SEQ_MODE,
                     "--sequence", "hermes,omp"])
    assert code == 0, capsys.readouterr().out
    task_id = recorded["task_id"]
    # The chain is told the resolved directory explicitly, so it cannot derive a
    # `Path("tasks")` relative to the subdirectory the CLI was launched from.
    assert Path(recorded["session_config"]["task_dir"]) == tasks_root / task_id
    # The pipeline itself is run from the tasks root's parent, so its own
    # `Path("tasks")` and this verb's `tasks_root()` cannot split one run.
    assert recorded["cwd"] == repo
    assert (tasks_root / task_id / "research_request.json").is_file()
    assert not (subdir / "tasks").exists()

    # And the same task is what the console's status reader finds.
    status, reply = research_routes.h_research_status({"task_id": task_id})
    assert status == 200
    assert reply["payload"]["session"] == task_id


def test_cli_status_reads_a_chain_task_from_files(tasks, monkeypatch, capsys):
    """`peerforge research status` is a reader too; it must not say `absent`."""
    _write_chain_records(tasks / "task-1", status="no_lift")
    payload = cli._status_from_files("task-1")
    assert payload["mode"] == SEQ_MODE
    assert payload["status"] == "no_lift"
    assert payload["phase"] == "no_lift"
    assert payload["spawned_harnesses"] == ["hermes", "omp"]
    assert payload["steps"][0]["agent"] == "hermes"
    assert payload["promoted"]["commit"] == "abcabc"

    # Through the verb, with the console unreachable so the file reader answers.
    def no_console(*args, **kwargs):
        raise urllib.error.URLError("console down")

    monkeypatch.setattr(cli, "_post", no_console)
    assert cli.main(["status", "task-1", "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["mode"] == SEQ_MODE
    assert printed["status"] == "no_lift"


def test_cli_status_finds_the_latest_chain_when_no_task_id_is_given(tasks):
    _write_chain_records(tasks / "task-1", status="completed")
    payload = cli._status_from_files("")
    assert payload["mode"] == SEQ_MODE
    assert payload["session"] == "task-1"


# ── T-SEQ-47: the tree reader ──────────────────────────────────────────────


def test_research_tree_exposes_the_chain_step_list(tasks):
    """A chain task's tree is the recorded step list, not an absent session."""
    _write_chain_records(tasks / "task-1", status="completed")
    (tasks / "task-1" / "task.md").write_text("Does X work?\n", encoding="utf-8")
    status, reply = research_ux_routes.h_research_tree({"task_id": "task-1"})
    assert status == 200, reply
    payload = reply["payload"]
    assert payload["task_id"] == "task-1"
    assert payload["mode"] == SEQ_MODE
    assert payload["status"] == "completed"
    assert payload["phase"] == "completed"
    assert payload["stop_reason"] == "stop_rule"
    assert payload["spawned_harnesses"] == ["hermes", "omp"]
    assert payload["skipped_harnesses"] == ["prime-agent"]
    assert payload["promoted"]["commit"] == "abcabc"
    assert payload["error"] is None
    assert payload["failed_step"] is None
    # One row per decided step, in order, with the documented display fields.
    assert [row["n"] for row in payload["steps"]] == [1, 2]
    assert [row["agent"] for row in payload["steps"]] == ["hermes", "omp"]
    assert [row["decision"] for row in payload["steps"]] == \
        ["accepted", "rejected_regression"]
    for row in payload["steps"]:
        assert set(row) == set(research_ux_routes.CHAIN_STEP_FIELDS), row
    # And the tree form the renderer consumes: one node per step under root.
    assert payload["root"] == "root"
    step_nodes = [node for node in payload["nodes"] if node["kind"] == "step"]
    assert [node["id"] for node in step_nodes] == ["step-1", "step-2"]
    assert step_nodes[0]["parent"] == "root"
    assert step_nodes[0]["status"] == "accepted"
    assert payload["nodes"][0]["label"] == "Does X work?"
    assert payload["counts"] == {"nodes": 3, "steps": 2, "spawned": 2,
                                 "skipped": 1}


def test_research_tree_surfaces_the_chain_error_and_failed_step(tasks):
    task_dir = tasks / "task-step-failed"
    task_dir.mkdir()
    failed = {"n": 2, "agent": "omp", "decision": "failed", "lift": "failed",
              "commit": None,
              "error": {"code": "E_SEQ_COMMIT_FAILED", "message": "empty pathspec"}}
    (task_dir / "seq.json").write_text(json.dumps({
        "schema_version": 1, "task_id": "task-step-failed", "mode": SEQ_MODE,
        "sequence": ["hermes", "omp"], "pool_size": 6}), encoding="utf-8")
    (task_dir / "seq").mkdir()
    (task_dir / "seq" / "handoff.json").write_text(json.dumps({
        "steps": [{"n": 1, "agent": "hermes", "decision": "accepted"}, failed],
        "pool_size": 6, "spawned_harnesses": ["hermes", "omp"],
        "skipped_harnesses": [], "stop_reason": "commit_failed"}), encoding="utf-8")
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": "task-step-failed", "mode": SEQ_MODE, "status": "aborted",
        "stop_reason": "commit_failed",
        "error": {"code": "E_SEQ_COMMIT_FAILED", "message": "empty pathspec"},
        "steps": [{"n": 1, "agent": "hermes", "decision": "accepted"}, failed],
        "promoted": {"step": 1, "agent": "hermes", "commit": "abc"},
        "spawned_harnesses": ["hermes", "omp"], "skipped_harnesses": [],
        "pool_size": 6}), encoding="utf-8")

    status, reply = research_ux_routes.h_research_tree(
        {"task_id": "task-step-failed"})
    assert status == 200
    payload = reply["payload"]
    assert payload["status"] == "aborted"
    assert payload["error"]["code"] == "E_SEQ_COMMIT_FAILED"
    assert payload["failed_step"]["n"] == 2
    assert payload["failed_step"]["decision"] == "failed"
    failed_nodes = [n for n in payload["nodes"] if n["status"] == "failed"]
    assert [n["id"] for n in failed_nodes] == ["step-2"]
    assert payload["steps"][1]["commit"] is None


def test_research_tree_is_byte_shape_unchanged_for_a_non_chain_task(tasks):
    from adverge.retrieval.workbench import tree as build_tree

    task_dir = tasks / "task-research"
    task_dir.mkdir()
    state = {"question": "Q", "phase": "completed", "task_id": "task-research",
             "sub_questions": [], "records": []}
    (task_dir / "research_session.json").write_text(json.dumps(state),
                                                    encoding="utf-8")
    status, reply = research_ux_routes.h_research_tree(
        {"task_id": "task-research"})
    assert status == 200
    # Exactly the session-derived tree: a chain key on a non-chain task would
    # change the shape every existing consumer reads.
    assert reply["payload"] == build_tree(state, task_dir)


# ── T-SEQ-45: stop reaches the chain ───────────────────────────────────────


def _write_seq_snapshot(task_dir: Path, task_id: str = "task-1") -> None:
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "seq.json").write_text(json.dumps({
        "schema_version": 1, "task_id": task_id, "mode": SEQ_MODE,
        "sequence": ["hermes", "omp"], "pool_size": 6,
        "operator_head": "a" * 40,
    }, indent=2), encoding="utf-8")


def test_stop_verb_writes_the_file_the_chain_reads(tasks):
    task_dir = tasks / "task-1"
    _write_seq_snapshot(task_dir)
    code = cli.main(["stop", "task-1", "--json"])
    assert code == 0
    receipt = json.loads((task_dir / "research_stop.json").read_text())
    assert receipt["reason"] == "operator"


def test_console_stop_reaches_a_live_chain_run(tasks):
    task_dir = tasks / "task-1"
    _write_seq_snapshot(task_dir)
    # seq.json but no terminal result.json: the run is live, whatever phase the
    # (absent) deep-research session would have reported.
    status, reply = ask_routes.h_research_stop({"task_id": "task-1"})
    assert status == 200, reply
    assert reply["payload"]["stopped"] is True
    assert (task_dir / "research_stop.json").is_file()


def test_console_stop_refuses_a_finished_chain_run(tasks):
    task_dir = tasks / "task-1"
    _write_seq_snapshot(task_dir)
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": "task-1", "mode": SEQ_MODE, "status": "completed",
    }), encoding="utf-8")
    status, reply = ask_routes.h_research_stop({"task_id": "task-1"})
    assert status == 409
    assert reply["error"] == "not_running"
    assert not (task_dir / "research_stop.json").exists()


# ── T-SEQ-47: the status surface ───────────────────────────────────────────


def _write_chain_records(task_dir: Path, *, status: str = "completed",
                         finished: bool = True) -> None:
    _write_seq_snapshot(task_dir)
    (task_dir / "seq").mkdir(parents=True, exist_ok=True)
    (task_dir / "seq" / "handoff.json").write_text(json.dumps({
        "steps": [{"n": 1, "agent": "hermes", "decision": "accepted"},
                  {"n": 2, "agent": "omp", "decision": "rejected_regression"}],
        "sequence": ["hermes", "omp"],
        "pool_size": 6,
        "spawned_harnesses": ["hermes", "omp"],
        "skipped_harnesses": ["prime-agent"],
        "stop_reason": "stop_rule",
    }, indent=2), encoding="utf-8")
    if finished:
        (task_dir / "result.json").write_text(json.dumps({
            "task_id": task_dir.name,
            "mode": SEQ_MODE,
            "status": status,
            "steps": [{"n": 1, "agent": "hermes", "decision": "accepted"},
                      {"n": 2, "agent": "omp", "decision": "rejected_regression"}],
            "promoted": {"step": 1, "agent": "hermes", "ref": "git:abc",
                       "commit": "abcabc"},
            "spawned_harnesses": ["hermes", "omp"],
            "skipped_harnesses": ["prime-agent"],
            "pool_size": 6,
            "sequence_length": 2,
            "branch": "seq/task-1",
            "contract_sha256": "cafe",
        }, indent=2), encoding="utf-8")


def test_runs_status_exposes_the_chain_fields(tasks):
    _write_chain_records(tasks / "task-1", status="no_lift")
    status, reply = runs_routes.h_runs_status(None)
    assert status == 200
    last = reply["payload"]["last_run"]
    assert last["mode"] == SEQ_MODE
    assert last["status"] == "no_lift"
    assert last["spawned_harnesses"] == ["hermes", "omp"]
    assert last["skipped_harnesses"] == ["prime-agent"]
    assert last["steps"][1]["decision"] == "rejected_regression"
    assert last["promoted"]["commit"] == "abcabc"
    assert last["pool_size"] == 6


def test_runs_status_surfaces_the_chain_error_and_failed_step(tasks):
    task_dir = tasks / "task-step-failed"
    task_dir.mkdir()
    failed = {"n": 3, "agent": "hermes", "decision": "failed",
              "error": {"code": "E_SEQ_VERIFY_UNAVAILABLE",
                        "message": "the verifier could not start"}}
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": "task-step-failed", "mode": SEQ_MODE, "status": "aborted",
        "stop_reason": "commit_failed",
        "error": {"code": "E_SEQ_VERIFY_UNAVAILABLE",
                  "message": "the verifier could not start"},
        "steps": [{"n": 1, "agent": "a", "decision": "accepted"},
                  {"n": 2, "agent": "b", "decision": "no_change"}, failed],
        "promoted": {"step": 1, "agent": "a", "commit": "abc"},
        "spawned_harnesses": ["a", "b", "hermes"], "skipped_harnesses": [],
        "pool_size": 6}), encoding="utf-8")
    status, reply = runs_routes.h_runs_status(None)
    assert status == 200
    last = reply["payload"]["last_run"]
    assert last["status"] == "aborted"
    assert last["error"]["code"] == "E_SEQ_VERIFY_UNAVAILABLE"
    assert last["failed_step"]["n"] == 3
    assert last["stop_reason"] == "commit_failed"


def test_research_status_reads_the_handoff_step_list(tasks):
    _write_chain_records(tasks / "task-1", status="completed")
    status, reply = research_routes.h_research_status({"task_id": "task-1"})
    assert status == 200
    payload = reply["payload"]
    assert payload["mode"] == SEQ_MODE
    assert payload["status"] == "completed"
    assert payload["spawned_harnesses"] == ["hermes", "omp"]
    assert payload["skipped_harnesses"] == ["prime-agent"]
    assert payload["steps"][0]["agent"] == "hermes"
    assert payload["promoted"]["commit"] == "abcabc"
    # The chain is the phase when there is no deep-research session: the run
    # happened, and "absent" would be a false negative.
    assert payload["phase"] == "completed"
    assert payload["chain"]["running"] is False
    assert payload["chain"]["stop_reason"] == "stop_rule"


def test_research_status_shows_a_chain_refused_before_its_snapshot(tasks):
    """A launch refusal writes `result.json` but no `seq.json` (§6.8 failed)."""
    task_dir = tasks / "task-refused"
    task_dir.mkdir()
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": "task-refused", "mode": SEQ_MODE, "status": "failed",
        "stop_reason": None,
        "error": {"code": "E_SEQ_POOL_TOO_SMALL",
                  "message": "the workflow's active pool has 0 harness(es)"},
        # The real record shape for a launch refusal: counts, not lists.
        "promoted": None, "steps": [], "pool_size": 0,
        "spawned_harnesses": 0, "skipped_harnesses": 0,
    }), encoding="utf-8")
    status, reply = research_routes.h_research_status({"task_id": "task-refused"})
    assert status == 200
    payload = reply["payload"]
    assert payload["mode"] == SEQ_MODE
    assert payload["status"] == "failed"
    assert payload["phase"] == "failed"
    assert payload["steps"] == []
    assert payload["chain"]["running"] is False
    # The named failure, not only the status (§6.6.1).
    assert payload["chain"]["error"]["code"] == "E_SEQ_POOL_TOO_SMALL"
    assert payload["chain"]["failed_step"] is None
    assert payload["error"]["code"] == "E_SEQ_POOL_TOO_SMALL"
    assert payload["failed_step"] is None
    # A real launch refusal records counts of 0, not absent lists (§6.12).
    assert payload["spawned_harnesses"] == 0
    assert payload["skipped_harnesses"] == 0


def test_research_status_surfaces_the_failed_step_that_stopped_the_chain(tasks):
    task_dir = tasks / "task-step-failed"
    task_dir.mkdir(parents=True)
    failed = {"n": 2, "agent": "omp", "harness": "omp", "decision": "failed",
              "lift": "failed", "commit": None,
              "error": {"code": "E_SEQ_COMMIT_FAILED",
                        "message": "the staged pathspec was empty"}}
    (task_dir / "seq.json").write_text(json.dumps({
        "schema_version": 1, "task_id": "task-step-failed", "mode": SEQ_MODE,
        "sequence": ["hermes", "omp"], "pool_size": 6,
        "operator_head": "a" * 40}), encoding="utf-8")
    (task_dir / "seq").mkdir()
    (task_dir / "seq" / "handoff.json").write_text(json.dumps({
        "steps": [{"n": 1, "agent": "hermes", "decision": "accepted"}, failed],
        "sequence": ["hermes", "omp"], "pool_size": 6,
        "spawned_harnesses": ["hermes", "omp"], "skipped_harnesses": [],
        "stop_reason": "commit_failed"}), encoding="utf-8")
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": "task-step-failed", "mode": SEQ_MODE, "status": "aborted",
        "stop_reason": "commit_failed",
        "error": {"code": "E_SEQ_COMMIT_FAILED",
                  "message": "the staged pathspec was empty"},
        "steps": [{"n": 1, "agent": "hermes", "decision": "accepted"}, failed],
        "promoted": {"step": 1, "agent": "hermes", "commit": "abc"},
        "spawned_harnesses": ["hermes", "omp"], "skipped_harnesses": [],
        "pool_size": 6}), encoding="utf-8")

    status, reply = research_routes.h_research_status({"task_id": "task-step-failed"})
    assert status == 200
    payload = reply["payload"]
    assert payload["status"] == "aborted"
    assert payload["chain"]["error"]["code"] == "E_SEQ_COMMIT_FAILED"
    assert payload["chain"]["failed_step"]["n"] == 2
    assert payload["chain"]["failed_step"]["error"]["code"] == "E_SEQ_COMMIT_FAILED"
    # Promoted for the composer: the strip does not have to dig into `chain`.
    assert payload["error"]["code"] == "E_SEQ_COMMIT_FAILED"
    assert payload["failed_step"]["n"] == 2
    assert payload["stop_reason"] == "commit_failed"
    assert payload["chain"]["running"] is False


def test_research_status_reports_an_in_flight_chain(tasks):
    _write_chain_records(tasks / "task-1", finished=False)
    status, reply = research_routes.h_research_status({"task_id": "task-1"})
    assert status == 200
    payload = reply["payload"]
    assert payload["chain"]["running"] is True
    assert payload["chain"]["status"] is None
    assert payload["steps"][0]["agent"] == "hermes"


def test_chain_surfaces_read_the_plan_counts_not_name_lists(tasks):
    """The records hold counts (`spawned_harnesses: 2`); no surface may show 0.

    Plan §6.12/Appendix C and T-SEQ-31: the chain snapshot, handoff and run
    records carry integer counts, not name lists. The readers pass the recorded
    value through and derive the count from the authority (`steps`), so a real
    two-harness run reports 2 everywhere; the list form older fixtures use is
    still accepted.
    """
    task_dir = tasks / "task-counts"
    task_dir.mkdir()
    steps = [
        {"n": 1, "agent": "hermes", "harness": "hermes", "spawned": True,
         "decision": "accepted", "lift": "flat", "commit": "aaa111"},
        {"n": 2, "agent": "omp", "harness": "omp", "spawned": True,
         "decision": "accepted", "lift": "flat", "commit": "bbb222"},
        {"n": 3, "agent": "prime-agent", "harness": "prime-agent",
         "spawned": False, "decision": "skipped", "lift": "skipped",
         "commit": None},
    ]
    counts = {"spawned_harnesses": 2, "skipped_harnesses": 1}
    (task_dir / "seq.json").write_text(json.dumps(dict({
        "schema_version": 1, "task_id": "task-counts", "mode": SEQ_MODE,
        "sequence": ["hermes", "omp", "prime-agent"], "sequence_length": 3,
        "pool_size": 6, "operator_head": "a" * 40}, **counts)), encoding="utf-8")
    (task_dir / "seq").mkdir()
    (task_dir / "seq" / "handoff.json").write_text(json.dumps(dict({
        "steps": steps, "sequence": ["hermes", "omp", "prime-agent"],
        "pool_size": 6, "stop_reason": None}, **counts)), encoding="utf-8")
    (task_dir / "result.json").write_text(json.dumps(dict({
        "task_id": "task-counts", "mode": SEQ_MODE, "status": "completed",
        "steps": steps, "pool_size": 6, "sequence_length": 3,
        "promoted": {"step": 2, "agent": "omp", "commit": "bbb222"}}, **counts)),
        encoding="utf-8")

    status, reply = research_routes.h_research_status({"task_id": "task-counts"})
    assert status == 200
    payload = reply["payload"]
    assert payload["spawned_harnesses"] == 2
    assert payload["skipped_harnesses"] == 1
    assert payload["spawned_count"] == 2
    assert payload["skipped_count"] == 1

    status, reply = research_ux_routes.h_research_tree({"task_id": "task-counts"})
    assert status == 200
    tree_payload = reply["payload"]
    assert tree_payload["spawned_harnesses"] == 2
    assert tree_payload["skipped_harnesses"] == 1
    assert tree_payload["counts"] == {"nodes": 4, "steps": 3, "spawned": 2,
                                      "skipped": 1}

    status, reply = runs_routes.h_runs_status(None)
    assert status == 200
    last = reply["payload"]["last_run"]
    assert last["spawned_harnesses"] == 2
    assert last["skipped_harnesses"] == 1

    # The CLI's file reader and its terminal renderer read the same counts
    # without joining an integer as if it were a name list.
    file_status = cli._status_from_files("task-counts")
    assert file_status["spawned_harnesses"] == 2
    assert "2" in cli.render_status(file_status)
    rendered = cli._render_run({
        "mode": SEQ_MODE, "task_id": "task-counts", "status": "completed",
        "stop_reason": None, "spawned_harnesses": 2, "skipped_harnesses": 1,
        "steps": steps, "promoted": {"step": 2, "agent": "omp",
                                   "commit": "bbb222"}})
    assert "spawned" in rendered and "2" in rendered


def test_runs_status_is_unchanged_for_a_non_chain_run(tasks):
    task_dir = tasks / "task-old"
    task_dir.mkdir()
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": "task-old", "status": "completed", "verdict": "converged",
    }), encoding="utf-8")
    status, reply = runs_routes.h_runs_status(None)
    assert status == 200
    assert "mode" not in reply["payload"]["last_run"]
    assert reply["payload"]["last_run"]["status"] == "completed"


# ── T-SEQ-58: the bus events ───────────────────────────────────────────────


@pytest.fixture()
def isolated_bus():
    subscribers = list(events._SUBSCRIBERS)
    fallback = events._FALLBACK_LOG
    events._SUBSCRIBERS[:] = []
    events._FALLBACK_LOG = None
    try:
        yield
    finally:
        events._SUBSCRIBERS[:] = subscribers
        events._FALLBACK_LOG = fallback


def test_the_three_seq_events_are_registered_with_a_schema():
    assert set(events.SEQUENTIAL_EVENTS) == {
        "seq_step_started", "seq_step_decided", "seq_done"}


def test_seq_events_arrive_json_safe_with_their_documented_fields(isolated_bus):
    received = []
    events.register_subscriber(lambda e, p: received.append((e, p)))
    events.emit_event("seq_step_started", {
        "task_id": "t", "step": 1, "agent": "hermes", "status": "running",
        "mode": SEQ_MODE})
    events.emit_event("seq_step_decided", {
        "task_id": "t", "step": 1, "agent": "hermes", "decision": "accepted",
        "lift": "flat", "commit": "abc", "error_code": None,
        "not_documented": "dropped"})
    events.emit_event("seq_done", {
        "task_id": "t", "status": "completed", "stop_reason": None,
        "promoted": {"step": 1, "agent": "hermes", "commit": "abc"},
        "spawned_harnesses": ["hermes"], "skipped_harnesses": [],
        "steps": [{"n": 1}], "pool_size": 6, "sequence": ["hermes", "omp"]})

    assert [event for event, _ in received] == [
        "seq_step_started", "seq_step_decided", "seq_done"]
    started, decided, done = [payload for _, payload in received]
    assert (started["task_id"], started["step"], started["agent"]) == \
        ("t", 1, "hermes")
    assert decided["decision"] == "accepted"
    assert "not_documented" not in decided
    assert done["promoted"]["commit"] == "abc"
    assert done["spawned_harnesses"] == ["hermes"]
    for payload in (started, decided, done):
        json.dumps(payload)  # a consumer can relay it over SSE as-is


def test_a_missing_required_field_does_not_raise_and_stays_json_safe(isolated_bus):
    received = []
    events.register_subscriber(lambda e, p: received.append((e, p)))
    events.emit_event("seq_step_started", {"task_id": "t", "agent": "hermes"})
    events.emit_event("seq_done", {"task_id": "t", "status": "completed",
                                   "promoted": {"commit": object()}})
    assert len(received) == 2
    for _, payload in received:
        json.dumps(payload)


def test_seq_done_fallback_log_line_is_json(isolated_bus, tmp_path):
    events.set_fallback_log(tmp_path / "bus.jsonl")
    events.emit_event("seq_done", _chain_result())
    line = (tmp_path / "bus.jsonl").read_text(encoding="utf-8").splitlines()[0]
    envelope = json.loads(line)
    assert envelope["event"] == "seq_done"
    assert envelope["payload"]["status"] == "completed"
