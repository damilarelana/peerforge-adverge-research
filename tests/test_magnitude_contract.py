"""The fifth local engine is Magnitude, and its tuned-model contract is pinned.

The endpoint and the tuned Qwen4 35B-A3B IQ2_S model were measured live on
2026-12-14; the doc records the model id, the context and the local-llm arbiter
rules. This test keeps the code rows and the doc from drifting apart.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

from adverge.paths import app_root
from adverge.routing import local_discovery, provider_catalog

ROOT = app_root()


def _selector():
    path = ROOT / "scripts" / "local_engine_selection.py"
    spec = importlib.util.spec_from_file_location("local_engine_selection_magnitude", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_catalog_row_names_the_openai_base_and_no_key():
    row = provider_catalog.catalog_entry("magnitude")
    assert row["base_url"] == "http://127.0.0.1:10100/inference/v1"
    assert row["protocol"] == "openai-chat"
    assert row["api_key_env"] == ""
    assert row["key_required"] is False
    assert row["local"] is True


def test_the_selector_row_is_the_prefix_below_v1():
    engines = {row["engine"]: row for row in _selector().ENGINES}
    assert engines["magnitude"]["base_url"] == "http://127.0.0.1:10100/inference"
    assert engines["magnitude"]["kind"] == "openai"
    assert engines["magnitude"]["env"] == "MAGNITUDE_BASE_URL"


def test_the_discovery_probe_appends_v1_models():
    targets = {row["engine"]: row for row in local_discovery.ENGINE_TARGETS}
    assert targets["magnitude"]["base_url"] == "http://127.0.0.1:10100/inference"
    assert targets["magnitude"]["model_paths"] == ("/v1/models",)


TUNED_MODEL = ("hf:ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF/"
               "Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf")


def test_the_policy_row_names_the_tuned_model():
    import json
    data = json.loads((ROOT / "config" / "local_model_policy.json").read_text(encoding="utf-8"))
    row = data["providers"]["magnitude"]
    assert row["base_url"] == "http://127.0.0.1:10100/inference/v1"
    assert row["models"] == [TUNED_MODEL]
    assert row["context_window"] == 262144
    assert row["exclusive"] is True and row["fallback"] is False


def test_the_contract_doc_names_the_tuned_model_and_the_arbiter():
    text = (ROOT / "docs" / "MAGNITUDE_LOCAL_API.md").read_text(encoding="utf-8")
    assert TUNED_MODEL in text
    assert "262,144" in text and "128,000" in text
    assert "local-llm" in text
    assert "model_does_not_fit" in text
