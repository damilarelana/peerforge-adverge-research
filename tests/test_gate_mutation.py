"""The mutation probe runs as a test, not only as an optional script.

It injects three known defects into a temporary copy of the engine and requires
the named gate to fail for each. The working tree is never edited; the copy is
removed in a `finally`.
"""

from __future__ import annotations

import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "scripts"))

import gate_mutation  # noqa: E402


def test_the_probe_is_not_vacuous_and_every_mutation_is_caught():
    receipt = gate_mutation.run()
    assert receipt["control"]["passed"], receipt["control"]
    assert len(receipt["mutations"]) == len(gate_mutation.MUTATIONS) >= 3
    for entry in receipt["mutations"]:
        assert entry["applied"], entry
        assert entry["caught"], entry
    assert receipt["passed"] is True
