"""The automatic research trigger reads the operator task, not appended context."""
from __future__ import annotations

from adverge.retrieval.pipeline_hook import pre_generate


def test_curated_reference_text_does_not_trigger_the_research_loop():
    config = {"retrieval": {"enabled": True}}
    task = ("Hello.\n\n## CURATED REFERENCES (user-vouched; cite by id)\n"
            "A paper about research and literature review.\n")
    result = pre_generate("trigger-1", task, "general", config,
                          trigger_text="Hello.")
    assert result["research"]["phase"] == "absent"


def test_the_operator_task_still_triggers_when_it_is_research_shaped(tmp_path, monkeypatch):
    # Keep this branch from starting a real retrieval session: the point is the
    # trigger decision, not the loop. A missing session path returns halted/absent
    # after the trigger test, never a network call.
    import adverge.retrieval.pipeline_hook as hook
    seen = {}

    class Session:
        state = {"phase": "planning"}

        def __init__(self, **kwargs):
            seen.update(kwargs)
            raise hook.SessionLocked("stop after the trigger")

    monkeypatch.setattr(hook, "ResearchSession", Session)
    config = {"retrieval": {"enabled": True}}
    result = pre_generate("trigger-2", "Investigate this question.",
                          "general", config, trigger_text="Investigate this question.")
    assert result["research"]["phase"] == "halted"
    assert result["research"]["halted_reason"] == "locked"
    assert seen.get("task_id") == "trigger-2"
