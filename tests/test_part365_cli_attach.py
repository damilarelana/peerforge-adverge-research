"""PART 365 §365.6: a task id is unique, and `run` can attach to one that exists.

Two submissions in the same second with the same text used to share one directory
(`mkdir(exist_ok=True)`), which merged two questions into one session and made the
second run resume the first. The console attaches a run it has already recorded, so
that path must refuse an unknown id instead of creating an empty task.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(CHECKOUT / "development" / "code" / "adverge" / "retrieval"))

from adverge.retrieval import cli  # noqa: E402


@pytest.fixture()
def tasks(monkeypatch, tmp_path):
    root = tmp_path / "tasks"
    root.mkdir()
    monkeypatch.setattr(cli, "tasks_root", lambda: root)
    return root


def test_two_asks_in_one_second_do_not_share_a_directory(tasks):
    first = cli._submit_task("Same question, twice.", "swarm_convergence", [])
    second = cli._submit_task("Same question, twice.", "swarm_convergence", [])

    assert first["task_id"] != second["task_id"]
    assert Path(first["task_dir"]).is_dir() and Path(second["task_dir"]).is_dir()
    assert len([p for p in tasks.iterdir() if p.is_dir()]) == 2
    # The question itself is the same; only the directory differs.
    assert (Path(first["task_dir"]) / "task.md").read_text() == \
           (Path(second["task_dir"]) / "task.md").read_text()


def test_attach_writes_into_the_existing_directory(tasks):
    existing = tasks / "20260101T000000Z-attach"
    existing.mkdir()
    (existing / "task.md").write_text("old question", encoding="utf-8")

    receipt = cli._submit_task("new question", "swarm_solo", ["agent-a"],
                               "20260101T000000Z-attach")

    assert receipt["task_id"] == "20260101T000000Z-attach"
    assert (existing / "task.md").read_text() == "new question"
    request = json.loads((existing / "research_request.json").read_text())
    assert request["mode"] == "swarm_solo"
    assert request["agents"] == ["agent-a"]
    assert request["origin"] == "peerforge research run --task-id"
    assert "attached_at" in request


def test_attach_refuses_an_unknown_id(tasks):
    with pytest.raises(ValueError) as exc:
        cli._submit_task("q", "swarm_solo", [], "does-not-exist")
    assert str(exc.value) == "unknown_task"
    assert not (tasks / "does-not-exist").exists()


@pytest.mark.parametrize("bad", ["../escape", "a/b", "", "x" * 129])
def test_attach_refuses_a_path_like_id(tasks, bad):
    with pytest.raises(ValueError) as exc:
        cli._submit_task("q", "swarm_solo", [], bad)
    assert str(exc.value) == "invalid_task_id"


def test_cli_exits_2_with_a_json_refusal(tasks, tmp_path):
    script = ("import sys; sys.argv = ['peerforge', 'research', 'run', "
              "'--task-id', '__nope__', '--mode', 'swarm_solo', 'q']; "
              "from adverge.retrieval import cli; raise SystemExit(cli.main(sys.argv[2:]))")
    proc = subprocess.run([sys.executable, "-c", script], cwd=str(ROOT),
                          capture_output=True, text=True, timeout=60,
                          env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT)})
    assert proc.returncode == 2, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["submitted"] is False
    assert payload["error"] == "unknown_task"
    assert payload["task_id"] == "__nope__"
