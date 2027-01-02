"""One mode-level handoff for every AC mode: start, phase, finish, resume.

``handoff.py`` remains the sequential chain's pinned contract. This module is
the generic lifecycle the other modes use: the record is bounded, redacted,
carries artifact refs and pending work, and never copies the transcript.
"""
from __future__ import annotations

import json
from pathlib import Path

from adverge.runner import mode_handoff as mh


def test_start_records_goal_and_has_no_transcript(tmp_path):
    payload = mh.start(tmp_path, task_id="t1", mode="swarm_solo",
                       goal="Fix the parser", constraints=["keep tests"],
                       refs=["adverge/parser.py"])

    loaded = mh.load(tmp_path)
    assert loaded == payload
    assert loaded["mode"] == "swarm_solo"
    assert loaded["status"] == "running"
    assert loaded["phase"] == "start"
    assert loaded["attempt"] == 1
    assert loaded["constraints"] == ["keep tests"]
    assert "prompt" not in json.dumps(loaded).lower()


def test_phase_without_start_does_not_manufacture_a_record(tmp_path):
    assert mh.record_phase(tmp_path, phase="generate", status="completed") is None
    assert not (tmp_path / mh.FILE_NAME).exists()


def test_failed_phase_keeps_pending_and_resume_is_bounded_and_redacted(tmp_path):
    mh.start(tmp_path, task_id="t1", mode="swarm_convergence",
             goal="Use sk-abcdefghijklmnopqrstuvwxyz123456")
    payload = mh.record_phase(
        tmp_path, phase="generate", status="failed",
        pending=["retry the failed harness"],
        effects=["tasks/t1/final/draft.md"],
        evidence=["assertion failed"],
        error="api_key=supersecretvalue")

    assert payload["status"] == "failed"
    assert payload["pending"] == ["retry the failed harness"]
    assert payload["effects"] == ["tasks/t1/final/draft.md"]
    assert payload["error"] == "[redacted]"
    block = mh.prompt_block(payload)
    assert "retry the failed harness" in block
    assert "tasks/t1/final/draft.md" in block
    assert "supersecretvalue" not in block
    assert "sk-abcdefghijklmnopqrstuvwxyz123456" not in block
    assert len(block.encode("utf-8")) <= mh.MAX_BLOCK_BYTES


def test_finish_result_keeps_accepted_artifacts_and_names_partial(tmp_path):
    mh.start(tmp_path, task_id="t1", mode="swarm_verifier", goal="Pick one")
    payload = mh.finish_result(tmp_path, {
        "status": "completed_with_failures",
        "final_output": "tasks/t1/final/winner.md",
        "batch": {"artifacts": ["tasks/t1/items/001/artifact.md"]},
        "error": "one candidate failed",
    })

    assert payload["status"] == "partial"
    assert payload["completed"] is False
    assert "tasks/t1/final/winner.md" in payload["effects"]
    assert "tasks/t1/items/001/artifact.md" in payload["effects"]
    assert payload["pending"]
    assert payload["error"] == "one candidate failed"


def test_finish_result_completes_only_on_an_accepted_status(tmp_path):
    mh.start(tmp_path, task_id="t1", mode="swarm_solo", goal="One pass")
    payload = mh.finish_result(tmp_path, {"status": "completed",
                                          "winner_path": "tasks/t1/final/out.md"})

    assert payload["status"] == "completed"
    assert payload["completed"] is True
    assert payload["pending"] == []
    assert not mh.is_resumable(payload)


def test_prepare_resumes_only_a_resumable_record_and_marks_it(tmp_path):
    mh.start(tmp_path, task_id="t1", mode="swarm_relay", goal="First attempt")
    mh.record_phase(tmp_path, phase="generate", status="failed",
                    pending=["finish the fixer stage"])

    handoff, task = mh.prepare(tmp_path, task_id="t1", mode="swarm_relay",
                               task_description="Do the task", resume=True)

    assert handoff["resumed"] is True
    assert handoff["attempt"] == 2
    assert handoff["previous"]["status"] == "failed"
    assert task.startswith("# Prior mode handoff")
    assert "finish the fixer stage" in task
    assert task.endswith("Do the task")

    mh.finish_result(tmp_path, {"status": "completed",
                                "winner_path": "tasks/t1/final/out.md"})
    _handoff, task_again = mh.prepare(tmp_path, task_id="t1", mode="swarm_relay",
                                      task_description="Do the task", resume=True)
    assert _handoff["resumed"] is False
    assert task_again == "Do the task"


def test_a_completed_status_without_an_effect_is_partial(tmp_path):
    mh.start(tmp_path, task_id="t1", mode="swarm_solo", goal="One pass")
    payload = mh.finish_result(tmp_path, {"status": "completed"})

    assert payload["status"] == "partial"
    assert payload["completed"] is False
    assert payload["effect_state"] == "no_effect"
    assert payload["pending"]
    assert mh.is_resumable(payload)


def test_a_file_the_mode_wrote_counts_as_the_effect(tmp_path):
    mh.start(tmp_path, task_id="t1", mode="swarm_solo", goal="One pass")
    final = tmp_path / "final"
    final.mkdir()
    (final / "stage_output.md").write_text("# result\n", encoding="utf-8")
    payload = mh.finish_result(tmp_path, {"status": "completed"})

    assert payload["status"] == "completed"
    assert payload["completed"] is True
    assert payload["effect_state"] == "artifact"
    assert str(final / "stage_output.md") in payload["effects"]


def test_a_resume_block_is_byte_capped(tmp_path):
    mh.start(tmp_path, task_id="t1", mode="swarm_sidekick",
             goal="x" * 500, constraints=["y" * 500 for _ in range(20)],
             refs=["z" * 500 for _ in range(20)])
    block = mh.prompt_block(mh.load(tmp_path), max_bytes=400)
    assert len(block.encode("utf-8")) <= 400 + 120  # truncation note is bounded
    assert "handoff truncated" in block


def test_run_pipeline_writes_the_handoff_for_a_non_sequential_mode(tmp_path, monkeypatch):
    """The generic layer is wired at the pipeline entry, not only in the chain."""
    from adverge.pipeline import entry

    monkeypatch.chdir(tmp_path)
    config = {"retrieval": {"enabled": False},
              "agent_matrix": {"enabled": False},
              "part311": {"enabled": False},
              "references": {"dir": "references"}}
    monkeypatch.setattr(entry, "read_global_config",
                        lambda: (config, {"state": "ok", "path": "config.json",
                                          "error": ""}))
    monkeypatch.setattr(entry, "_dispatch", lambda *args, **kwargs: {
        "task_id": "handoff-int", "mode": "swarm_solo", "status": "failed",
        "error": "boom"})

    result = entry.run_pipeline("handoff-int", "Do it", {"mode": "swarm_solo"})

    payload = mh.load(tmp_path / "tasks" / "handoff-int")
    assert payload["mode"] == "swarm_solo"
    assert payload["status"] == "failed"
    assert payload["pending"]
    assert Path(result["mode_handoff"]).resolve() == (
        tmp_path / "tasks" / "handoff-int" / "mode_handoff.json").resolve()
