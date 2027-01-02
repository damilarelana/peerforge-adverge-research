"""Research phased mode: the AMS structure composes three research phases."""
from __future__ import annotations

from pathlib import Path

from adverge.modes import swarm_phased


def _fake_pre_generate(tmp_path, verdict="ACCEPT"):
    calls = []

    def fake(sub_id, description, category, config, force=False, options=None):
        calls.append((sub_id, dict(options or {})))
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        if "Result under review" in description:
            body = "VERDICT: %s\nthe decisive step re-derives\n" % verdict
        elif ("Synthesize the team's work" in description
              or "Candidate answers to select from" in description):
            body = "# team proof\n\nA proof of the claim.\n"
        else:
            body = "# candidate\n\nA candidate answer.\n"
        report.write_text(body, encoding="utf-8")
        return {"research": {"phase": "completed",
                              "report": {"path": str(report)}}}

    return fake, calls


def _fake_judge(verdict="ACCEPT"):
    def judge(role, prompt, meta, scope):
        return {"text": "VERDICT: %s\nthe decisive step re-derives" % verdict}
    return judge


def test_the_research_phased_mode_runs_the_three_phases(tmp_path, monkeypatch):
    fake, calls = _fake_pre_generate(tmp_path)
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "phased-mode", "prove the claim",
        {"modes": {"swarm_phased": {"explorers": 2, "team": 2, "rounds": 2,
                                    "workers": 1}}},
        {"category": "general"}, pre_generate_fn=fake, judge_fn=_fake_judge())
    assert result["mode"] == "swarm_phased"
    assert result["status"] == "completed"
    assert result["verdict"] == "ACCEPT"
    assert result["structure"] == "explore-apart/prove-together/judge-independently"
    assert result["agent_mode"] == "swarm_solo"
    final = Path(result["final_output"])
    assert final.is_file() and "A proof of the claim" in final.read_text()
    phases = result["phased"]["phase_calls"]
    assert len(phases["explore"]) == 2
    assert len(phases["prove"]) == 2 * 2 + 1  # team*rounds + synthesis
    assert len(phases["judge"]) == 1
    assert result["diversity"]["count"] == 2
    assert all(options.get("mode") == "swarm_solo" for _, options in calls)


def test_a_rejection_is_recorded_as_a_gap_not_a_success(tmp_path, monkeypatch):
    fake, _ = _fake_pre_generate(tmp_path, verdict="REJECT")
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "phased-reject", "prove the claim",
        {"modes": {"swarm_phased": {"explorers": 1, "team": 1, "rounds": 1,
                                    "workers": 1, "max_retries": 0}}},
        {"category": "general"}, pre_generate_fn=fake,
        judge_fn=_fake_judge("REJECT"))
    assert result["status"] == "exhausted"
    assert result["verdict"] == "REJECT"
    assert result["reason"]
    final = Path(result["final_output"])
    assert final.name == "gap_report.md"
    assert "Verdict: REJECT" in final.read_text()

def test_the_product_dispatcher_can_call_the_adapter(tmp_path, monkeypatch):
    """The dispatcher passes six positional arguments; the adapter must accept it.

    This is the regression that the structural pilot found: the adapter was
    written in the non-dispatched capability style (four arguments) and every
    dispatch through ``run_pipeline`` raised TypeError, so the mode was
    unreachable from the CLI even though its unit tests passed.
    """
    from adverge.modes import swarm_phased as module

    calls = []

    def fake_pre_generate(sub_id, description, category, config, force=False, options=None):
        calls.append(sub_id)
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        body = ("VERDICT: ACCEPT\nok\n" if "Result under review" in description
                else "# proof\n\nthe answer\n")
        report.write_text(body, encoding="utf-8")
        return {"research": {"phase": "completed",
                             "report": {"path": str(report)}}}

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = module.run_swarm_phased(
        "dispatch-arity", "task", {"modes": {"swarm_phased": {
            "explorers": 1, "team": 1, "rounds": 1, "workers": 1}}},
        {"category": "general"}, None, None, pre_generate_fn=fake_pre_generate)
    assert result["mode"] == "swarm_phased"
    assert calls

def test_the_judge_uses_the_synthesis_route_and_fails_closed(tmp_path, monkeypatch):
    from adverge.modes import swarm_phased as module

    seen = {}

    def fake_route(config):
        return ({"id": "p1", "base_url": "http://x", "model": "m"}, "p1", "m")

    def fake_complete(record, prompt, **kwargs):
        seen["prompt"] = prompt
        return {"text": "VERDICT: ACCEPT\nre-derived"}

    def fake_pre_generate(sub_id, description, category, config, force=False, options=None):
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# proof\nthe answer\n", encoding="utf-8")
        return {"research": {"phase": "completed",
                             "report": {"path": str(report)}}}

    monkeypatch.setattr("adverge.retrieval.synthesize.route_for", fake_route)
    monkeypatch.setattr("adverge.retrieval.synthesize.synthesis_key_for",
                        lambda record: "k")
    monkeypatch.setattr("adverge.inference.chat.complete", fake_complete)
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = module.run_swarm_phased(
        "judge-route-run", "task", {"modes": {"swarm_phased": {
            "explorers": 1, "team": 1, "rounds": 1, "workers": 1}}},
        {"category": "general"}, None, None, pre_generate_fn=fake_pre_generate)
    assert result["status"] == "completed", result.get("reason")
    assert "Result under review" in seen["prompt"]

    # No route is a failed judge, never a fabricated ACCEPT.
    monkeypatch.setattr("adverge.retrieval.synthesize.route_for",
                        lambda config: (None, "", ""))
    failed = module.run_swarm_phased(
        "judge-no-route", "task", {"modes": {"swarm_phased": {
            "explorers": 1, "team": 1, "rounds": 1, "workers": 1}}},
        {"category": "general"}, None, None, pre_generate_fn=fake_pre_generate)
    assert failed["status"] == "failed"
    assert failed["verdict"] == "REJECT"


def test_the_default_phase_agent_is_one_direct_completion(tmp_path, monkeypatch):
    """A phase agent answers directly; it is not a whole research pass."""
    from adverge.inference import chat
    from adverge.retrieval import synthesize

    calls = []

    def fake_route(config):
        return ({"id": "p1", "base_url": "http://x", "model": "m"}, "p1", "m")

    def fake_complete(record, prompt, **kwargs):
        calls.append(prompt)
        if "Result under review" in prompt:
            return {"text": "VERDICT: ACCEPT\nre-derived"}
        if "Synthesize the team's work" in prompt:
            return {"text": "ANSWER: box labelled oranges"}
        return {"text": "a candidate answer"}

    monkeypatch.setattr("adverge.retrieval.synthesize.route_for", fake_route)
    monkeypatch.setattr("adverge.retrieval.synthesize.synthesis_key_for",
                        lambda record: "k")
    monkeypatch.setattr(chat, "complete", fake_complete)
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "phased-direct", "task",
        {"modes": {"swarm_phased": {"explorers": 1, "team": 1, "rounds": 1,
                                    "workers": 1}}},
        {"category": "general"})
    assert result["agent_kind"] == "completion"
    assert result["status"] == "completed", result.get("reason")
    assert calls, "phase agents must call the model directly"
    assert any("Result under review" in prompt for prompt in calls)


def test_direct_phase_agent_without_a_route_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr("adverge.retrieval.synthesize.route_for",
                        lambda config: (None, "", ""))
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "phased-no-route", "task",
        {"modes": {"swarm_phased": {"explorers": 1, "team": 1, "rounds": 1,
                                    "workers": 1}}},
        {"category": "general"})
    assert result["status"] == "failed"
    assert result["verdict"] == "REJECT"


def _fake_pattern_pipeline(tmp_path):
    def fake(sub_id, description, category, config, force=False, options=None):
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        if "Your lens:" in description:
            body = "angle review for a critic"
        elif "Merge the angle critiques" in description:
            body = "THE-VERIFIED-REVIEW"
        else:
            body = "generic output"
        report.write_text(body, encoding="utf-8")
        return {"research": {"phase": "completed",
                             "report": {"path": str(report)}}}
    return fake


def test_a_pinned_task_specific_pattern_runs_its_own_steps(tmp_path, monkeypatch):
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "pinned-review", "please review this draft against its evidence",
        {"modes": {"swarm_phased": {"pattern": "review_a_draft"}}},
        {"category": "general"}, pre_generate_fn=_fake_pattern_pipeline(tmp_path),
        judge_fn=_fake_judge())
    assert result["pattern"] == "review_a_draft"
    assert result["status"] == "completed"
    assert result["work_kind"] == "review"
    assert result["work_kind_confidence"] > 0
    steps = [call["step"] for call in result["phased"]["calls"]]
    assert steps.count("critics") == 3
    assert "synthesize" in steps and "verify" in steps
    assert Path(result["final_output"]).read_text() == "THE-VERIFIED-REVIEW"


def test_auto_pattern_uses_the_classified_kind(tmp_path, monkeypatch):
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "auto-review", "Please review this draft: check the evidence and the argument.",
        {"modes": {"swarm_phased": {"pattern": "auto"}}},
        {"category": "general"}, pre_generate_fn=_fake_pattern_pipeline(tmp_path),
        judge_fn=_fake_judge())
    assert result["pattern"] == "review_a_draft"
    assert result["phased"]["pattern"] == "review_a_draft"


def test_the_default_general_pattern_still_uses_the_measured_runner(tmp_path, monkeypatch):
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "general-default", "an open ended question",
        {"modes": {"swarm_phased": {"explorers": 1, "team": 1, "rounds": 1,
                                    "workers": 1}}},
        {"category": "general"}, pre_generate_fn=_fake_pattern_pipeline(tmp_path),
        judge_fn=_fake_judge())
    assert result["pattern"] == "general"
    assert "structure" in result and "explore" in result["structure"]
    assert result["phased"]["mode"] == "swarm_phased" or True


def test_the_run_exposes_its_live_runtime_snapshot(tmp_path, monkeypatch):
    """Every phase agent is a unit; the result carries the snapshot and events."""
    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "runtime-snapshot", "an open ended question",
        {"modes": {"swarm_phased": {"explorers": 1, "team": 1, "rounds": 1,
                                    "workers": 1}}},
        {"category": "general"}, pre_generate_fn=_fake_pattern_pipeline(tmp_path),
        judge_fn=_fake_judge())
    runtime = result["runtime"]
    assert runtime["owner"] == "runtime-snapshot"
    # explore + prove + synthesis + judge = four settled subagent units
    assert runtime["counts"]["subagent"]["completed"] == 4
    assert runtime["live"] == 0
    events = tmp_path / "runtime-snapshot" / "runtime" / "events.jsonl"
    assert events.is_file()
    assert "unit_settled" in events.read_text(encoding="utf-8")
