"""CHK-152..153: runtime callgraph diagnostic (PART 281 §281.13)."""

from __future__ import annotations

import pytest

from adverge.architecture import runtime_callgraph as rc


@pytest.fixture(autouse=True)
def _disabled():
    rc.disable()
    try:
        yield
    finally:
        rc.disable()


def test_chk152_disabled_by_default():
    assert rc._ENABLED is False
    rc.record_target("adverge.bus.events")  # must not raise while disabled


def test_chk153_enable_flush_never_raises(tmp_path):
    rc.enable(tmp_path / "calls.jsonl")
    rc.record_target("adverge.bus.events")
    rc.flush()
    rc.disable()
    rc.flush()  # disabled flush is a no-op
    assert (tmp_path / "calls.jsonl").exists()
