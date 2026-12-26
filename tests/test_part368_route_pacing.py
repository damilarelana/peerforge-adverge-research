"""Pacing a member's provider (Part 368).

The roster starts members together; a provider that states 20 tokens/second cannot serve
that burst, and being asked too fast is a different failure from being down. `spawn_member`
is the only place a harness process is created, so it is the one place pacing belongs.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace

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

from adverge.budget.pacing import Budget, ProviderWindow, TokenBucket  # noqa: E402
from adverge.runner import engine  # noqa: E402


def test_an_unconfigured_provider_is_not_paced():
    bucket = TokenBucket(0)
    assert bucket.unlimited
    started = time.monotonic()
    for _ in range(100):
        bucket.take(50)
    assert time.monotonic() - started < 0.1


def test_a_stated_rate_is_honoured():
    bucket = TokenBucket(rate_per_second=200, burst=200)
    bucket.take(200)
    started = time.monotonic()
    bucket.take(100)
    assert 0.3 <= time.monotonic() - started <= 1.0


def test_a_wait_past_the_deadline_is_refused():
    bucket = TokenBucket(rate_per_second=1, burst=1)
    bucket.take(1)
    assert bucket.take(10, timeout=0.5) is False


def test_the_window_halves_on_a_429_and_never_closes():
    window = ProviderWindow(ceiling=8)
    window.on_rate_limit()
    assert window.limit == 4
    for _ in range(10):
        window.on_rate_limit()
    assert window.limit == 1
    window.on_success()
    assert window.limit == 2


def test_the_budget_reports_what_it_waited_for():
    budget = Budget()
    with budget.slot("deepseek-pro", tokens=1):
        pass
    budget.note_rate_limit("deepseek-pro")
    report = budget.report()["deepseek-pro"]
    assert report["rate_limited"] == 1


def test_spawn_member_holds_the_provider_slot(monkeypatch):
    used = []

    class SpySlot:
        def __init__(self, name, tokens):
            used.append((name, tokens))

        def __enter__(self):
            return True

        def __exit__(self, *exc):
            return False

    class SpyBudget:
        def __init__(self):
            self.success = 0

        def slot(self, name, tokens=1.0):
            return SpySlot(name, tokens)

        def note_success(self, name):
            self.success += 1

    budget = SpyBudget()
    monkeypatch.setattr(engine, "_BUDGET", budget)
    monkeypatch.setattr(engine, "env_for_spawn", lambda base, invocation: {})

    from adverge.subsystems import process_guard
    monkeypatch.setattr(process_guard, "spawn_with_process_guard",
                        lambda *a, **k: SimpleNamespace(returncode=0))

    spec = SimpleNamespace(harness="deepseek-pro")
    invocation = SimpleNamespace(argv=["true"], timeout_s=5, allow_env_keys=set())
    result = engine.spawn_member(spec, invocation, "prompt", Path("/tmp"))

    assert result.returncode == 0
    assert used == [("deepseek-pro", 1.0)]
    assert budget.success == 1
