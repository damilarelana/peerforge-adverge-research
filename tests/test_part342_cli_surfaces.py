#!/usr/bin/env python3
"""PART 342 — the CLI and native surfaces, checked where they live.

Neither surface can be exercised the way the browser was, so the checks are on
the functions that decide what a person reads: the renderers, the pipe rule, the
empty states, and the facts the native window claims about a workspace.
"""
from __future__ import annotations

import json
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
NATIVE = ROOT / "development" / "code" / "native-gui"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(NATIVE))


@pytest.fixture()
def research_cli():
    from adverge.retrieval import cli

    return cli


@pytest.fixture()
def native_shell():
    import native_shell

    return native_shell


# ---------------------------------------------------------------- the pipe rule
def test_t342_01_json_when_piped_human_at_a_terminal(research_cli):
    class Pipe:
        def isatty(self):
            return False

    class Terminal:
        def isatty(self):
            return True

    args = type("A", (), {"json": False})()
    original = sys.stdout
    try:
        sys.stdout = Pipe()
        assert research_cli._as_json(args) is True
        sys.stdout = Terminal()
        assert research_cli._as_json(args) is False
    finally:
        sys.stdout = original


def test_t342_02_json_flag_wins_at_a_terminal(research_cli):
    class Terminal:
        def isatty(self):
            return True

    args = type("A", (), {"json": True})()
    original = sys.stdout
    try:
        sys.stdout = Terminal()
        assert research_cli._as_json(args) is True
    finally:
        sys.stdout = original


# ------------------------------------------------------------ the status block
def test_t342_03_status_is_a_block_a_person_reads(research_cli):
    text = research_cli.render_status({
        "phase": "halted", "session": "task-1", "round": 2,
        "refutation": "not_run", "budget_used_usd": 0.0,
        "magero_phase": "blind", "halted_reason": "budget",
    })
    assert text.splitlines()[0] == "research  task-1"
    for phrase in ("phase", "halted", "round", "refutation", "budget", "magero", "blind"):
        assert phrase in text, phrase
    assert "  2" in text  # round's value, aligned under the widest name
    assert "--json" in text


def test_t342_04_spend_says_not_measured_not_zero(research_cli):
    assert research_cli._spend({"budget_used_usd": 0.0}) == "not measured (no declared price)"
    assert research_cli._spend({"budget_used_usd": 1.5}) == "1.50 USD"
    assert research_cli._spend({"budget_used_usd": None}) == "not measured"


def test_t342_05_absent_status_still_reads(research_cli):
    text = research_cli.render_status({"phase": "absent", "session": None})
    assert "research  no session" in text
    assert "phase" in text and "absent" in text


# -------------------------------------------------------------- the list table
def test_t342_06_list_is_a_table_with_a_header_and_a_count(research_cli):
    text = research_cli.render_list({"tasks": [
        {"task_id": "a", "phase": "completed", "round": 3, "refutation": "done"},
        {"task_id": "bb", "phase": "halted", "round": 1, "refutation": "not_run"},
    ]})
    lines = text.splitlines()
    assert lines[0].split() == ["TASK", "PHASE", "ROUND", "REFUTATION"]
    assert lines[1].startswith("----")
    assert "a " in lines[2] and "completed" in lines[2]
    assert text.rstrip().endswith("2 sessions")


def test_t342_07_empty_list_says_what_to_do(research_cli):
    text = research_cli.render_list({"tasks": []})
    assert text.startswith("no research sessions")
    assert "peerforge research run --file" in text


# ------------------------------------------------------------- refs empty shelf
def test_t342_08_empty_shelf_is_not_silence(capsys, tmp_path, monkeypatch):
    from adverge.references import cli as refs_cli

    monkeypatch.chdir(tmp_path)
    (tmp_path / "shelf").mkdir()
    code = refs_cli.main(["--dir", str(tmp_path / "shelf"), "list"])
    out = capsys.readouterr().out
    assert code == 0
    assert "no sources on the shelf" in out
    assert "peerforge refs add" in out


# --------------------------------------------------------------- native facts
def test_t342_09_native_defaults_claim_nothing(native_shell):
    for fact in native_shell.STATUS_FACTS:
        assert "idle" not in fact, fact


def test_t342_10_native_facts_read_the_workspace(native_shell, tmp_path):
    tasks = tmp_path / "tasks" / "t-1"
    tasks.mkdir(parents=True)
    (tasks / "research_session.json").write_text(json.dumps({
        "phase": "halted", "refutation": "not_run", "budget_measured": False,
        "halted_reason": "budget"}), encoding="utf-8")
    facts = native_shell.live_facts(tmp_path)
    assert "run: halted" in facts
    assert "refutation: not_run" in facts
    assert "spend: not measured (no declared price)" in facts
    assert "sources: 0" in facts


def test_t342_11_native_plan_carries_the_facts(native_shell):
    contract = native_shell.read_contract()
    facts = ["run: completed", "sources: 0"]
    plan = native_shell.layout_plan(contract, facts)
    assert plan["status"] == facts
    assert len(plan["status"]) >= 3 or len(facts) == 2


def test_t342_12_native_without_a_session_says_so(native_shell, tmp_path):
    facts = native_shell.live_facts(tmp_path)
    assert "run: no session" in facts


def test_t342_13_native_shelf_count_is_read(native_shell, tmp_path):
    (tmp_path / "references").mkdir()
    (tmp_path / "references" / "index.json").write_text(json.dumps({
        "schema_version": 1,
        "items": {"a": {}, "b": {}, "c": {}}}), encoding="utf-8")
    facts = native_shell.live_facts(tmp_path)
    assert "sources: 3" in facts
