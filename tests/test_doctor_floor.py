"""The doctor says whether any mode's floor is unsatisfiable, before a run.

Run-time quorum already exists (`assert_effective_quorum`). This is the check that
happens while looking at the install, not while waiting for one.
"""
from __future__ import annotations

import pytest

from adverge.matrix import floor as floor_mod
from adverge.matrix.cells import MEMBER_ACTIVE, MatrixState


def _config(members: dict) -> dict:
    cells = {h: {"llm": "llm-a", "enabled": True, "notes": "", "updated_at": 0.0}
             for h in members}
    return {"agent_matrix": {"enabled": True, "revision": 1, "cells": cells,
                             "workflows": {"default": {"members": members}}}}


def test_t_doc_01_every_mode_is_reported_with_both_numbers(capsys, monkeypatch):
    from peerforge import cli

    monkeypatch.setattr(MatrixState, "load",
                        classmethod(lambda cls, path=None, clock=None: cls.from_config({})))
    code = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert "floor swarm_relay" in out and "floor swarm_solo" in out
    assert "floor 3" in out and "floor 1" in out
    assert code == 0, "an install that never configured the matrix cannot fail the floors"


def test_t_doc_02_a_starved_workflow_fails_the_doctor(capsys, monkeypatch):
    from peerforge import cli

    cfg = _config({"opencode": MEMBER_ACTIVE})
    monkeypatch.setattr(MatrixState, "load",
                        classmethod(lambda cls, path=None, clock=None: cls.from_config(cfg)))
    code = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert "FAIL floor swarm_relay" in out
    assert "min_agents 3 exceeds the 1" in out
    assert code == 1


def test_t_doc_03_the_floor_numbers_still_come_from_the_phase_plan():
    assert floor_mod.floor_for_mode("swarm_relay") == 3
    assert floor_mod.floor_for_mode("swarm_solo") == 1
