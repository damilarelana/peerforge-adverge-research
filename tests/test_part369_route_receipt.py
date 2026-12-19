"""The receipt names the provider that answered (Part 369).

Before this Part the only record of which provider served a member was the event stream,
so a run where every member was served by a substitute read exactly like a run where
nothing had failed.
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

from adverge.runner.engine import _route_summary  # noqa: E402


def test_a_served_turn_is_named():
    rows = [{"member": "deepseek-pro", "phase": "generate",
             "provider": "deepseek", "mapped": "deepseek", "ok": True}]
    summary = _route_summary(rows)
    assert summary["answered_by"] == {"deepseek-pro": "deepseek"}
    assert summary["substituted"] == []
    assert summary["spawns"] == 1


def test_a_substitute_is_named_and_flagged():
    rows = [{"member": "deepseek-pro", "phase": "generate",
             "provider": "openrouter", "mapped": "deepseek", "ok": True}]
    summary = _route_summary(rows)
    assert summary["answered_by"] == {"deepseek-pro": "openrouter"}
    assert summary["substituted"] == ["deepseek-pro"]


def test_a_member_that_never_ran_is_listed_apart():
    rows = [{"member": "deepseek-flash", "phase": "generate",
             "provider": "", "mapped": "", "ok": False}]
    summary = _route_summary(rows)
    assert summary["answered_by"] == {}
    assert summary["unserved"] == ["deepseek-flash"]


def test_every_phase_of_a_member_keeps_the_last_answering_provider():
    rows = [
        {"member": "deepseek-pro", "phase": "generate",
         "provider": "deepseek", "mapped": "deepseek", "ok": True},
        {"member": "deepseek-pro", "phase": "critique",
         "provider": "openrouter", "mapped": "deepseek", "ok": True},
    ]
    summary = _route_summary(rows)
    assert summary["answered_by"]["deepseek-pro"] == "openrouter"
    assert summary["substituted"] == ["deepseek-pro"]
    assert summary["spawns"] == 2


def test_an_empty_run_reports_zero_spawns():
    summary = _route_summary([])
    assert summary == {"spawns": 0, "answered_by": {}, "substituted": [],
                       "unserved": []}
