"""PART 374 T-SEQ-56 (transport): `sequence` is a first-class request field.

The sequence a `swarm_sequential` run executes is ordered, duplicate-preserving
transport data. It must survive `normalize`/`write`/`read`, `_options_from_args`,
`_submit_task`, `h_research_ask` and `_spawn`; a malformed or `null` value must
never become a default; and the CLI conflicts (`--sequence` without the mode,
`--agents` with the mode) refuse with `E_SEQ_BAD_CONFIG` before any task
directory exists.

The strict reader is asserted against the *lenient* one on the same file: a
`ReadError` for the chain cannot be a silent default for the console.
"""
from __future__ import annotations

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
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "development" / "code" / "gui" / "backend"))

from adverge.retrieval import cli  # noqa: E402
from adverge.retrieval import request as request_mod  # noqa: E402

import ask_routes  # noqa: E402

SEQ_MODE = "swarm_sequential"


@pytest.fixture()
def tasks(monkeypatch, tmp_path):
    root = tmp_path / "tasks"
    root.mkdir()
    monkeypatch.setattr(cli, "tasks_root", lambda: root)
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: root)
    return root


def _write_request(task_dir: Path, payload: dict) -> Path:
    task_dir.mkdir(parents=True, exist_ok=True)
    path = task_dir / request_mod.REQUEST_NAME
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


# ── normalize ────────────────────────────────────────────────────────────────


def test_normalize_keeps_the_order_and_trims_each_entry():
    out = request_mod.normalize(sequence=[" hermes ", "omp", "prime-agent"])
    assert out["sequence"] == ["hermes", "omp", "prime-agent"]
    # The rest of the record is unchanged.
    assert out["mode"] == "swarm_convergence"
    assert out["agents"] == []


def test_absent_sequence_is_not_invented():
    assert "sequence" not in request_mod.normalize()


def test_explicit_null_is_preserved_so_the_chain_can_refuse_it():
    out = request_mod.normalize(sequence=None)
    assert "sequence" in out and out["sequence"] is None


def test_duplicates_are_transport_data_not_a_transport_refusal():
    # Two ids can resolve to one harness, and only the chain's pool can know
    # that: transport preserves the value and the chain refuses
    # E_SEQ_DUPLICATE_HARNESS after resolution.
    out = request_mod.normalize(sequence=["hermes", "omp", "hermes"])
    assert out["sequence"] == ["hermes", "omp", "hermes"]


@pytest.mark.parametrize("bad", [
    "hermes,omp",
    3,
    {"sequence": ["a", "b"]},
    ["hermes", 3],
    ["hermes", ""],
    ["hermes", "   "],
    [None],
])
def test_malformed_sequence_raises_request_error(bad):
    with pytest.raises(request_mod.RequestError) as exc:
        request_mod.normalize(sequence=bad)
    assert exc.value.field == "sequence"


# ── write / lenient read / strict read ──────────────────────────────────────


def test_write_read_round_trip_preserves_the_ordered_sequence(tmp_path):
    task_dir = tmp_path / "t-round-trip"
    request_mod.write(task_dir, mode=SEQ_MODE,
                      sequence=["prime-agent", "omp", "hermes"])
    assert request_mod.read(task_dir)["sequence"] == \
        ["prime-agent", "omp", "hermes"]


def test_round_trip_keeps_duplicates_and_order(tmp_path):
    task_dir = tmp_path / "t-dupe"
    request_mod.write(task_dir, mode=SEQ_MODE,
                      sequence=["hermes", "hermes", "omp"])
    assert request_mod.read(task_dir)["sequence"] == \
        ["hermes", "hermes", "omp"]


def test_lenient_read_drops_a_malformed_sequence_without_resetting_mode(tmp_path):
    task_dir = tmp_path / "t-lenient"
    _write_request(task_dir, {"mode": SEQ_MODE, "category": "custom",
                              "sequence": "hermes,omp"})
    out = request_mod.read(task_dir)
    # No default sequence was invented; every other fact survives, `mode` in
    # particular (the defect `read()`'s whole-file fallback would cause).
    assert "sequence" not in out
    assert out["mode"] == SEQ_MODE
    assert out["category"] == "custom"
    assert out["defaults_used"] is True


def test_strict_reader_returns_the_ordered_sequence(tmp_path):
    task_dir = tmp_path / "t-strict"
    _write_request(task_dir, {"mode": SEQ_MODE,
                              "sequence": [" omp ", "hermes"]})
    assert request_mod.read_sequence_strict(task_dir) == ["omp", "hermes"]


def test_strict_reader_returns_none_when_absent(tmp_path):
    missing = tmp_path / "t-absent"
    assert request_mod.read_sequence_strict(missing) is None
    no_key = tmp_path / "t-no-key"
    _write_request(no_key, {"mode": SEQ_MODE})
    assert request_mod.read_sequence_strict(no_key) is None


def test_strict_reader_returns_an_empty_list_as_a_present_refusal(tmp_path):
    task_dir = tmp_path / "t-empty"
    _write_request(task_dir, {"mode": SEQ_MODE, "sequence": []})
    # Present-but-empty is not "absent": the chain refuses it rather than
    # falling through to a configuration default.
    assert request_mod.read_sequence_strict(task_dir) == []


@pytest.mark.parametrize("raw", [
    None,
    "hermes,omp",
    5,
    {"a": "b"},
    ["hermes", 2],
    ["hermes", ""],
])
def test_strict_reader_refuses_malformed_values_that_read_defaults(tmp_path, raw):
    task_dir = tmp_path / "t-bad"
    _write_request(task_dir, {"mode": SEQ_MODE, "sequence": raw})
    with pytest.raises(request_mod.RequestError) as exc:
        request_mod.read_sequence_strict(task_dir)
    assert exc.value.field == "sequence"
    # The lenient reader still describes the rest of the run; the strict one is
    # what the chain uses, and the two are deliberately different. A `null` is
    # preserved by `normalize` (so the chain can refuse it); every other
    # malformed shape is dropped rather than defaulted.
    out = request_mod.read(task_dir)
    if raw is None:
        assert out.get("sequence") is None
    else:
        assert "sequence" not in out


def test_strict_reader_refuses_unparsable_json(tmp_path):
    task_dir = tmp_path / "t-corrupt"
    task_dir.mkdir()
    (task_dir / request_mod.REQUEST_NAME).write_text("{not json", encoding="utf-8")
    with pytest.raises(request_mod.RequestError):
        request_mod.read_sequence_strict(task_dir)


# ── CLI transport ────────────────────────────────────────────────────────────


def test_options_from_args_carries_the_parsed_sequence():
    parser = cli.build_parser()
    args = parser.parse_args([
        "run", "Does X work?", "--mode", SEQ_MODE,
        "--sequence", "hermes,omp", "prime-agent"])
    options = cli._options_from_args(args)
    assert options["sequence"] == ["hermes", "omp", "prime-agent"]
    assert options["mode"] == SEQ_MODE


def test_options_from_args_distinguishes_absent_from_empty():
    args = cli.build_parser().parse_args(["run", "q", "--mode", SEQ_MODE])
    assert cli._options_from_args(args)["sequence"] is None


def test_submit_task_writes_the_ordered_sequence(tasks):
    receipt = cli._submit_task("Does X work?", SEQ_MODE, [], options={
        "sequence": ["prime-agent", "hermes"]})
    record = json.loads((Path(receipt["task_dir"])
                         / request_mod.REQUEST_NAME).read_text())
    assert record["mode"] == SEQ_MODE
    assert record["sequence"] == ["prime-agent", "hermes"]
    assert request_mod.read(receipt["task_dir"])["sequence"] == \
        ["prime-agent", "hermes"]


def _run_cli(argv):
    return cli.main(argv)


def test_cli_refuses_sequence_without_the_mode_before_any_task_dir(tasks, capsys):
    code = _run_cli(["run", "Does X work?", "--sequence", "hermes,omp"])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["submitted"] is False
    assert payload["error"] == "E_SEQ_BAD_CONFIG"
    # No task directory exists: the refusal happens before `_submit_task`.
    assert list(tasks.iterdir()) == []


def test_cli_refuses_agents_with_the_mode_before_any_task_dir(tasks, capsys):
    code = _run_cli(["run", "Does X work?", "--mode", SEQ_MODE,
                     "--agents", "hermes", "omp"])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"] == "E_SEQ_BAD_CONFIG"
    assert list(tasks.iterdir()) == []


@pytest.mark.parametrize("tokens", [["hermes,,omp"], [","], ["hermes,"]])
def test_cli_refuses_an_empty_sequence_token(tasks, capsys, tokens):
    code = _run_cli(["run", "Does X work?", "--mode", SEQ_MODE,
                     "--sequence", *tokens])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"] == "E_SEQ_BAD_CONFIG"
    assert list(tasks.iterdir()) == []


def test_the_documented_form_puts_the_sequence_after_the_positional_task(tasks, monkeypatch):
    """`run "question" --mode swarm_sequential --sequence a,b` keeps the question.

    The flag is `nargs="+"`, so it must come after the positional task (or after
    `--file`); this pins the documented form and that the question stays the
    task, not a sequence entry.
    """
    import adverge.pipeline.entry as entry_mod

    recorded = {}

    def fake_pipeline(task_id, task_description, session_config=None):
        recorded.update(task_id=task_id, task=task_description,
                        session_config=session_config)
        return {"task_id": task_id, "mode": SEQ_MODE, "status": "completed",
                "stop_reason": None, "error": None, "steps": [], "promoted": None,
                "sequence": (session_config or {}).get("sequence")}

    monkeypatch.setattr(entry_mod, "run_pipeline", fake_pipeline)
    code = cli.main(["run", "question text", "--mode", SEQ_MODE,
                     "--sequence", "a,b"])
    assert code == 0
    assert recorded["task"] == "question text"
    assert recorded["session_config"]["sequence"] == ["a", "b"]
    request = json.loads((tasks / recorded["task_id"]
                          / "research_request.json").read_text())
    assert request["sequence"] == ["a", "b"]


# ── console transport ───────────────────────────────────────────────────────


@pytest.fixture()
def console(monkeypatch):
    spawned = []
    monkeypatch.setattr(ask_routes, "_spawn",
                        lambda *a, **k: spawned.append((a, k)) or type(
                            "FakeProc", (), {"pid": 4242, "wait": lambda self: 0})())
    monkeypatch.setattr(ask_routes, "_research_enabled", lambda: True)
    monkeypatch.setattr(ask_routes, "_key_facts", lambda: {
        "configured": 0, "keys_declared": 0, "missing_env": [], "usable": True})
    monkeypatch.setattr(ask_routes, "active_run", lambda: None)
    monkeypatch.setattr(ask_routes, "_roster_ids", lambda: {"hermes", "omp"})
    monkeypatch.setattr(ask_routes, "_IDEMPOTENT", {})
    monkeypatch.setattr(ask_routes, "_ACTIVE", {})
    return spawned


def test_ask_normalises_the_ordered_sequence_into_the_request(tasks, console):
    status, reply = ask_routes.h_research_ask({
        "task": "Does X work?", "mode": SEQ_MODE,
        "sequence": [" prime-agent ", "hermes"]})
    assert status == 202, reply
    task_id = reply["payload"]["task_id"]
    record = json.loads((tasks / task_id / "research_request.json").read_text())
    assert record["sequence"] == ["prime-agent", "hermes"]
    assert record["mode"] == SEQ_MODE
    assert record["agents"] == []
    # The child CLI is started with the ordered list, not with agents.
    argv, kwargs = console[0]
    assert kwargs.get("sequence") == ["prime-agent", "hermes"]
    assert list(argv[4] or []) == []


@pytest.mark.parametrize("body,field", [
    ({"sequence": "hermes,omp"}, "sequence"),
    ({"sequence": [1, 2]}, "sequence"),
    ({"sequence": ["hermes", ""]}, "sequence"),
])
def test_ask_refuses_malformed_sequence_with_the_fields_shape(tasks, console, body, field):
    body = dict(body, task="Does X work?")
    if "mode" not in body:
        body["mode"] = SEQ_MODE
    status, reply = ask_routes.h_research_ask(body)
    assert status == 400, reply
    assert field in reply["fields"]
    assert list(tasks.iterdir()) == []


def test_ask_refuses_sequence_without_the_mode(tasks, console):
    status, reply = ask_routes.h_research_ask({
        "task": "Does X work?", "mode": "swarm_convergence",
        "sequence": ["hermes", "omp"]})
    assert status == 400
    assert "sequence:mode" in reply["fields"]


def test_ask_refuses_agents_with_the_mode(tasks, console):
    status, reply = ask_routes.h_research_ask({
        "task": "Does X work?", "mode": SEQ_MODE,
        "agents": ["hermes", "omp"]})
    assert status == 400
    assert "agents" in reply["fields"]


def test_spawn_appends_sequence_and_never_agents(tasks, monkeypatch, tmp_path):
    captured = {}

    class FakeProc:
        pid = 4242
        stdout = None

        def wait(self):
            return 0

    def fake_popen(argv, **kwargs):
        captured["argv"] = list(argv)
        return FakeProc()

    class NoThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

    monkeypatch.setattr(ask_routes.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(ask_routes.threading, "Thread", NoThread)
    task_dir = tmp_path / "task-1"
    task_dir.mkdir()
    (task_dir / "task.md").write_text("q", encoding="utf-8")
    ask_routes._spawn("task-1", task_dir, SEQ_MODE, "general", [],
                      sequence=["hermes", "omp"])
    argv = captured["argv"]
    assert "--agents" not in argv
    assert argv[argv.index("--sequence") + 1] == "hermes,omp"
