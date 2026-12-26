"""Part 367 — the route a failover actually spawns on.

The failover branch existed and could not work: `bind_route` rewrote the member's
llm, and the re-spawn resolved the harness mapping again, so the "new" route was the
provider that had just failed. These tests pin the four facts that make the branch
real, plus the two defects found beside it — a `vendor/model` route that never
resolved, and a timeout that was reported as a signal crash.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.agents import registry as reg  # noqa: E402
from adverge.routing import provider_store  # noqa: E402
from adverge.membership.hook import _split_route  # noqa: E402
from adverge.runner import engine  # noqa: E402


class _Member:
    def __init__(self, harness: str, llm: str):
        self.harness = harness
        self.llm = llm


@pytest.fixture
def records(monkeypatch):
    """The provider seam, faked: two records, no disk."""
    table = {
        "deepseek": {"id": "deepseek", "model": "deepseek-v4-flash",
                     "base_url": "https://api.deepseek.com/v1",
                     "api_key_env": "DEEPSEEK_API_KEY"},
        "openrouter": {"id": "openrouter", "model": "free-model",
                       "base_url": "https://openrouter.ai/api/v1",
                       "api_key_env": "OPENROUTER_API_KEY"},
    }
    monkeypatch.setattr(provider_store, "record",
                        lambda rid, root=None: dict(table.get(str(rid), {})) or None)
    return table


@pytest.fixture
def mapping(monkeypatch):
    """The operator's harness route: opencode is mapped onto deepseek."""
    monkeypatch.setattr(provider_store, "load_mappings",
                        lambda **kw: {"opencode": {"provider_id": "deepseek",
                                                   "model_id": "deepseek-v4-flash",
                                                   "enabled": True}})


def test_a_named_llm_resolves_from_the_record_store_first(records):
    found = reg.provider_for_llm({}, "openrouter")
    assert found["model"] == "free-model"


def test_the_harness_mapping_still_wins_on_the_normal_path(mapping, records):
    """Regression guard: the routing feature the console writes must keep working."""
    found = reg.provider_for_harness({}, "opencode", "openrouter")
    assert found["id"] == "deepseek", "the operator's binding was overridden"


def test_a_failover_respawn_ignores_the_mapping_that_names_the_failed_provider(
        mapping, records):
    member = _Member("opencode", "openrouter")  # bind_route just rewrote this
    found = engine.record_for_cell({}, member, honour_mapping=False)
    assert found["id"] == "openrouter", "the re-spawn re-targeted the failed provider"


def test_a_failover_target_with_no_record_is_not_spawned_on_the_default():
    invocation = engine.invocation_for_cell(
        spec=_Spec(), record={}, llm_id="ghost", honour_mapping=False)
    assert invocation is None, "an unresolved target would run the provider that failed"


def test_a_normal_cell_with_no_record_still_gets_the_config_default():
    invocation = engine.invocation_for_cell(
        spec=_Spec(), record={}, llm_id="ghost", honour_mapping=True)
    assert invocation is not None and invocation.env["PEERFORGE_HARNESS"] == "opencode"


def _Spec():
    from adverge.agents.registry import AgentSpec
    return AgentSpec(id="opencode", harness="opencode", command="true",
                     api_backend="deepseek-v4-flash",
                     api_base="https://api.deepseek.com/v1",
                     api_key_env="DEEPSEEK_API_KEY", timeout_s=5)


@pytest.mark.parametrize("route,expected", [
    ("openrouter", ("openrouter", "")),
    ("openrouter/free-model", ("openrouter", "free-model")),
    (" openrouter / free-model ", ("openrouter", "free-model")),
    ("", ("", "")),
])
def test_a_vendor_model_route_names_the_vendor_and_the_model(route, expected):
    assert _split_route(route) == expected


def test_a_timeout_is_reported_as_the_spawners_own_code(tmp_path):
    from adverge.subsystems.process_guard import spawn_with_process_guard
    result = spawn_with_process_guard([sys.executable, "-c", "import time; time.sleep(5)"],
                                      cwd=str(tmp_path), timeout=0.4)
    assert result.timed_out is True
    assert result.returncode == 124, (
        "a negative code is read as h_signal_crash, which substitutes the executable")
