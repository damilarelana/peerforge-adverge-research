"""The run lifecycle has one vocabulary, and unknown is not terminal."""
from __future__ import annotations

import json

from adverge import run_contract as contract


def test_every_state_carries_the_facts_a_surface_needs():
    for name, row in contract.STATES.items():
        assert set(row) == {"label", "terminal", "active", "cancellable",
                            "retryable", "successful"}, name
        assert not (row["terminal"] and row["active"]), name
        assert not (row["terminal"] and row["cancellable"]), name


def test_the_legacy_spellings_map_without_losing_the_observed_word():
    for observed, expected in (
            ("winner_selected", "completed"),
            ("no_improvement", "completed"),
            ("no_lift", "completed"),
            ("halted", "interrupted"),
            ("error", "failed"),
            ("stopped", "cancelled"),
            ("submitted", "queued")):
        row = contract.classify(observed)
        assert row["state"] == expected
        assert row["observed"] == observed


def test_an_unknown_status_is_not_reported_as_terminal():
    row = contract.classify("something_new")
    assert row["state"] == "unknown"
    assert row["terminal"] is False
    assert row["cancellable"] is False


def test_terminal_states_never_move_back_to_a_live_state():
    assert contract.transition_allowed("running", "completed")
    assert contract.transition_allowed("queued", "cancelled")
    assert not contract.transition_allowed("completed", "running")
    assert not contract.transition_allowed("cancelled", "running")
    assert not contract.transition_allowed("unknown", "completed")


def test_the_contract_is_one_stable_document():
    document = contract.contract()
    assert document["schema"] == "peerforge-run-contract/1"
    assert document["terminal"] == sorted(contract.TERMINAL)
    assert document["active"] == sorted(contract.ACTIVE)
    assert document["cancellable"] == sorted(contract.CANCELLABLE)
    assert "run" not in document["rule"]


def test_the_cli_prints_the_contract_or_one_classification(capsys):
    assert contract.main([]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == contract.SCHEMA
    assert contract.main(["--classify", "winner_selected"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "completed"


def test_the_console_exposes_the_contract_and_its_route():
    from gui.backend import main as service
    status, body = service.h_run_contract(None)
    assert status == 200
    assert body["payload"]["schema"] == contract.SCHEMA
    paths = {(row["method"], row["path"]) for row in service.ROUTES.values()}
    assert ("GET", "/api/v3/run-contract") in paths
