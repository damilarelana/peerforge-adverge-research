"""CHK-1069..CHK-1076 — PART 331: a declared usage format, and no guessing.

The build cannot know what a harness prints; the operator can say. These tests
cover the declaration (validated at load), the extraction (never raises), and
the wiring that turns an accounted record into `usage` on the run result.

Run: python3 -m pytest -q tests/test_part331_usage_extract.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from adverge.agents.registry import RegistryError, load_registry
from adverge.budget.extract import parse, validate_spec
from adverge.budget.usage import ACCOUNTED, UNACCOUNTED
from adverge.subsystems.cost_tracker import CostTracker

JSON_SPEC = {"format": "json",
             "tokens_in": "/usage/prompt_tokens",
             "tokens_out": "/usage/completion_tokens"}
REGEX_SPEC = {"format": "regex", "stream": "stderr",
              "pattern": r"in=(?P<tokens_in>\d+)\s+out=(?P<tokens_out>\d+)"}


# ── T-331-01..06 — extraction ──────────────────────────────────────────────


def test_t331_01_json_pointers_resolve():
    """CHK-1069. Two pointers, two counts, one accounted record."""
    record = parse('{"usage": {"prompt_tokens": 12, "completion_tokens": 34}}',
                   validate_spec(JSON_SPEC))
    assert record.state == ACCOUNTED
    assert (record.tokens_in, record.tokens_out) == (12, 34)
    assert record.source == "harness"


def test_t331_02_one_declared_pointer_is_enough():
    """CHK-1069. A block may declare only the count the command reports."""
    record = parse('{"usage": {"prompt_tokens": 7}}',
                   validate_spec({"format": "json", "tokens_in": "/usage/prompt_tokens"}))
    assert record.state == ACCOUNTED
    assert record.tokens_in == 7
    assert record.tokens_out == 0


def test_t331_03_unresolved_pointer_is_named_not_zeroed():
    """CHK-1069. A miss is a reason listing the pointer."""
    record = parse('{"usage": {"prompt_tokens": 7}}', validate_spec(JSON_SPEC))
    assert record.state == ACCOUNTED  # one pointer resolved
    assert "partial" in record.detail
    assert "/usage/completion_tokens" in record.extra["unresolved"]
    both_miss = parse('{"other": 1}', validate_spec(JSON_SPEC))
    assert both_miss.state == UNACCOUNTED
    assert "/usage/prompt_tokens" in both_miss.detail


def test_t331_04_json_must_actually_be_json():
    """CHK-1070. A draft that is not JSON is unaccounted, not a crash."""
    record = parse("# a markdown draft\n", validate_spec(JSON_SPEC))
    assert record.state == UNACCOUNTED
    assert "not JSON" in record.detail
    empty = parse("   ", validate_spec(JSON_SPEC))
    assert empty.state == UNACCOUNTED
    assert "empty" in empty.detail


def test_t331_05_json_pointer_can_index_an_array():
    """CHK-1070. RFC 6901's array step is supported."""
    spec = validate_spec({"format": "json", "tokens_in": "/events/0/tokens"})
    record = parse('{"events": [{"tokens": 9}]}', spec)
    assert (record.state, record.tokens_in) == (ACCOUNTED, 9)


def test_t331_06_regex_named_groups_and_a_miss():
    """CHK-1071. The declared pattern reads the stream; a miss is named."""
    spec = validate_spec(REGEX_SPEC)
    record = parse("done in=5 out=9\n", spec)
    assert (record.state, record.tokens_in, record.tokens_out) == (ACCOUNTED, 5, 9)
    miss = parse("nothing here", spec)
    assert miss.state == UNACCOUNTED
    assert "did not match" in miss.detail


# ── T-331-07..09 — the declaration is validated at load ────────────────────


def test_t331_07_bad_declarations_are_refused():
    """CHK-1072. Unknown keys, formats, streams and shapes are errors."""
    for bad in ({"format": "yaml"},
                {"format": "json"},
                {"format": "json", "tokens_in": "usage/tokens"},
                {"format": "json", "tokens_in": 3},
                {"format": "regex"},
                {"format": "regex", "pattern": "(?P<tokens_in>\\d+"},
                {"format": "regex", "pattern": "tokens=1"},
                {"format": "json", "tokens_in": "/a", "streem": "stdout"},
                {"format": "json", "tokens_in": "/a", "stream": "both"}):
        with pytest.raises(ValueError):
            validate_spec(bad)


def test_t331_08_registry_loads_a_valid_block():
    """CHK-1073. The block is normalised onto the spec and reported."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        row = ("agents:\n  - id: a1\n    harness: hermes\n    command: \"true\"\n"
               "    usage:\n      format: json\n      tokens_in: /usage/prompt_tokens\n")
        path = tmp_path / "agents.yaml"
        path.write_text(row, encoding="utf-8")
        registry = load_registry(None, path=path)
        spec = registry.require("hermes")
        assert spec.usage == {"format": "json", "stream": "stdout",
                              "tokens_in": "/usage/prompt_tokens"}
        assert spec.to_dict()["usage"]["format"] == "json"


def test_t331_09_registry_refuses_a_bad_block_and_names_the_entry():
    """CHK-1073. A typo in the block is a load error, not silent unaccounting."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "agents.yaml"
        path.write_text("agents:\n  - id: a1\n    harness: hermes\n    command: \"true\"\n"
                        "    usage:\n      format: json\n      tokens_in: usage/x\n",
                        encoding="utf-8")
        with pytest.raises(RegistryError) as caught:
            load_registry(None, path=path)
        assert "a1" in str(caught.value)
        assert "usage block" in str(caught.value)


# ── T-331-10..11 — the engine reads the declaration ────────────────────────

STUB_USAGE = """#!/bin/sh
prompt=$(cat)
case "$prompt" in
  *"PHASE: CRITIQUE"*) printf '%s' '{"text": "NO_OBJECTIONS\\nCHECKED: draft from harness for the rate limiter", "usage": {"prompt_tokens": 5, "completion_tokens": 6}}'; exit 0 ;;
esac
printf '%s' '{"text": "# draft", "usage": {"prompt_tokens": 11, "completion_tokens": 22}}'
"""

STUB_PLAIN = """#!/bin/sh
prompt=$(cat)
case "$prompt" in
  *"PHASE: CRITIQUE"*) echo "NO_OBJECTIONS"
     echo "CHECKED: # draft from $PEERFORGE_HARNESS for the rate limiter"; exit 0 ;;
esac
echo "# draft from $PEERFORGE_HARNESS for the rate limiter"
"""


def _run_with_stub(tmp: Path, stub_text: str, with_usage: bool):
    from adverge.runner.engine import plan_for, run_plan

    script = tmp / "stub.sh"
    script.write_text(stub_text, encoding="utf-8")
    script.chmod(0o755)
    usage_block = ("    usage:\n      format: json\n"
                   "      tokens_in: /usage/prompt_tokens\n"
                   "      tokens_out: /usage/completion_tokens\n") if with_usage else ""
    rows = []
    for index, harness in enumerate(("hermes", "pi", "opencode"), 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n%s"
                    % (index, harness, script, usage_block))
    (tmp / "agents.yaml").write_text("agents:\n" + "".join(rows), encoding="utf-8")
    cells = {h: {"llm": "llm-a", "enabled": True, "notes": "", "updated_at": 0.0}
             for h in ("hermes", "pi", "opencode")}
    cfg = {"agent_matrix": {"enabled": True, "revision": 1, "cells": cells, "workflows": {}},
           "agent_membership": {"enabled": True, "max_rounds": 1,
                                "verify_command": "sh -c 'exit 0'",
                                "loss_policy": {"on_degrade": "ask",
                                                "continue_when": "last_agent_standing",
                                                "quorum_floor_source": "mode_minimum",
                                                "quorum_floor": 2,
                                                "allow_last_agent_standing": True}},
           "routing_overrides": {"providers": []}}
    tracker = CostTracker("t331")
    result = run_plan("t331", "Write a short note.", config=cfg,
                      session_config={"mode": "swarm_convergence"}, plan=plan_for("swarm_convergence"),
                      root=tmp, cost_tracker=tracker)
    return result, tracker


def test_t331_10_engine_records_declared_usage():
    """CHK-1074. Six spawns (generate + critique) become six accounted records."""
    with tempfile.TemporaryDirectory() as tmp:
        result, tracker = _run_with_stub(Path(tmp), STUB_USAGE, with_usage=True)
    state = tracker.usage_state()
    assert state["state"] == ACCOUNTED
    assert state["records"] == 6
    assert state["accounted_records"] == 6
    assert state["sources"] == ["harness"]
    # generate 11+22 per cell (3) + critique 5+6 per cell (3)
    assert state["tokens_in"] == 11 * 3 + 5 * 3
    assert state["tokens_out"] == 22 * 3 + 6 * 3
    assert result["status"] == "completed"


def test_t331_11_engine_records_nothing_without_a_declaration():
    """CHK-1074. No block, no records: the run stays unaccounted, not partial."""
    with tempfile.TemporaryDirectory() as tmp:
        _, tracker = _run_with_stub(Path(tmp), STUB_PLAIN, with_usage=False)
    assert tracker.usage_state()["records"] == 0
    assert tracker.usage_state()["state"] == UNACCOUNTED
