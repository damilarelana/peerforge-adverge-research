"""PART 487: a round stores record identities, not a second full copy.

The canonical record set is ``state["records"]``. Storing the same rows again
inside every round doubled a 45 MB session; the round keeps which identities it
found, readers resolve them, and a merged-away identity becomes a named stub.
"""
import json

from adverge.retrieval.session import ResearchSession, resolve_round_records


def _record(rid: str, **extra):
    row = {"id": rid, "title": "t-" + rid, "authority": 2}
    row.update(extra)
    return row


def _session(tmp_path):
    return ResearchSession("t", tmp_path, max_requests=10, max_fetches=10,
                           max_usd=1.0)


def test_a_round_stores_identities_and_resolves_against_the_canonical_set(tmp_path):
    session = _session(tmp_path)
    session.state["records"] = [_record("a"), _record("b")]
    session.record_round(0, 1, ["q"], [{"id": "a"}, {"id": "b"}])

    on_disk = json.loads(session.path.read_text())
    persisted = on_disk["sub_questions"][0]["rounds"][0]
    assert persisted["records"] == ["a", "b"]
    assert persisted["record_count"] == 2
    resolved = resolve_round_records(session.state, persisted)
    assert [row["title"] for row in resolved] == ["t-a", "t-b"]


def test_a_legacy_round_with_full_rows_still_resolves(tmp_path):
    session = _session(tmp_path)
    legacy = {"round": 1, "status": "complete", "queries": ["q"],
              "records": [_record("a")], "contradicts": False}
    assert resolve_round_records(session.state, legacy)[0]["id"] == "a"


def test_an_identity_merged_away_becomes_a_named_stub_not_a_silent_drop(tmp_path):
    session = _session(tmp_path)
    session.state["records"] = [_record("a")]
    resolved = resolve_round_records(
        session.state,
        {"round": 1, "records": ["a", "gone"]})
    assert resolved[1] == {"id": "gone", "record_missing": True}


def test_the_persisted_session_does_not_duplicate_record_payloads(tmp_path):
    session = _session(tmp_path)
    session.state["records"] = [_record("a", text="x" * 500)]
    session.record_round(0, 1, ["q"], [{"id": "a"}])
    persisted = json.loads(session.path.read_text())
    round_row = persisted["sub_questions"][0]["rounds"][0]
    assert "x" * 500 not in json.dumps(round_row)
    assert json.dumps(persisted).count("x" * 500) == 1
