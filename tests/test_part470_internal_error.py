"""PART 470 — an internal error is not a verdict about the sources.

The research hook used to answer every unexpected exception with
`no_viable_path` and `phase: "absent"`. Two independent readers therefore saw
"the task never asked for research" and "the literature has nothing" when the
truth was a defect. `loop.run` had already learned this lesson for its own
handler; the hook kept the old shape, and `internal_error` was a declared halt
reason that nothing ever wrote.

These tests drive the real `pre_generate` (with a temporary task root) and the
real engine (with its spawn stub), so the finding is produced by the shipped
code path rather than by a re-implementation.
"""
import builtins
import json

import pytest

from tests.test_part330_budget import FakeProc, _config, _workspace


def _tasks(tmp_path, monkeypatch):
    import adverge.retrieval.pipeline_hook as hook

    root = tmp_path / "tasks"
    (root / "task-1").mkdir(parents=True)
    monkeypatch.setattr(hook, "tasks_root", lambda: root)
    return hook, root


# ── the hook's own handler ────────────────────────────────────────────────


def test_t470_01_a_classifier_defect_is_named_not_called_absent(tmp_path, monkeypatch):
    """False direction: a defect must not be reported as a non-research task."""
    hook, root = _tasks(tmp_path, monkeypatch)

    def boom(*_a, **_k):
        raise RuntimeError("classifier table missing")

    monkeypatch.setattr(hook, "understand_query", boom)
    summary = hook.pre_generate("task-1", "Does X reduce Y?", "general",
                                {"retrieval": {"enabled": True}}, force=True)
    research = summary["research"]
    assert research["phase"] == "halted", research
    assert research["halted_reason"] == "internal_error", research
    assert "RuntimeError: classifier table missing" in research["error"], research
    assert research["session"] == "task-1"
    assert research["phase"] != "absent"
    assert research.get("halted_reason") != "no_viable_path"


def test_t470_02_a_loop_defect_is_persisted_with_its_exception(tmp_path, monkeypatch):
    """The session the operator reopens carries the same fact as the summary."""
    import adverge.retrieval.loop as loop_mod

    hook, root = _tasks(tmp_path, monkeypatch)

    def boom(*_a, **_k):
        raise AttributeError("run record has no task id")

    monkeypatch.setattr(loop_mod, "run", boom)
    summary = hook.pre_generate("task-1", "Does X reduce Y?", "general",
                                {"retrieval": {"enabled": True}}, force=True)
    research = summary["research"]
    assert research["phase"] == "halted", research
    assert research["halted_reason"] == "internal_error", research

    state = json.loads((root / "task-1" / "research_session.json").read_text())
    assert state["phase"] == "halted", state.get("phase")
    assert state["halted_reason"] == "internal_error", state.get("halted_reason")
    assert state["failure"] == "internal_error", state.get("failure")
    assert "AttributeError" in state["error"], state.get("error")
    assert state["convergence_blocked"] is True


def test_t470_03_a_clean_non_research_task_keeps_the_plain_absent_meaning(tmp_path, monkeypatch):
    """The fix does not turn every ordinary coding task into a halted one."""
    hook, root = _tasks(tmp_path, monkeypatch)
    summary = hook.pre_generate("task-1", "Rename this variable.", "general",
                                {"retrieval": {"enabled": True}})
    assert summary["research"]["phase"] == "absent", summary
    assert "error" not in summary["research"]
    assert "halted_reason" not in summary["research"]


def test_t470_04_the_halt_vocabulary_already_names_internal_error():
    """The reason is in the closed sets; the defect was that nothing wrote it."""
    from adverge.retrieval import progress, session

    assert "internal_error" in session.HALT_REASONS
    assert "internal_error" in progress._FAIL_REASONS


# ── the engine's own net ──────────────────────────────────────────────────


def _run(tmp_path, monkeypatch, question="Write a short note."):
    from adverge.runner.engine import plan_for, run_plan

    tmp_path.mkdir(parents=True, exist_ok=True)
    _workspace(tmp_path)

    def spawn(spec, invocation, prompt, task_dir):
        return FakeProc()

    config = _config(("hermes", "pi", "opencode"))
    config["retrieval"] = {"enabled": True}
    return run_plan("t470", question, config=config,
                    session_config={"mode": "swarm_convergence", "category": "general"},
                    plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp_path)


def test_t470_05_the_engine_keeps_the_hook_error_instead_of_dropping_it(tmp_path, monkeypatch):
    """A hook that raises is still recorded with its exception, and the run finishes."""
    import adverge.retrieval.pipeline_hook as hook

    def boom(*_a, **_k):
        raise RuntimeError("hook exploded")

    monkeypatch.setattr(hook, "pre_generate", boom)
    result = _run(tmp_path, monkeypatch)
    research = result["research"]
    assert research["phase"] == "halted", research
    assert research["halted_reason"] == "internal_error", research
    assert "RuntimeError: hook exploded" in research["error"], research
    assert result["research_evidence_ids"] == []
    assert result["rounds"], "the run must still execute its rounds"
    assert result["winner_path"], "the run must still produce a winner"


def test_t470_06_a_missing_retrieval_package_is_absent_with_a_reason(tmp_path, monkeypatch):
    """A build without the package is not a failed investigation."""
    real_import = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name == "adverge.retrieval.pipeline_hook":
            raise ImportError("no retrieval package in this build")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    result = _run(tmp_path, monkeypatch)
    research = result["research"]
    assert research["phase"] == "absent", research
    assert research["reason"] == "retrieval_unavailable", research
    assert "error" not in research


def test_t470_07_a_session_constructor_failure_is_named(tmp_path, monkeypatch):
    """A constructor that raises is the same contract: name it, do not crash.

    Before this test the handler and the `finally` both referenced `session`
    before it was bound, so a constructor failure escaped as an
    UnboundLocalError from the cleanup path.
    """
    hook, root = _tasks(tmp_path, monkeypatch)

    class Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("session store unavailable")

    monkeypatch.setattr(hook, "ResearchSession", Boom)
    summary = hook.pre_generate("task-1", "Does X reduce Y?", "general",
                                {"retrieval": {"enabled": True}}, force=True)
    research = summary["research"]
    assert research["phase"] == "halted", research
    assert research["halted_reason"] == "internal_error", research
    assert "RuntimeError: session store unavailable" in research["error"], research
    assert not (root / "task-1" / "research_session.json").exists()
