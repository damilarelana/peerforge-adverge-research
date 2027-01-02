"""Workflow mapping/reconciliation across tasks, AC modes and swarm axes."""
from __future__ import annotations

import pytest

from adverge import task_plan
from adverge.phases import workflow_mapping
from adverge.routing import provider_store
from adverge.security import secrets_store


def test_a_saved_provider_key_without_env_metadata_is_seen_by_retrieval(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    provider_store.set_credential("deepseek", "test-key-not-real", env="")
    assert secrets_store.retrieval_secret("DEEPSEEK_API_KEY") == "test-key-not-real"
    assert secrets_store.retrieval_secret("OPENAI_API_KEY") is None


def test_a_custom_provider_record_links_its_env_to_the_stored_key(monkeypatch):
    monkeypatch.delenv("CUSTOM_API_KEY", raising=False)
    provider_store.save_record({
        "id": "custom-deep", "provider": "custom", "display_name": "Custom",
        "base_url": "https://example.invalid/v1",
        "api_key_env": "CUSTOM_API_KEY",
        "models": [{"id": "m1"}], "model": "m1", "key_required": True})
    provider_store.set_credential("custom-deep", "custom-key", env="")
    assert secrets_store.retrieval_secret("CUSTOM_API_KEY") == "custom-key"


def _understanding(text="Cosmic Garou versus Kaido"):
    return {
        "domain": "culture",
        "intent": "comparison",
        "source_types": ["web"],
        "prompt_brief": {
            "intent": "comparison", "domain": "culture", "executor": "research",
            "entities": ["Cosmic Garou", "Kaido"],
            "focus_terms": ["cosmic", "garou", "versus", "kaido"],
            "search_query": text,
        },
    }


def test_task_kinds_map_to_the_right_named_workflow_patterns():
    cases = {
        "Create an image: explore visual directions and write the brief.":
            ("image_generation", "create_an_image"),
        "Turn this meeting transcript into minutes with action items.":
            ("minutes_extraction", "prepare_meeting_minutes"),
        "Prove that for every integer n, n+1 divides n^2+1, or give a counterexample.":
            ("proof", "general"),
        "Write a short story from a premise with a consequential choice.":
            ("creative_writing", "write_a_story"),
    }
    for text, (kind, pattern) in cases.items():
        mapping = workflow_mapping.build(
            text, _understanding(), {}, mode="swarm_phased",
            config={"modes": {"swarm_phased": {"pattern": "auto"}}})
        assert mapping["work_kind"] == kind, text
        assert mapping["workflow"]["recommended_pattern"] == pattern
        assert mapping["workflow"]["effective_pattern"] == pattern
        assert mapping["workflow"]["selected_by"] == (
            "deterministic_work_classifier_auto")
        assert mapping["workflow"]["steps"]

    finalized = workflow_mapping.build(
        "Finalize this draft for the final output.", _understanding(), {},
        mode="swarm_phased",
        config={"modes": {"swarm_phased": {"pattern": "auto"}}},
        session={"task_kind": {"task_kind": {"kind": "draft_finalization"}}})
    assert finalized["work_kind"] == "review"
    assert finalized["workflow"]["effective_pattern"] == "review_a_draft"


def test_ac_mode_and_swarm_axes_are_recorded_not_silently_changed():
    config = {
        "modes": {"swarm_phased": {
            "pattern": "review_a_draft",
            "topology": "debate",
            "interaction_protocol": {
                "name": "critique-protocol",
                "phases": ["explore", "critique", "judge"],
            },
            "orchestration": "phased-tree",
        }},
    }
    session = {"topology": "star"}
    mapping = workflow_mapping.build(
        "Review this draft.", _understanding(), {}, mode="swarm_phased",
        config=config, session=session)
    assert mapping["ac_mode"] == "swarm_phased"
    assert mapping["axes"]["topology"]["name"] == "star"
    assert mapping["axes"]["interaction_protocol"]["name"] == "critique-protocol"
    assert mapping["axes"]["interaction_protocol"]["phases"] == [
        "explore", "critique", "judge"]
    assert mapping["axes"]["orchestration"]["name"] == "phased-tree"
    assert mapping["workflow"]["effective_pattern"] == "review_a_draft"
    assert mapping["workflow"]["selected_by"] == "operator_mode_pattern"
    assert mapping["brain"]["agents_may_not_silently_change_mode_or_pattern"] is True
    assert mapping["assignment"]


@pytest.mark.parametrize("mode", [
    "swarm_solo", "swarm_relay", "swarm_convergence",
    "swarm_verifier", "swarm_phased", "swarm_tasktree",
])
def test_every_ac_mode_builds_a_mapping_with_its_own_assignment(mode):
    mapping = workflow_mapping.build(
        "Create an image: explore visual directions and write the brief.",
        _understanding(), {}, mode=mode,
        config={"modes": {mode: {"pattern": "auto"}}})
    assert mapping["axes"]["ac_mode"] == mode
    assert mapping["brain"]["task_assignment"] == "selected_ac_mode_plan"
    assert all(row["mode"] == mode for row in mapping["assignment"])
    assert mapping["workflow"]["steps"]


def test_reconciliation_records_drift_and_repair_scope():
    mapping = workflow_mapping.build(
        "Create an image: explore visual directions and write the brief.",
        _understanding(), {}, mode="swarm_phased",
        config={"modes": {"swarm_phased": {"pattern": "auto"}}})
    clean = workflow_mapping.reconcile(
        _understanding(), mapping, phase="iteration", mode="swarm_phased")
    assert clean["aligned"] is True
    assert clean["action"] == "continue"

    drift = workflow_mapping.reconcile(
        _understanding(), mapping, phase="iteration", mode="swarm_phased",
        findings=[{"text": "no_on_topic_evidence: the claims are off-topic"}])
    assert drift["aligned"] is False
    assert "evidence_or_subject_drift" in drift["drift"]
    assert drift["action"] == "revisit_prompt_understanding_and_route"

    repair = workflow_mapping.reconcile(
        _understanding(), mapping, phase="repair", repair=True,
        findings=[{"problem": "paragraph does not quote the draft"}],
        mode="swarm_phased")
    assert repair["aligned"] is True
    assert repair["action"] == "repair_in_owning_stage_with_mapping_constraints"

    mismatch = workflow_mapping.reconcile(
        _understanding(), mapping, phase="iteration", mode="swarm_solo")
    assert mismatch["aligned"] is False
    assert "mode_mapping_mismatch" in mismatch["drift"]


def test_same_topology_has_different_layer_profiles_for_sidekick_and_convergence():
    config = {
        "modes": {
            "swarm_sidekick": {"pattern": "review_a_draft",
                               "topology": "mesh"},
            "swarm_convergence": {"pattern": "review_a_draft",
                                  "topology": "mesh"},
        },
    }
    prompt = "Review this draft: critique the claims."
    sidekick = workflow_mapping.build(
        prompt, _understanding(), {}, mode="swarm_sidekick", config=config)
    convergence = workflow_mapping.build(
        prompt, _understanding(), {}, mode="swarm_convergence", config=config)

    assert sidekick["layers"]["schema"] == "workflow-mapping-layers/2"
    assert sidekick["mode_profile"]["stage_panel"]["roles"] == [
        "main", "sidekick"]
    assert sidekick["mode_profile"]["execution_plan"]["roles"] == [
        "main", "sidekick"]
    assert sidekick["mode_profile"]["execution_plan"]["max_agents"] == 2
    assert sidekick["layers"]["swarm_topology"]["critique_pair_count"] == 2
    assert "REVIEW" in sidekick["layers"]["agent_interaction_protocol"]["phases"]
    assert "RESPOND_REVISE" in sidekick["layers"]["agent_interaction_protocol"]["phases"]

    assert convergence["mode_profile"]["stage_panel"]["roles"] == [
        "draft-1", "draft-2", "chair"]
    # Convergence's engine member role is generator; the chair is a stage-panel
    # role, not the execution-plan role. The two surfaces must stay distinct.
    assert convergence["mode_profile"]["execution_plan"]["roles"] == ["generator"]
    assert convergence["layers"]["swarm_topology"]["critique_pair_count"] == 6
    assert convergence["layers"]["agent_interaction_protocol"]["phases"] == [
        "INGESTION", "GENERATE", "CRITIQUE", "REVISE", "VERIFY",
        "CONVERGENCE", "FINAL_OUTPUT"]

    # Same topology name, different agents: the pair count is not the profile.
    assert sidekick["layers"]["swarm_topology"]["name"] == "mesh"
    assert convergence["layers"]["swarm_topology"]["name"] == "mesh"
    assert (sidekick["task_breakdown"]["size"]["counts"]["mode_panel_tasks"]
            != convergence["task_breakdown"]["size"]["counts"]["mode_panel_tasks"])
    assert "verify" in sidekick["repetition"]["repeated_concepts"]
    assert "verify" in convergence["repetition"]["repeated_concepts"]
    assert sidekick["repetition"]["rule"]
    assert sidekick["layers"]["agent_interaction_protocol"][
        "repeated_at_swarm_level"] is True


def test_task_breakdown_records_layers_roles_outputs_depth_breadth_and_calls():
    mapping = workflow_mapping.build(
        "Create an image: explore visual directions and write the brief.",
        _understanding(), {}, mode="swarm_phased",
        config={"modes": {"swarm_phased": {"pattern": "auto"}}})
    breakdown = mapping["task_breakdown"]
    size = breakdown["size"]
    assert size["depth"]["workflow_stages"] == 4
    assert size["depth"]["dependency_depth"] == 4
    assert size["depth"]["abstraction_levels"] == 6
    assert size["breadth"]["max_parallel_members"] == 3
    assert size["counts"]["workflow_stages"] == 4
    assert size["counts"]["workflow_tasks"] == 6
    assert size["counts"]["workflow_calls"]["expected"] == 6
    # brief_check's one retry re-runs brief + brief_check + render (3 calls).
    assert size["counts"]["workflow_calls"]["max"] == 9
    assert size["counts"]["mode_panel_tasks"] >= 1

    for stage in breakdown["stages"]:
        assert stage["assigned"]["mode_role"]
        assert stage["expected_output"]
        assert stage["role_in_workflow"]
        assert stage["calls"]["expected"] >= 1
    for task in breakdown["tasks"]:
        assert task["id"] and task["stage"] and task["role"]
        assert task["role_in_workflow"]
        assert task["expected_output"]
        assert task["layer"] in ("subagent", "advisory")
        assert task["assigned_to"]["layer"] in ("subagent", "agent")
        assert task["calls"] == 1
    assert all(task["layer"] == "subagent" for task in breakdown["tasks"])
    assert mapping["layers"]["subagent"]["execution_layer"] == "pattern_runner_subagent"


def test_phased_nested_agent_mode_is_an_explicit_layer_not_a_second_mapping():
    mapping = workflow_mapping.build(
        "Review this draft: critique the claims.", _understanding(), {},
        mode="swarm_phased",
        config={"modes": {"swarm_phased": {
            "pattern": "review_a_draft", "agent_kind": "research_pass",
            "agent_mode": "swarm_solo"}}})
    nested = mapping["layers"]["subagent"]["nested_execution"]
    assert nested["agent_kind"] == "research_pass"
    assert nested["nested_agent_mode"] == "swarm_solo"
    assert "does not replace the outer steps" in nested["note"]
    assert mapping["layers"]["agent"]["nested_agent_mode"] == "swarm_solo"
    assert mapping["layers"]["ac_mode_configuration"]["phased"][
        "pattern_applied"] is True


def test_task_breakdown_distinguishes_advisory_pattern_from_applied_pattern():
    phased = workflow_mapping.build(
        "Review this draft: critique the claims.", _understanding(), {},
        mode="swarm_phased",
        config={"modes": {"swarm_phased": {"pattern": "review_a_draft"}}})
    sidekick = workflow_mapping.build(
        "Review this draft: critique the claims.", _understanding(), {},
        mode="swarm_sidekick",
        config={"modes": {"swarm_sidekick": {"pattern": "review_a_draft"}}})
    assert all(task["executed"] is True
               for task in phased["task_breakdown"]["tasks"])
    assert all(task["executed"] is False
               for task in sidekick["task_breakdown"]["tasks"])
    assert all(task["layer"] == "advisory"
               for task in sidekick["task_breakdown"]["tasks"])
    assert phased["layers"]["subagent"]["pattern_roles"]
    assert sidekick["layers"]["subagent"]["pattern_roles"] == []
    assert sidekick["layers"]["subagent"]["pattern_applied_to_mode"] is False


def test_task_plan_carries_the_mapping_and_initial_reconciliation():
    route = {"product": "research", "domain": "culture", "intent": "comparison",
             "sources": ["web"], "stages": [
                 {"id": "explore", "label": "Explore", "mode": "work_apart"},
                 {"id": "judge", "label": "Judge", "mode": "outside_check"}]}
    understanding = _understanding()
    plan = task_plan.build(
        "Create an image: explore visual directions and write the brief.",
        route, understanding, "swarm_phased",
        config={"modes": {"swarm_phased": {"pattern": "auto",
                                            "topology": "mesh"}}},
        session={"topology": "debate"})
    assert plan["workflow_mapping"]["workflow"]["effective_pattern"] == "create_an_image"
    assert plan["workflow_mapping"]["axes"]["topology"]["name"] == "debate"
    assert plan["assignment"] == plan["workflow_mapping"]["assignment"]
    assert plan["understanding_reconciliation"]["phase"] == "initial"
