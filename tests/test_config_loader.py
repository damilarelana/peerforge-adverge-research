"""CHK-137..138: config loader cache (PART 281 §281.13)."""

from __future__ import annotations

import json

import pytest

from adverge.config.loader import clear_config_cache, load_global_config


@pytest.fixture(autouse=True)
def _clean_cache():
    clear_config_cache()
    try:
        yield
    finally:
        clear_config_cache()


def test_chk137_second_call_cached(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"mode": "swarm_convergence"}))
    first = load_global_config(str(cfg))
    cfg.write_text(json.dumps({"mode": "changed"}))
    assert load_global_config(str(cfg)) == first == {"mode": "swarm_convergence"}


def test_chk138_force_reload(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"mode": "swarm_convergence"}))
    load_global_config(str(cfg))
    cfg.write_text(json.dumps({"mode": "changed"}))
    assert load_global_config(str(cfg), force_reload=True) == {"mode": "changed"}


def test_modes_are_canonicalised_on_read(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({
        "mode": "FULL_AC",
        "modes": {"No AC": 1, "swarm-solo": 2, "main sidekick": 3},
    }))
    config = load_global_config(str(cfg))
    assert config["mode"] == "swarm_convergence"
    assert config["modes"] == {"swarm_solo": 2, "swarm_sidekick": 3}
