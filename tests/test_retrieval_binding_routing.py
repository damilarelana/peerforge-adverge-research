"""Binding-neutral retrieval routing: mode plan -> harness mapping -> provider."""
from __future__ import annotations

import json

import pytest

from adverge.retrieval import ac, request as request_mod, routing, stage_modes, synthesize
from adverge.routing import provider_store


@pytest.fixture()
def bound_state(monkeypatch, tmp_path):
    state = tmp_path / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "provider_records.json").write_text(json.dumps({"providers": [
        {"id": "acme-a", "provider": "openrouter", "display_name": "Acme A",
         "base_url": "https://a.example.test/v1", "api_protocol": "openai-chat",
         "api_key_env": "ACME_A_KEY", "key_required": False,
         "model": "model-a", "models": [{"id": "model-a"}]},
        {"id": "acme-b", "provider": "nvidia", "display_name": "Acme B",
         "base_url": "https://b.example.test/v1", "api_protocol": "openai-chat",
         "api_key_env": "ACME_B_KEY", "key_required": False,
         "model": "model-b", "models": [{"id": "model-b"}]},
    ]}))
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(state))
    # No DeepSeek key or record exists in this fixture.
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    return state


def _config():
    return {
        "modes": {
            "swarm_convergence": {
                "pool": ["opencode", "pi", "omp"],
                "min_agents": 3,
            },
            "swarm_solo": {"pool": ["opencode"], "min_agents": 1},
        },
        "retrieval": {"synthesis": {"enabled": True}},
    }


def _bind(**mappings):
    provider_store.save_mappings({
        harness: {"provider_id": provider_id, "model_id": model_id,
                  "enabled": enabled}
        for harness, (provider_id, model_id, enabled) in mappings.items()
    })


def test_panel_routes_follow_mode_plan_and_operator_mappings(bound_state):
    _bind(opencode=("acme-a", "model-a", True),
          pi=("acme-b", "model-b", True),
          omp=("acme-a", "model-a", True))
    routes, diversity = ac.resolve_panel(_config(), "swarm_convergence")
    assert [row["role"] for row in routes] == ["draft-1", "draft-2", "chair"]
    assert [row["harness"] for row in routes] == ["opencode", "pi", "omp"]
    assert [(row["provider_id"], row["model"]) for row in routes] == [
        ("acme-a", "model-a"), ("acme-b", "model-b"),
        ("acme-a", "model-a")]
    assert diversity == "model"
    assert all(row["record"] is not None for row in routes)


def test_solo_stage_route_is_mapped_harness_not_vendor_default(bound_state):
    _bind(opencode=("acme-a", "model-a", True))
    route = routing.resolve_stage_route("synthesis", "swarm_solo", _config())
    assert route["harness"] == "opencode"
    assert (route["provider_id"], route["model"], route["record"]["id"]) == (
        "acme-a", "model-a", "acme-a")
    record, provider_id, model = synthesize.route_for(
        _config(), mode="swarm_solo", role="writer")
    assert (provider_id, model) == ("acme-a", "model-a")
    assert record["id"] == "acme-a"


def test_policy_local_provider_records_use_the_openai_v1_surface(monkeypatch):
    rows = {row["id"]: row for row in provider_store.policy_records()}
    for name in ("ollama", "llamacpp", "vllm", "strata", "magnitude"):
        assert rows[name]["base_url"].endswith("/v1"), (name, rows[name]["base_url"])
    assert rows["strata"]["base_url"] == "http://127.0.0.1:8080/v1"
    assert rows["ollama"]["base_url"] == "http://127.0.0.1:11434/v1"


def test_unmapped_or_disabled_harness_reports_a_named_reason(bound_state):
    _bind(opencode=("acme-a", "model-a", False))
    route = routing.resolve_stage_route("synthesis", "swarm_solo", _config())
    assert route["record"] is None
    assert route["reason"] == "harness_disabled"
    routes = ac.resolve_panel(_config(), "swarm_convergence")
    assert routes == ([], "none")


def test_unmapped_harness_does_not_borrow_an_unrelated_provider_record(bound_state):
    # A provider record exists, but no harness mapping selects a harness.
    route = routing.resolve_stage_route("entailment_judge", "swarm_solo", _config())
    assert route["record"] is None
    assert route["reason"] in {"harness_unmapped", "no_bound_harness"}


def test_utility_registry_lists_formalise_and_autosim_and_validates_modes():
    assert {"entailment_judge", "formalise", "autosim"} <= set(ac.UTILITY_CALLS)
    assert stage_modes.normalize_utility_modes({
        "formalise": "swarm_convergence",
        "autosim": "swarm_solo",
    }) == {"formalise": "swarm_convergence", "autosim": "swarm_solo"}
    normalized = request_mod.normalize(
        ac_scope={"utility": True},
        utility_modes={"formalise": "swarm_convergence"})
    assert normalized["utility_modes"] == {"formalise": "swarm_convergence"}
    controls = [row["id"] for row in stage_modes.stage_catalog(
        "swarm_convergence", utility_enabled=True) if row["control"]]
    assert controls == ["synthesis", "entailment_judge"]


def test_formalise_default_composer_uses_the_operator_binding(bound_state, monkeypatch):
    from adverge import formalise
    from adverge.inference import chat

    _bind(opencode=("acme-a", "model-a", True))
    seen = {}

    def fake_complete(record, prompt, **kwargs):
        seen["record"] = record
        seen["kwargs"] = kwargs
        return {"text": "```lean\ntheorem t : (1:Nat)+1=2 := rfl\n```"}

    monkeypatch.setattr(chat, "complete", fake_complete)
    out = formalise.formalise(
        "1+1=2", checker=lambda code: {"ok": True, "status": "typechecked"},
        config=_config(), mode="swarm_solo")
    assert out["ok"] is True and out["status"] == "proposed_typechecked"
    assert seen["record"]["id"] == "acme-a"
    assert seen["kwargs"]["model"] == "model-a"


def test_formalise_without_a_binding_fails_closed(bound_state):
    from adverge import formalise

    out = formalise.formalise(
        "1+1=2", checker=lambda code: {"ok": True}, config=_config())
    assert out["status"] == "unavailable"
    assert "route_unavailable" in out["reason"]


def test_utility_off_judge_uses_the_solo_plan_binding(bound_state):
    _bind(opencode=("acme-a", "model-a", True),
          pi=("acme-b", "model-b", True))
    config = {
        "modes": {"swarm_solo": {"pool": ["pi"], "min_agents": 1}},
        "retrieval": {"synthesis": {"enabled": True}},
    }
    route = routing.resolve_stage_route(
        "entailment_judge", "swarm_solo", config, role="judge-1")
    assert route["harness"] == "pi"
    assert route["provider_id"] == "acme-b"
    assert route["model"] == "model-b"


def test_ask_composer_exposes_live_utility_stage_controls():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1]
              / "gui/frontend/ask-composer.js").read_text(encoding="utf-8")
    assert "var utilityStages = state.utilityCalls.filter" in source
    assert "function isUtilityStage(stage)" in source
    assert "utilityModes[stage.id]" in source


def test_matrix_seed_assigns_blank_cells_from_operator_mappings(
        bound_state, monkeypatch, tmp_path):
    import shutil
    from adverge.config.loader import clear_config_cache
    from adverge.matrix import cells as matrix_cells
    from gui.backend import membership_routes
    from pathlib import Path

    _bind(opencode=("acme-a", "model-a", True),
          pi=("acme-b", "model-b", True))
    source = Path(__file__).resolve().parents[1] / "adverge" / "config.json"
    target = tmp_path / "config.json"
    shutil.copyfile(source, target)
    monkeypatch.setenv("ADVERGE_CONFIG", str(target))
    monkeypatch.setattr(matrix_cells, "CONFIG_PATH", target)
    clear_config_cache()
    status, payload = membership_routes.h_matrix_seed({})
    assert status == 200
    data = payload["payload"]
    assert set(data["assigned"]) == {"opencode", "pi"}
    assert data["skipped"]["omp"] == "harness_unmapped"
    saved = json.loads(target.read_text(encoding="utf-8"))["agent_matrix"]["cells"]
    assert saved["opencode"]["llm"] == "acme-a"
    assert saved["pi"]["llm"] == "acme-b"


def test_autosim_inherit_follows_the_operator_pi_binding(bound_state):
    from adverge import autosim_client

    _bind(pi=("acme-b", "model-b", True))
    pin = autosim_client.agent_pin()
    resolved = autosim_client.resolve_agent(pin)
    assert resolved["ok"] is True
    assert resolved["agent"] == "pi:acme-b/model-b"
    assert resolved["source"] == "inherit"
