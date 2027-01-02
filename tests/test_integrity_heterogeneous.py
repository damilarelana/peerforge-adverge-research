"""CHK-102..104: heterogeneous reviewer (PART 280 §280.13)."""

from __future__ import annotations

from adverge.integrity.heterogeneous_reviewer import assign_reviewer


def test_chk102_default_enabled():
    out = assign_reviewer("security", ["a"], [{"id": "b"}], {})
    assert out.heterogeneous is True and out.alternate_agent == "b"


def test_chk102_explicit_disabled():
    out = assign_reviewer("security", ["a"], [{"id": "b"}],
                          {"heterogeneous_reviewer": {"enabled": False}})
    assert out.heterogeneous is False and "disabled" in out.reason


def test_chk103_stage_not_flagged():
    out = assign_reviewer("generate", ["a"], [{"id": "b"}],
                          {"heterogeneous_reviewer": {"enabled": True, "stages": ["security"]}})
    assert out.heterogeneous is False


def test_chk104_valid_alternate():
    out = assign_reviewer("security", ["a"], [{"id": "b"}],
                          {"heterogeneous_reviewer": {"enabled": True, "stages": ["security"]}})
    assert out.heterogeneous is True and out.alternate_agent == "b"
