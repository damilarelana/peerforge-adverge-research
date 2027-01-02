"""PART 392: the enforced harness lease and the honest URL class."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from adverge.agents.registry import (
    AgentSpec, Invocation, RegistryError, invocation_for, load_registry)
from adverge.runner import engine
from scripts import gpu_lease


def test_the_registry_parses_a_closed_lease_declaration(tmp_path: Path):
    path = tmp_path / "agents.yaml"
    path.write_text(
        "agents:\n"
        "  - id: local\n    harness: local-h\n    command: /bin/true\n"
        "    gpu_lease: local\n"
        "  - id: strata\n    harness: strata-h\n    command: /bin/true\n"
        "    gpu_lease: heavy\n"
        "  - id: cloud\n    harness: cloud-h\n    command: /bin/true\n",
        encoding="utf-8")
    registry = load_registry(path=path)
    assert registry.require("local-h").gpu_lease == "local"
    assert registry.require("strata-h").gpu_lease == "heavy"
    assert registry.require("cloud-h").gpu_lease == ""
    assert registry.require("local-h").to_dict()["gpu_lease"] == "local"


def test_an_unknown_lease_mode_is_refused_at_load(tmp_path: Path):
    path = tmp_path / "agents.yaml"
    path.write_text(
        "agents:\n"
        "  - id: a\n    harness: h\n    command: /bin/true\n"
        "    gpu_lease: turbo\n",
        encoding="utf-8")
    with pytest.raises(RegistryError, match="gpu_lease"):
        load_registry(path=path)


def test_invocation_carries_the_declared_lease():
    spec = AgentSpec(id="a", harness="h", command="/bin/true", gpu_lease="heavy")
    invocation = invocation_for(spec)
    assert invocation.gpu_lease == "heavy"
    assert invocation.to_dict()["gpu_lease"] == "heavy"
    plain = invocation_for(AgentSpec(id="b", harness="h2", command="/bin/true"))
    assert plain.gpu_lease == ""


def test_a_local_api_base_leases_even_without_the_declaration():
    local = AgentSpec(id="a", harness="local-h", command="/bin/true",
                      api_base="http://127.0.0.1:11434/v1")
    assert invocation_for(local).gpu_lease == "local"
    cloud = AgentSpec(id="b", harness="cloud-h", command="/bin/true",
                      api_base="https://api.deepseek.com/v1")
    assert invocation_for(cloud).gpu_lease == ""
    explicit = AgentSpec(id="c", harness="strata-h", command="/bin/true",
                         api_base="http://127.0.0.1:11434/v1",
                         gpu_lease="heavy")
    assert invocation_for(explicit).gpu_lease == "heavy"


def _capture(monkeypatch):
    captured = {}

    def fake(argv, **kwargs):
        captured["argv"] = list(argv)
        captured["kwargs"] = dict(kwargs)
        return SimpleNamespace(returncode=0)

    import adverge.subsystems.process_guard as guard

    monkeypatch.setattr(guard, "spawn_with_process_guard", fake)
    return captured


def test_a_declared_heavy_harness_is_spawned_through_the_wrapper(
        monkeypatch, tmp_path: Path):
    captured = _capture(monkeypatch)
    spec = AgentSpec(id="a", harness="strata-h", command="/bin/true",
                     gpu_lease="heavy")
    invocation = Invocation(argv=["/bin/true"], env={}, allow_env_keys=(),
                            timeout_s=5, llm_id="", model="", gpu_lease="heavy")
    engine.spawn_member(spec, invocation, "prompt", Path(tmp_path),
                        timeout_s=5, base_env={})
    argv = captured["argv"]
    assert argv[0].endswith(("python", "python3")) or "python" in argv[0]
    assert argv[1].endswith("gpu_lease.py")
    assert argv[argv.index("--mode") + 1] == "heavy"
    assert argv[argv.index("--") + 1:] == ["/bin/true"]


def test_a_cloud_harness_is_spawned_without_a_wrapper(monkeypatch, tmp_path: Path):
    captured = _capture(monkeypatch)
    spec = AgentSpec(id="a", harness="cloud-h", command="/bin/true")
    invocation = Invocation(argv=["/bin/true"], env={}, allow_env_keys=(),
                            timeout_s=5, llm_id="", model="")
    engine.spawn_member(spec, invocation, "prompt", Path(tmp_path),
                        timeout_s=5, base_env={})
    assert captured["argv"] == ["/bin/true"]


def test_wrap_for_agent_accepts_a_registry_spec():
    spec = AgentSpec(id="a", harness="h", command="/bin/true", gpu_lease="local")
    wrapped, mode = gpu_lease.wrap_for_agent(spec, ["/bin/true"], timeout=5)
    assert mode == "local"
    assert wrapped[wrapped.index("--") + 1:] == ["/bin/true"]
