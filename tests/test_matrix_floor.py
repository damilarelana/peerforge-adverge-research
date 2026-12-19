"""The floor check: a membership that cannot satisfy its mode's minimum.

`assert_effective_quorum` already refuses at dispatch. This check exists so the same
refusal happens at the edit, with both numbers named, instead of after work has started.
"""
from __future__ import annotations

import json

import pytest

from adverge.matrix import floor
from adverge.matrix.cells import MEMBER_ACTIVE, MEMBER_INACTIVE


def _config(members: dict) -> dict:
    cells = {h: {"llm": "llm-a", "enabled": True, "notes": "", "updated_at": 0.0}
             for h in members}
    return {"agent_matrix": {"enabled": True, "revision": 1, "cells": cells,
                             "workflows": {"default": {"members": members}}}}


def test_t_fl_01_an_unconfigured_matrix_uses_the_whole_roster():
    result = floor.check({}, "swarm_relay")
    assert result["ok"] is True
    assert result["matrix_mode"] == "legacy"
    assert result["eligible"] == 7, "the roster is the seven approved harnesses"


def test_t_fl_02_a_membership_below_the_floor_is_refused_with_both_numbers():
    result = floor.check(_config({"opencode": MEMBER_ACTIVE, "pi": MEMBER_ACTIVE}),
                        "swarm_relay")
    assert result["ok"] is False
    assert result["floor"] == 3 and result["eligible"] == 2
    assert "min_agents 3 exceeds the 2" in result["reason"]
    assert "default" in result["reason"]


def test_t_fl_03_a_membership_at_the_floor_passes():
    result = floor.check(_config({"opencode": MEMBER_ACTIVE, "pi": MEMBER_ACTIVE,
                                 "omp": MEMBER_ACTIVE}), "swarm_relay")
    assert result["ok"] is True and result["eligible"] == 3


def test_t_fl_04_inactive_members_do_not_count():
    result = floor.check(_config({"opencode": MEMBER_ACTIVE, "pi": MEMBER_ACTIVE,
                                 "omp": MEMBER_INACTIVE}), "swarm_relay")
    assert result["eligible"] == 2 and result["ok"] is False


def test_t_fl_05_the_numbers_come_from_the_phase_plan():
    assert floor.floor_for_mode("swarm_relay") == 3
    assert floor.floor_for_mode("swarm_convergence") == 2
    assert floor.floor_for_mode("swarm_solo") == 1
    with pytest.raises(KeyError) as exc:
        floor.floor_for_mode("nope")
    assert "unknown mode" in str(exc.value)


def test_t_fl_06_refusal_is_none_when_the_edit_is_safe():
    assert floor.refusal({}, "swarm_relay") is None
    assert "exceeds" in floor.refusal(_config({"opencode": MEMBER_ACTIVE}), "swarm_relay")


def test_t_fl_07_the_cli_reports_and_exits_nonzero(capsys, monkeypatch, tmp_path):
    from peerforge import cli
    from adverge.matrix import cells as cells_mod

    cfg = _config({"opencode": MEMBER_ACTIVE})
    monkeypatch.setattr(cells_mod.MatrixState, "load",
                        classmethod(lambda cls, path=None, clock=None: cls.from_config(cfg)))
    assert cli.main(["matrix", "floor", "--mode", "swarm_relay", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False and payload["eligible"] == 1
    assert cli.main(["matrix", "floor", "--mode", "swarm_solo", "--json"]) == 0
