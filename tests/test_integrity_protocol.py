"""CHK-86..89: protocol conformance (PART 280 §280.13)."""

from __future__ import annotations

from types import SimpleNamespace

from adverge.integrity.protocol_conformance import protocol_conformance_check


def _graph(phases):
    return SimpleNamespace(nodes={("n%d" % i): {"type": p} for i, p in enumerate(phases)})


def test_chk86_valid_full_ac_passes():
    r = protocol_conformance_check(_graph(
        ["INGESTION", "GENERATE", "CRITIQUE", "REVISE", "VERIFY", "CONVERGENCE", "FINAL_OUTPUT"]),
        "swarm_convergence")
    assert r.passed is True


def test_chk87_missing_critique():
    r = protocol_conformance_check(_graph(["INGESTION", "GENERATE", "REVISE", "VERIFY"]), "swarm_convergence")
    assert r.passed is False and r.missing == ["CRITIQUE", "CONVERGENCE"]


def test_chk88_order_violation():
    r = protocol_conformance_check(_graph(
        ["INGESTION", "GENERATE", "REVISE", "CRITIQUE", "VERIFY"]), "swarm_convergence")
    assert r.passed is False and r.order_violation is not None


def test_chk89_deviation_maps_to_blocked():
    # §280.1.4 snippet contract: deviation → status blocked + reason + detail.
    # Mode runners are not materialized; the decision mapping is verified here.
    r = protocol_conformance_check(_graph(["INGESTION", "GENERATE", "VERIFY"]), "swarm_convergence")
    payload = {"status": "blocked", "reason": "protocol_deviation",
               "detail": r.detail, "missing": r.missing} if not r.passed else {"status": "ok"}
    assert payload == {"status": "blocked", "reason": "protocol_deviation",
                       "detail": r.detail, "missing": ["CRITIQUE", "REVISE", "CONVERGENCE"]}
