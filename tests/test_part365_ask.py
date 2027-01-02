"""PART 365 §365.5: the ask/modes/stop contract, with the spawn faked.

The routes are exercised through `main.dispatch`, so a route registered in the table
but not answerable is a failure here. The subprocess is replaced by a stub: this file
tests the contract, not the loop, and no provider is called.
"""

import json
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
# The router imports its extensions script-style (`from ask_routes import ...`), so the
# test must reach the *same* module object or a monkeypatch lands on a second copy.
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "development" / "code" / "gui" / "backend"))

import ask_routes  # noqa: E402
import main as router  # noqa: E402
import research_routes  # noqa: E402

main = router  # the dispatch table under test

from adverge.retrieval.cli import MODES  # noqa: E402


class FakeProc:
    pid = 4242

    def wait(self):
        return 0


@pytest.fixture()
def env(monkeypatch, tmp_path):
    tasks = tmp_path / "tasks"
    tasks.mkdir()
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: tasks)
    # `_submit_task` lives in the retrieval CLI and resolves its own root; both must
    # point at the tmp tree or the test writes into the checkout's tasks/.
    from adverge.retrieval import cli as retrieval_cli
    monkeypatch.setattr(retrieval_cli, "tasks_root", lambda: tasks)
    monkeypatch.setattr(ask_routes, "_spawn", lambda *a, **k: FakeProc())
    monkeypatch.setattr(ask_routes, "_research_enabled", lambda: True)
    monkeypatch.setattr(ask_routes, "_key_facts", lambda: {
        "configured": 0, "keys_declared": 0, "missing_env": [], "usable": True})
    monkeypatch.setattr(ask_routes, "active_run", lambda: None)
    monkeypatch.setattr(ask_routes, "_roster_ids", lambda: {"agent-a", "agent-b"})
    monkeypatch.setattr(ask_routes, "_IDEMPOTENT", {})
    # Module state that a real reaper clears; without it one test's spawn is another's
    # active run.
    monkeypatch.setattr(ask_routes, "_ACTIVE", {})
    return tasks


def call(name, body=None):
    route = main.ROUTES[name]
    return route["handler"](body)


def ask(body):
    return call("research/ask", body)


# ── modes ────────────────────────────────────────────────────────────────────


def test_modes_are_the_cli_modes(env):
    status, payload = call("research/modes", None)
    rows = payload["payload"]["modes"]

    from adverge.retrieval.cli import MODES as CLI_MODES
    from adverge.membership.policy import MODE_MIN_AGENTS

    assert status == 200
    assert tuple(row["id"] for row in rows) == tuple(CLI_MODES)
    for row in rows:
        assert row["min_agents"] == MODE_MIN_AGENTS[row["id"]]
        assert row["label"].startswith("Swarm \u00b7 ")
        assert row["label"] != row["id"]
        assert row["short"] and row["contract"]
        assert row["ported"] is True and row["opt_in"] is False
    assert [row["id"] for row in rows if row["default"]] == ["swarm_convergence"]


# ── ask: accepted ────────────────────────────────────────────────────────────


def test_ask_normalises_a_legacy_mode_and_writes_the_canonical_id(env):
    status, payload = ask({"task": "legacy spelling", "mode": "FULL_AC"})
    assert status == 202
    body = payload["payload"]
    assert body["mode"] == "swarm_convergence"
    request = json.loads((Path(body["task_dir"]) / "research_request.json").read_text())
    assert request["mode"] == "swarm_convergence"


def test_ask_answers_202_with_the_task_and_a_log(env):
    status, payload = ask({"task": "Does semaglutide reduce cardiovascular risk?",
                           "mode": "swarm_convergence"})

    assert status == 202
    body = payload["payload"]
    assert body["status"] == "submitted"
    assert body["mode"] == "swarm_convergence"
    task_dir = Path(body["task_dir"])
    assert (task_dir / "task.md").read_text() == \
        "Does semaglutide reduce cardiovascular risk?"
    request = json.loads((task_dir / "research_request.json").read_text())
    assert request["origin"] == "peerforge research run"
    assert body["log"].endswith("run.log")


def test_ask_writes_the_requests_source_types_into_the_default_plan(env):
    status, payload = ask({"task": "local shelf only",
                           "source_types": ["library"],
                           "depth": "standard", "breadth": 4})
    assert status == 202
    task_dir = Path(payload["payload"]["task_dir"])
    plan = json.loads((task_dir / "research_plan.json").read_text())
    assert plan["answers"]["source_types"] == ["library"]
    assert plan["answers"]["depth"] == "standard"
    assert plan["answers"]["breadth"] == 4


def test_a_second_ask_is_allowed_once_the_first_run_ended(env):
    first = ask({"task": "question one"})[1]["payload"]["task_id"]
    # The reaper clears the map when the subprocess exits; one run at a time, then free.
    ask_routes._ACTIVE.clear()
    status, payload = ask({"task": "question two"})
    assert status == 202
    assert payload["payload"]["task_id"] != first


# ── ask: refused ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize("body,field", [
    (None, "body"),
    ({}, "task"),
    ({"task": "   "}, "task"),
    ({"task": "x" * 20001}, "task:too_long:20000"),
    ({"task": "q", "mode": "batch"}, "mode:" + "|".join(MODES)),
    ({"task": "q", "category": "Not A Slug"}, "category"),
    ({"task": "q", "agents": "agent-a"}, "agents"),
    ({"task": "q", "agents": ["ghost"]}, "agents:ghost"),
])
def test_ask_refuses_with_the_field_named(env, body, field):
    status, payload = ask(body)
    assert status == 400
    assert payload["error"] == "validation_failed"
    assert field in payload["fields"]


def test_ask_refuses_when_research_is_disabled(env, monkeypatch):
    monkeypatch.setattr(ask_routes, "_research_enabled", lambda: False)
    status, payload = ask({"task": "q"})
    assert status == 409
    assert payload["error"] == "research_disabled"


def test_ask_refuses_when_no_provider_key_is_present(env, monkeypatch):
    monkeypatch.setattr(ask_routes, "_key_facts", lambda: {
        "configured": 2, "keys_declared": 2, "usable": False,
        "missing_env": ["DEEPSEEK_API_KEY", "OPENAI_API_KEY"]})
    status, payload = ask({"task": "q"})
    assert status == 409
    assert payload["error"] == "provider_key_missing"
    assert payload["fields"] == ["DEEPSEEK_API_KEY", "OPENAI_API_KEY"]


def test_a_harness_that_needs_no_key_does_not_refuse(env, monkeypatch):
    # state "none" (key_required false) counts as usable, not as missing.
    monkeypatch.setattr(ask_routes, "_key_facts", lambda: {
        "configured": 1, "keys_declared": 0, "usable": True, "missing_env": []})
    assert ask({"task": "q"})[0] == 202


def test_ask_refuses_while_another_run_holds_the_lock(env, monkeypatch):
    monkeypatch.setattr(ask_routes, "active_run",
                        lambda: {"task_id": "20260101T000000Z-running"})
    status, payload = ask({"task": "q"})
    assert status == 409
    assert payload["error"] == "run_active"
    assert payload["fields"] == ["20260101T000000Z-running"]


def test_a_run_this_console_just_spawned_counts_as_active(env, monkeypatch):
    """The lock appears milliseconds after the spawn; the window must not let a second run in."""
    monkeypatch.setattr(ask_routes, "active_run", lambda: None)
    first = ask({"task": "first question"})
    assert first[0] == 202
    status, payload = ask({"task": "second question"})
    assert status == 409
    assert payload["error"] == "run_active"
    assert payload["fields"] == [first[1]["payload"]["task_id"]]


def test_spawn_failure_is_reported_and_kept(env, monkeypatch):
    def boom(*_a, **_k):
        raise OSError("no interpreter")

    monkeypatch.setattr(ask_routes, "_spawn", boom)
    status, payload = ask({"task": "q"})

    assert status == 503
    assert payload["error"] == "spawn_failed"
    assert "no interpreter" in payload["fields"]
    dirs = [p for p in env.iterdir() if p.is_dir()]
    receipt = json.loads((dirs[0] / "ask_receipt.json").read_text())
    assert receipt["spawn_failed"] == "no interpreter"


# ── idempotency ──────────────────────────────────────────────────────────────


def test_the_same_idempotency_key_replays(env):
    first = ask({"task": "q", "idempotency_key": "k1"})[1]["payload"]
    second_status, second_payload = ask({"task": "q", "idempotency_key": "k1"})

    assert second_status == 200
    assert second_payload["payload"]["idempotent_replay"] is True
    assert second_payload["payload"]["task_id"] == first["task_id"]
    assert len([p for p in env.iterdir() if p.is_dir()]) == 1


def test_a_double_click_without_a_key_replays(env):
    first = ask({"task": "same question"})[1]["payload"]
    status, payload = ask({"task": "same question"})
    assert status == 200
    assert payload["payload"]["task_id"] == first["task_id"]


# ── stop ─────────────────────────────────────────────────────────────────────


def test_stop_writes_the_file_the_loop_reads(env):
    task_id = ask({"task": "q"})[1]["payload"]["task_id"]
    status, payload = call("research/stop", {"task_id": task_id})
    assert status == 200
    assert payload["payload"]["stopped"] is True
    stop = json.loads((env / task_id / "research_stop.json").read_text())
    assert stop["reason"] == "operator"


@pytest.mark.parametrize("body,status,error", [
    (None, 400, "validation_failed"),
    ({"task_id": "../escape"}, 400, "invalid_task_id"),
    ({"task_id": "nope"}, 404, "unknown_task"),
])
def test_stop_refusals(env, body, status, error):
    got, payload = call("research/stop", body)
    assert got == status
    assert payload["error"] == error


def test_stop_on_a_finished_run_is_409(env):
    task_id = ask({"task": "q"})[1]["payload"]["task_id"]
    # The reaper removes a finished run from the active map; emulate that here.
    ask_routes._ACTIVE.pop(task_id, None)
    (env / task_id / "research_session.json").write_text(json.dumps(
        {"phase": "completed"}))
    status, payload = call("research/stop", {"task_id": task_id})
    assert status == 409
    assert payload["error"] == "not_running"


# ── registration ─────────────────────────────────────────────────────────────


def test_the_three_routes_are_registered_with_their_verbs():
    assert main.ROUTES["research/ask"]["method"] == "POST"
    assert main.ROUTES["research/ask"]["path"] == "/api/v3/research/ask"
    assert main.ROUTES["research/modes"]["method"] == "GET"
    assert main.ROUTES["research/stop"]["method"] == "POST"


def test_prompt_present_follows_the_task_file(env, monkeypatch):
    """INV-6073: the describe step is driven by a fact on disk, not by a local flag."""
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: env)
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: env)
    status, payload = main.ROUTES["research"]["handler"](None)
    assert payload["payload"]["prompt_present"] is False

    task_dir = env / "20260101T000000Z-q"
    task_dir.mkdir()
    (task_dir / "task.md").write_text("What should be investigated?")
    (task_dir / "research_session.json").write_text(json.dumps(
        {"phase": "completed", "question": "What should be investigated?", "records": 3}))
    status, payload = main.ROUTES["research"]["handler"](None)
    body = payload["payload"]
    assert body["prompt_present"] is True
    assert body["reference_count"] == 3
    assert body["last_run"]["task_id"] == "20260101T000000Z-q"


def test_status_publishes_the_hub_facts(env):
    status, payload = main.ROUTES["research"]["handler"](None)
    body = payload["payload"]
    assert status == 200
    for key in ("prompt_present", "providers_roster", "providers_schedulable",
                "providers_configured", "providers_missing_key"):
        assert key in body, key


def test_ask_writes_the_utility_scope(env):
    status, payload = ask({"task": "scope probe", "ac_scope": {"utility": True}})
    assert status == 202
    task_dir = Path(payload["payload"]["task_dir"])
    request = json.loads((task_dir / "research_request.json").read_text())
    assert request["ac_scope"] == {"utility": True}


def test_spawn_runs_the_child_from_the_state_root(monkeypatch, tmp_path):
    tasks = tmp_path / "state" / "tasks"
    task_dir = tasks / "probe"
    task_dir.mkdir(parents=True)
    captured = {}

    class FakeProc:
        pid = 1
        stdout = None

    def fake_popen(argv, **kwargs):
        captured.update(kwargs)
        return FakeProc()

    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: tasks)
    monkeypatch.setattr(ask_routes.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(ask_routes, "_pump", lambda *a, **k: None)
    monkeypatch.setattr(ask_routes, "_reap", lambda *a, **k: None)
    ask_routes._spawn("probe", task_dir, "swarm_solo", "general", [])
    assert captured["cwd"] == str(tmp_path / "state")


def test_reap_restarts_abnormal_exit_before_writing_receipt(monkeypatch, tmp_path):
    task_dir = tmp_path / "task"
    task_dir.mkdir()

    class FakeProc:
        pid = 77

        def wait(self):
            return 1

    monkeypatch.setattr(ask_routes, "recover_interrupted",
                        lambda: {"ok": True, "requeued": ["task"]})
    ask_routes._ACTIVE["task"] = {"pid": 77}
    ask_routes._reap("task", task_dir, FakeProc())
    assert not (task_dir / "ask_receipt.json").exists()
    assert "task" not in ask_routes._ACTIVE


def test_recover_interrupted_requeues_dead_console_run_only(monkeypatch, tmp_path):
    tasks = tmp_path / "tasks"

    def make(task_id, phase="searching", **extra):
        task_dir = tasks / task_id
        task_dir.mkdir(parents=True)
        (task_dir / "task.md").write_text("question", encoding="utf-8")
        (task_dir / "research_request.json").write_text(
            json.dumps({"mode": "swarm_convergence", "category": "general"}),
            encoding="utf-8")
        (task_dir / "ask_launch.json").write_text(
            json.dumps({"mode": "swarm_convergence", "category": "general",
                        "agents": [], "sequence": [], "restart_count": 0}),
            encoding="utf-8")
        (task_dir / "research_session.json").write_text(
            json.dumps({"phase": phase}), encoding="utf-8")
        for name, value in extra.items():
            (task_dir / name).write_text(value, encoding="utf-8")
        return task_dir

    make("dead")
    make("stopped", **{"research_stop.json": "{}"})
    make("done", **{"ask_receipt.json": "{\"exit_code\": 0}"})
    make("live", **{"research.lock": "{}"})
    make("completed", phase="completed")
    calls = []

    def fake_spawn(task_id, task_dir, mode, category, agents, **kwargs):
        calls.append((task_id, kwargs.get("restart_count")))
        return FakeProc()

    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: tasks)
    monkeypatch.setattr(ask_routes, "_spawn", fake_spawn)
    monkeypatch.setattr(ask_routes, "_lock_is_live", lambda path: path.parent.name == "live")
    ask_routes._ACTIVE.clear()
    result = ask_routes.recover_interrupted()
    assert result["requeued"] == ["dead"]
    assert calls == [("dead", 1)]
    ask_routes._ACTIVE.clear()
