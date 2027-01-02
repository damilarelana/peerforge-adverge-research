"""Deterministic stdlib model-based test for run/sequential/branch state.

No Hypothesis dependency: a fixed seed replays the same operation sequences.
The model is deliberately small and independent of the implementation so a
drift in `run_contract`, `runner.chain` refusal state, or `session_branch`
transitions fails a concrete trace.
"""
from __future__ import annotations

import random

SEED = 20261217
TRIALS = 120


def _expected_transition(source: str, target: str, terminal: set[str]) -> bool:
    if source == "unknown" or target == "unknown":
        return False
    if source == target:
        return True
    if source in terminal:
        return False
    return target in terminal


def test_model_based_run_sequential_and_branch_transitions(tmp_path, monkeypatch):
    from adverge import run_contract as rc
    from adverge.core import session_branch as sb
    from adverge.runner import chain

    rng = random.Random(SEED)

    # 1) run_contract: random transition traces agree with the terminal rule.
    vocabulary = list(rc.STATES) + list(rc.ALIASES) + ["", "garbage", "RUNNING"]
    terminal = set(rc.TERMINAL)
    for _ in range(TRIALS):
        current = rc.canonical(rng.choice(list(rc.STATES)))
        for _step in range(rng.randint(1, 8)):
            observed = rng.choice(vocabulary)
            target = rc.canonical(observed)
            expected = _expected_transition(current, target, terminal)
            assert rc.transition_allowed(current, observed) is expected, (current, observed)
            if expected:
                current = target
                assert rc.classify(observed)["state"] == target
                if target in terminal:
                    assert not rc.transition_allowed(target, rng.choice(list(rc.ACTIVE)))

    # 2) sequential: SeqRefusal keeps only declared statuses, otherwise fails closed.
    statuses = list(chain.STATUSES) + ["not_a_status", "", None, 7]
    for _ in range(TRIALS):
        raw = rng.choice(statuses)
        refusal = chain.SeqRefusal("E_SEQ_BAD_CONFIG", "x", status=raw)
        expected = raw if raw in chain.STATUSES else "failed"
        assert refusal.status == expected, raw
        assert refusal.stop_reason in chain.STOP_REASONS
        assert rng.choice(chain.DECISIONS) in chain.DECISIONS

    # 3) branch: model ledger operations against the real append-only module.
    monkeypatch.setattr(sb, "BRANCH_LEDGER", tmp_path / "branches.jsonl")
    sessions = ["sess-a", "sess-b"]
    model_records = {session: [] for session in sessions}
    model_active = {session: None for session in sessions}
    for _ in range(TRIALS):
        session = rng.choice(sessions)
        records = model_records[session]
        if len(records) < sb.MAX_BRANCHES and rng.random() < 0.7:
            parent_id = rng.choice([r["branch_id"] for r in records] or ["root"])
            message_count = rng.randint(0, 40)
            refs = sorted({"r%d" % rng.randint(0, 6) for _ in range(rng.randint(0, 4))})
            result = sb.create_branch(parent_id, session, "b%d" % len(records),
                                      now=float(len(records) + 1),
                                      message_count=message_count, refs=refs)
            assert result["ok"] is True
            records.append(result["record"])
        elif records:
            chosen = rng.choice(records)
            view = tmp_path / ("view-%s.json" % session)
            assert sb.switch_to(chosen["branch_id"], view)["ok"] is True
            model_active[session] = chosen["branch_id"]
            assert __import__("json").loads(view.read_text(encoding="utf-8"))["active_branch"] == model_active[session]

            diff = sb.diff_against_parent(chosen["branch_id"], session)
            assert diff["ok"] is True
            parent = next((r for r in records if r["branch_id"] == chosen["parent_id"]), None)
            expected_children = [r["branch_id"] for r in records
                                 if r["parent_id"] == chosen["branch_id"]]
            assert diff["children"] == expected_children
            expected_delta = (chosen["message_count"] - parent["message_count"]
                              if parent is not None else None)
            assert diff["message_delta"] == expected_delta
            if parent is not None:
                expected_added = sorted(set(chosen["refs"]) - set(parent["refs"]))
                expected_removed = sorted(set(parent["refs"]) - set(chosen["refs"]))
                assert diff["refs_added"] == expected_added
                assert diff["refs_removed"] == expected_removed
        else:
            # Quota: fill then assert the (MAX_BRANCHES + 1)th creation is refused.
            for index in range(sb.MAX_BRANCHES):
                res = sb.create_branch("root", session, "fill%d" % index, now=float(index))
                assert res["ok"] is True
                records.append(res["record"])
            assert sb.create_branch("root", session, "overflow", now=99.0)["ok"] is False
            assert len(sb.list_session_branches(session)) == sb.MAX_BRANCHES
