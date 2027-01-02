"""RES-11: a confirmed step is durable, bounded, and never quietly deleted.

Three rules, each existing because the opposite is tempting:

* INV-RES-24 — confirmation is earned. A step is `confirmed` only when a claim
  citing it is `grounded` **and** no `contradicted` claim cites the same evidence.
  One grounded reading does not clear a contradiction of the same source: the
  source is what is contradicted, so every reading of it is suspect.
* INV-RES-25 — the context is bounded, and the withheld count is recorded.
* INV-RES-26 — invalidation is transitive and non-destructive. No row is deleted
  or rewritten: the ledger is a log, and a step that was once confirmed has to stay
  visible as having been confirmed or the run's history becomes self-serving.
"""
from __future__ import annotations

import json

import pytest

from adverge.knowledge import verified_steps as V


def _finding(claim_id="c0001", text="Semaglutide reduced HbA1c.",
             source_id="pmid:1", status="grounded", span=(0, 10)):
    return {"claim_id": claim_id, "text": text, "source_id": source_id,
            "text_span": list(span), "verification_status": status}


def _session(tmp_path):
    return type("S", (), {"task_dir": tmp_path, "state": {}})()


def test_a_grounded_finding_becomes_a_confirmed_step(tmp_path):
    rows = V.entries_from_findings([_finding()])
    assert len(rows) == 1 and rows[0]["state"] == "confirmed"
    assert rows[0]["claim_ids"] == ["c0001"]
    assert rows[0]["evidence_sha"] and rows[0]["step_id"]


def test_a_contradicted_finding_never_confirms(tmp_path):
    rows = V.entries_from_findings([_finding(status="contradicted")])
    assert rows[0]["state"] == "withheld"
    assert rows[0]["reason"] == "evidence_contradicted"


def test_a_grounded_claim_does_not_clear_a_contradiction_of_the_same_evidence():
    """INV-RES-24, the part that is easy to get wrong."""
    state = V.confirmation_state(
        [{"claim_id": "c1", "verification_status": "grounded", "evidence_sha": "e"},
         {"claim_id": "c2", "verification_status": "contradicted", "evidence_sha": "e"}], "e")
    assert state["state"] == "withheld"
    assert state["reason"] == "evidence_contradicted"
    assert state["contradicting"] == ["c2"]


def test_a_contradiction_of_other_evidence_does_not_withhold_this_step():
    state = V.confirmation_state(
        [{"claim_id": "c1", "verification_status": "grounded", "evidence_sha": "e"},
         {"claim_id": "c2", "verification_status": "contradicted", "evidence_sha": "other"}], "e")
    assert state["state"] == "confirmed"


def test_no_claims_is_withheld_with_a_reason():
    assert V.confirmation_state([]) == {"state": "withheld", "reason": "no_claims"}


def test_same_statement_on_different_evidence_is_two_steps():
    """E2: two identical sentences from two sources are two steps."""
    a = V.step_id("Same sentence.", V.evidence_sha("pmid:1"))
    b = V.step_id("Same sentence.", V.evidence_sha("pmid:2"))
    assert a != b
    # and the same statement on the same evidence is the same step
    assert a == V.step_id("  Same   sentence. ", V.evidence_sha("pmid:1"))


def test_recording_is_idempotent_and_append_only(tmp_path):
    rows = V.entries_from_findings([_finding()])
    assert V.record(tmp_path, rows) == 1
    assert V.record(tmp_path, rows) == 0, "a duplicate row must not be appended"
    lines = V.ledger_path(tmp_path).read_text().strip().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["state"] == "confirmed"


def test_the_context_is_bounded_and_says_how_much_it_withheld(tmp_path):
    rows = V.entries_from_findings(
        [_finding(claim_id="c%02d" % i, text="finding %d" % i) for i in range(5)])
    V.record(tmp_path, rows)
    block = V.bound(V.read(tmp_path), limit=2)
    assert len(block["steps"]) == 2
    assert block["steps_omitted"] == 3
    assert block["limit"] == 2


def test_the_bound_defaults_to_twenty():
    assert V.LIMIT == 20


def test_invalidation_keeps_the_confirmed_row(tmp_path):
    """INV-RES-26: mark, never delete."""
    V.record(tmp_path, V.entries_from_findings([_finding()]))
    step = V.current(V.read(tmp_path))[0]["step_id"]
    V.invalidate(tmp_path, step, reason="source_retracted")
    rows = V.read(tmp_path)
    assert [row["state"] for row in rows] == ["confirmed", "invalidated"]
    assert V.current(rows)[0]["state"] == "invalidated"
    assert "source_retracted" in [row.get("reason") for row in rows]


def test_invalidation_is_transitive_and_attributes_the_dependent(tmp_path):
    a, b = "step-a", "step-b"
    for step in (a, b):
        V.record(tmp_path, [{"step_id": step, "kind": "finding", "statement": step,
                             "evidence_sha": "e", "claim_ids": [], "state": "confirmed",
                             "at": 1.0}])
    result = V.invalidate(tmp_path, a, reason="source_retracted", dependents={a: [b]})
    assert result["invalidated"] == [a, b]
    latest = {row["step_id"]: row for row in V.current(V.read(tmp_path))}
    assert latest[a]["state"] == "invalidated"
    assert latest[b]["reason"] == "invalidated_by:" + a


def test_an_invalidated_step_leaves_the_confirmed_context(tmp_path):
    V.record(tmp_path, V.entries_from_findings([_finding()]))
    step = V.current(V.read(tmp_path))[0]["step_id"]
    assert len(V.bound(V.read(tmp_path))["steps"]) == 1
    V.invalidate(tmp_path, step, reason="source_retracted")
    assert V.bound(V.read(tmp_path))["steps"] == []


def test_a_malformed_line_is_skipped_not_fatal(tmp_path):
    V.record(tmp_path, V.entries_from_findings([_finding()]))
    with V.ledger_path(tmp_path).open("a", encoding="utf-8") as handle:
        handle.write("{not json}\n\n")
    assert len(V.read(tmp_path)) == 1


def test_the_session_carries_the_bounded_context(tmp_path):
    session = _session(tmp_path)
    V.record(tmp_path, V.entries_from_findings(
        [_finding(claim_id="c%02d" % i, text="finding %d" % i) for i in range(3)]))
    block = V.bind_round_context(session, limit=2)
    assert len(session.state["verified_steps"]) == 2
    assert session.state["verified_steps_omitted"] == 1
    assert block["limit"] == 2


def test_an_unreadable_ledger_leaves_an_empty_context_rather_than_stopping(
        tmp_path, monkeypatch):
    """A ledger fault must not stop a run; an absent one is simply empty."""
    session = _session(tmp_path)

    def boom(*_a, **_k):
        raise OSError("permission denied")

    monkeypatch.setattr(V, "read", boom)
    block = V.bind_round_context(session)
    assert block["steps"] == []
    assert block.get("reason") == "ledger_unreadable"
    assert session.state["verified_steps"] == []


def test_a_ledger_that_is_not_a_file_reads_as_empty(tmp_path):
    V.ledger_path(tmp_path).mkdir(parents=True)
    assert V.read(tmp_path) == []
    assert V.bound(V.read(tmp_path))["steps"] == []


def test_harvest_writes_only_confirmed_steps(tmp_path):
    session = _session(tmp_path)
    written = V.harvest(session, [_finding(),
                                  _finding(claim_id="c0002", text="other",
                                           status="contradicted")])
    assert written == 1
    assert [row["state"] for row in V.read(tmp_path)] == ["confirmed"]


def test_harvest_never_raises_into_a_run(tmp_path):
    session = _session(tmp_path)
    V.ledger_path(tmp_path).mkdir(parents=True)
    assert V.harvest(session, [_finding()]) == 0


def test_the_loop_binds_the_ledger_and_the_report_harvests():
    """The wiring is asserted where it lives, not through a stub."""
    import inspect
    from adverge.retrieval import loop, report
    loop_src = inspect.getsource(loop.run)
    assert "bind_round_context" in loop_src
    assert "verified_steps" in loop_src
    report_src = inspect.getsource(report.write_report)
    assert "harvest" in report_src
    assert "verified_steps_written" in report_src


# --- INV-RES-26, wired -------------------------------------------------------

def test_a_reversal_invalidates_the_steps_that_rest_on_it(tmp_path):
    """The invariant existed before its caller did.

    An invalidation function nobody calls is a description of behaviour, not
    behaviour. `write_report` now invalidates the steps carrying a reversed claim,
    and appends rather than deletes.
    """
    import json
    from adverge.retrieval import report as report_mod

    findings = [_finding(claim_id="c0001", text="Semaglutide reduced HbA1c.")]
    V.record(tmp_path, V.entries_from_findings(findings))
    assert len(V.bound(V.read(tmp_path))["steps"]) == 1

    adjudications = tmp_path / "adjudications.jsonl"
    adjudications.write_text(json.dumps({
        "claim_id": "c0001", "from": "grounded", "verdict": "contradicted",
        "basis": "source_retracted", "checker": "a", "second_checker": "b",
        "evidence_sha": "deadbeef"}) + "\n")

    state = {"task_id": "t", "question": "q", "phase": "completed",
             "sections": [], "synthesis": {"status": "skipped"},
             "records": [], "sources": [], "claims": []}
    # the findings come from state via build_report; inject them as a claim row
    state["claims"] = findings
    out = report_mod.write_report(tmp_path, state)
    assert out.get("verified_steps_invalidated"), "the reversal must reach the ledger"
    assert V.bound(V.read(tmp_path))["steps"] == []
    assert any(row["state"] == "invalidated" for row in V.read(tmp_path))
