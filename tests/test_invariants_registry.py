"""CHK-143..144: invariant registry (PART 281 §281.13)."""

from __future__ import annotations

import pytest

from adverge.invariants.registry import clear_registry, get_check, get_checks, register_check


@pytest.fixture(autouse=True)
def _clean_registry():
    clear_registry()
    try:
        yield
    finally:
        clear_registry()


def test_chk143_last_wins():
    register_check("INV-X", lambda: 1, "first")
    register_check("INV-X", lambda: 2, "second")
    assert get_check("INV-X")[1]() == 2
    assert [r[0] for r in get_checks()] == ["INV-X"]


def test_chk144_missing_raises():
    with pytest.raises(KeyError):
        get_check("INV-NOPE")
