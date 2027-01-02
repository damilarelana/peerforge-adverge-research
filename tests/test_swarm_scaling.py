"""Swarm scaling math (Toby Ord 2026) and bounded stream reads."""
from __future__ import annotations

import pytest

from adverge.swarm import scaling
from adverge.swarm.stream import SwarmStream


def test_ord_power_law_examples_and_lambda_range():
    assert scaling.effective_multiplier(100, 0.5) == pytest.approx(10.0)
    assert scaling.compute_penalty(100, 0.5) == pytest.approx(10.0)
    assert scaling.effective_multiplier(16, 0.57) == pytest.approx(4.9, abs=0.05)
    assert scaling.LAMBDA_RANGE == (0.48, 0.68)


def test_minimum_agents_to_match_frontier_ratio():
    # Ord's worked example: index 35 -> 65 (ratio 1.857); lambda .48 -> 4.
    got = scaling.target_swarm_size(35, 65, 0.48)
    assert got["ratio"] == pytest.approx(65 / 35)
    assert got["minimum_agents"] == 4
    assert scaling.minimum_agents(1.857, 0.68) == 3
    assert scaling.minimum_agents(1.0, 0.5) == 1
    # Exact boundary: 4 agents at lambda .5 give multiplier 2.
    assert scaling.minimum_agents(2.0, 0.5) == 4


def test_scaling_guidance_orders_thinking_tokens_before_swarm_size():
    report = scaling.scaling_guidance(
        4, lam=0.57, per_agent_thinking_tokens=1000)
    assert report["priority_order"] == [
        "thinking_tokens_per_agent", "swarm_size"]
    assert report["total_thinking_tokens"] == 4000
    assert report["duration_multiplier"] == pytest.approx(4 ** 0.57)
    assert "more token-efficient" in report["rule"]


def test_invalid_scaling_inputs_are_refused():
    with pytest.raises(ValueError):
        scaling.effective_multiplier(0)
    with pytest.raises(ValueError):
        scaling.effective_multiplier(4, 0)
    with pytest.raises(ValueError):
        scaling.minimum_agents(-1)


def test_stream_read_since_is_bounded_and_cursor_advances():
    stream = SwarmStream("run-1")
    for index in range(5):
        stream.publish("draft" if index % 2 == 0 else "critique",
                       "a", {"index": index})
    first = stream.read_since(0, limit=2)
    assert [row["seq"] for row in first] == [1, 2]
    cursor = first[-1]["seq"]
    second = stream.read_since(cursor, limit=2)
    assert [row["seq"] for row in second] == [3, 4]
    third = stream.read_since(second[-1]["seq"], limit=10)
    assert [row["seq"] for row in third] == [5]
    assert stream.read_since(5, limit=10) == []
    assert stream.read_since(0, kinds={"draft"}, limit=10) == stream.read_since(
        0, kinds=("draft",), limit=10)
    assert len(stream.read_since(0, kinds={"draft"}, limit=10)) == 3
    assert stream.read_since(0, limit=0) == []
