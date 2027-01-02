import json
from pathlib import Path

from adverge.config import bootstrap


def _packaged():
    return {
        "retrieval": {
            "profile": "general",
            "profiles": {
                "general": {"weights": {"relevance": 1.0}},
                "medical": {"weights": {"relevance": 1.0}},
            },
            "breadth": {
                "deepseek_search": {
                    "enabled": True,
                    "api_key_env": "DEEPSEEK_API_KEY",
                    "endpoint": "https://api.deepseek.com/v1/tools/search",
                    "max_results": 10,
                },
                "deepseek_fetch": {
                    "enabled": True,
                    "api_key_env": "DEEPSEEK_API_KEY",
                    "endpoint": "https://api.deepseek.com/v1/tools/fetch",
                },
            },
            "query_understanding": {"enabled": True, "use_workflow_model": True},
            "precision": {"wikipedia": {"enabled": True, "max_results": 5}},
            "eval": {"eval_set_path": "assets/eval/research_eval_set.jsonl"},
            "synthesis": {"enabled": True},
        },
        "paper_guidance": {"enabled": True},
        "task_kind": {"preflight": "advisory"},
        "heterogeneous_reviewer": {"enabled": True},
    }


def _legacy_state():
    return {
        "agent_matrix": {"enabled": False, "revision": 2,
                         "cells": {"omp": {"enabled": True}}},
        "retrieval": {
            "profile": "medical",
            "profiles": {"medical": {"weights": {"relevance": 1.0}}},
            "breadth": {
                "deepseek_search": {"enabled": False, "api_key_env": "DEEPSEEK_API_KEY",
                                    "endpoint": None, "max_results": 10},
                "deepseek_fetch": {"enabled": False, "api_key_env": "DEEPSEEK_API_KEY",
                                   "endpoint": None},
            },
            "precision": {"openalex": {"enabled": True, "max_results": 99}},
            "eval": {"eval_set_path": "design/spec/audits/research_eval_set.jsonl"},
        },
        "heterogeneous_reviewer": {"enabled": False},
    }


def test_a_legacy_seed_gets_new_packaged_defaults_without_losing_edits(tmp_path):
    state_path = tmp_path / "config.json"
    state_path.write_text(json.dumps(_legacy_state(), indent=2) + "\n", encoding="utf-8")
    result = bootstrap.ensure_seed(state_path, _packaged_json(tmp_path))
    assert result["changed"] is True
    assert result["error"] == ""
    assert Path(result["backup"]).is_file()
    upgraded = json.loads(state_path.read_text(encoding="utf-8"))
    # New blocks arrive.
    assert upgraded["retrieval"]["query_understanding"]["use_workflow_model"] is True
    assert upgraded["paper_guidance"]["enabled"] is True
    assert upgraded["task_kind"]["preflight"] == "advisory"
    assert upgraded["retrieval"]["precision"]["wikipedia"]["enabled"] is True
    # Legacy template values are repaired.
    assert upgraded["retrieval"]["profile"] == "general"
    assert upgraded["retrieval"]["breadth"]["deepseek_search"]["enabled"] is True
    assert upgraded["retrieval"]["breadth"]["deepseek_search"]["endpoint"] == (
        "https://api.deepseek.com/v1/tools/search")
    assert upgraded["retrieval"]["eval"]["eval_set_path"] == (
        "assets/eval/research_eval_set.jsonl")
    # Operator edits are preserved.
    assert upgraded["agent_matrix"]["enabled"] is False
    assert upgraded["agent_matrix"]["revision"] == 2
    assert upgraded["retrieval"]["precision"]["openalex"]["max_results"] == 99
    # Second run is a no-op.
    again = bootstrap.ensure_seed(state_path, _packaged_json(tmp_path))
    assert again["changed"] is False


def test_operator_disabled_deepseek_and_explicit_profile_are_preserved(tmp_path):
    state = _legacy_state()
    state["retrieval"]["profiles"]["general"] = {"weights": {"relevance": 1.0}}
    state["retrieval"]["profile"] = "medical"
    state["retrieval"]["breadth"]["deepseek_search"]["endpoint"] = (
        "https://example.invalid/custom-search")
    state_path = tmp_path / "config.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    bootstrap.ensure_seed(state_path, _packaged_json(tmp_path))
    upgraded = json.loads(state_path.read_text(encoding="utf-8"))
    assert upgraded["retrieval"]["profile"] == "medical"
    assert upgraded["retrieval"]["breadth"]["deepseek_search"]["enabled"] is False
    assert upgraded["retrieval"]["breadth"]["deepseek_search"]["endpoint"] == (
        "https://example.invalid/custom-search")


def test_seeded_config_with_query_understanding_repairs_legacy_deepseek_fetch(tmp_path):
    state = _legacy_state()
    state["retrieval"]["query_understanding"] = {"enabled": True}
    state_path = tmp_path / "config.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    bootstrap.ensure_seed(state_path, _packaged_json(tmp_path))
    upgraded = json.loads(state_path.read_text(encoding="utf-8"))
    fetch = upgraded["retrieval"]["breadth"]["deepseek_fetch"]
    assert fetch["enabled"] is True
    assert fetch["endpoint"] == "https://api.deepseek.com/v1/tools/fetch"


def test_an_authoritative_matrix_with_no_assigned_cell_is_repaired(tmp_path):
    state = _legacy_state()
    state["agent_matrix"] = {
        "enabled": True,
        "revision": 4,
        "cells": {"omp": {"enabled": True, "llm": ""},
                  "pi": {"enabled": True, "llm": ""}},
        "workflows": {},
    }
    state_path = tmp_path / "config.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    bootstrap.ensure_seed(state_path, _packaged_json(tmp_path))
    upgraded = json.loads(state_path.read_text(encoding="utf-8"))
    assert upgraded["agent_matrix"]["enabled"] is False
    assert upgraded["agent_matrix"]["revision"] == 4


def test_invalid_state_config_is_not_overwritten(tmp_path):
    state_path = tmp_path / "config.json"
    state_path.write_text("{not json", encoding="utf-8")
    result = bootstrap.ensure_seed(state_path, _packaged_json(tmp_path))
    assert result["changed"] is False
    assert "not valid JSON" in result["error"]
    assert state_path.read_text(encoding="utf-8") == "{not json"


def test_missing_state_config_is_seeded_from_packaged_default(tmp_path):
    state_path = tmp_path / "config.json"
    result = bootstrap.ensure_seed(state_path, _packaged_json(tmp_path))
    assert result["created"] is True
    assert json.loads(state_path.read_text(encoding="utf-8"))["task_kind"]["preflight"] == "advisory"


def test_launcher_migrates_seed_and_postinst_restarts_active_service():
    root = Path(__file__).resolve().parents[1]
    wrapper = (root / "packaging/deb/peerforge").read_text(encoding="utf-8")
    postinst = (root / "packaging/deb/postinst").read_text(encoding="utf-8")
    assert "adverge.config.bootstrap" in wrapper
    assert "systemctl is-active --quiet peerforge-adverge-research.service" in postinst
    assert "systemctl restart peerforge-adverge-research.service" in postinst


def _packaged_json(tmp_path):
    path = tmp_path / "packaged-config.json"
    if not path.exists():
        path.write_text(json.dumps(_packaged(), indent=2), encoding="utf-8")
    return path
