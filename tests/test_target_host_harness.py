#!/usr/bin/env python3
"""Tests for the target-host harness and the AgentX live probe (no network)."""

from __future__ import annotations

import importlib.util
import sys

from adverge.paths import app_root, checkout_root


def _load(rel: str, name: str):
    # `scripts/` and `docs/` are application-level; `.github/` is checkout-level.
    path = (app_root() / rel).resolve()
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_hardware_probe_shape():
    module = _load("scripts/hardware_probe.py", "hardware_probe_t")
    data = module.probe()
    assert set(data) == {"cpu_count", "memory_gb", "gpu", "envelope"}
    assert isinstance(data["gpu"], dict)
    assert data["envelope"]["gpu"].startswith("RTX 2070")


def test_agentx_probe_unconfigured(monkeypatch):
    monkeypatch.delenv("AGENTX_API_URL", raising=False)
    module = _load("scripts/agentx_live_probe.py", "agentx_live_probe_t")
    data = module.probe({})
    assert data["configured"] is False
    assert data["available"] is False
    assert module.main() == 2


def test_target_host_assets_present():
    assert (app_root() / "scripts/target_host_probe.sh").is_file()
    assert (app_root() / "docs/TARGET_HOST_RUNBOOK.md").is_file()
    workflow = (checkout_root() / "ci/workflows/target-host.yml").read_text(encoding="utf-8")
    assert "self-hosted" in workflow and "rtx2070" in workflow
    assert "scripts/target_host_probe.sh" in workflow
