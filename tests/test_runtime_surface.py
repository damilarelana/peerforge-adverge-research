"""The live runtime surface: rings, states, fencing, settlement, semaphore, snapshot."""
from __future__ import annotations

import json
import threading
import time

import pytest

from adverge.orchestration import runtime


# ── output ring ──────────────────────────────────────────────────────────

def test_the_ring_reads_from_absolute_offsets():
    ring = runtime.OutputRing()
    first = ring.append("hello ")
    second = ring.append("world")
    assert first == 0 and second == 6
    assert ring.read(0) == {"from": 0, "gap_before": False, "start": 0,
                            "end": 11, "text": "hello world"}
    later = ring.read(second)
    assert later["text"] == "world" and later["gap_before"] is False


def test_retention_drops_old_bytes_but_reads_are_lossy_not_errors():
    ring = runtime.OutputRing(retain=3000, settled_retain=16)
    ring.append("x" * 1500)
    ring.append("y" * 1500)
    ring.append("z" * 1500)
    fresh = ring.read(0)
    assert fresh["gap_before"] is True
    assert fresh["start"] > 0
    assert "z" in fresh["text"]
    # A reader at a surviving offset is not told about the gap.
    assert ring.read(fresh["start"])["gap_before"] is False


def test_settlement_trims_retention():
    ring = runtime.OutputRing(retain=1024, settled_retain=8)
    ring.append("a" * 500)
    ring.settle()
    read = ring.read(0)
    assert read["gap_before"] is True
    assert read["end"] == 500


# ── lifecycle and settlement ────────────────────────────────────────────

def test_a_unit_runs_then_settles_once():
    registry = runtime.ActivityRegistry("run-1", workers=1)
    handle = registry.unit("subagent", "critic")
    assert registry.get(handle.unit.id)["state"] == "queued"
    with handle as live:
        assert registry.get(live.unit.id)["state"] == "running"
        live.progress("reading the draft")
    settled = registry.get(handle.unit.id)
    assert settled["state"] == "completed"
    # First-wins: a late settle cannot rewrite the terminal record.
    again = handle.settle("failed", error="late")
    assert again["state"] == "completed" and again["error"] == ""


def test_an_exception_force_fails_only_that_record():
    registry = runtime.ActivityRegistry("run-2", workers=1)
    handle = registry.unit("job", "risky job")
    with pytest.raises(RuntimeError):
        with handle:
            raise RuntimeError("provider blew up")
    row = registry.get(handle.unit.id)
    assert row["state"] == "failed"
    assert "provider blew up" in row["error"]
    assert row["detail"] == "orphaned"
    # The registry itself is still usable.
    second = registry.unit("job", "next")
    with second:
        pass
    assert registry.get(second.unit.id)["state"] == "completed"


def test_cancel_marks_stopping_then_killed():
    registry = runtime.ActivityRegistry("run-3", workers=1)
    handle = registry.unit("job", "long job")
    with handle:
        killed = registry.cancel(handle.unit.id, reason="operator")
        assert killed["state"] == "killed"
        assert "operator" in killed["error"]


# ── fencing and limits ──────────────────────────────────────────────────

def test_units_are_fenced_by_owner():
    registry = runtime.ActivityRegistry("owner-a", workers=1)
    handle = registry.unit("subagent", "mine")
    with pytest.raises(runtime.RuntimeError_) as exc:
        registry.get(handle.unit.id, owner="owner-b")
    assert exc.value.code == "E_RUNTIME_FOREIGN_OWNER"
    with pytest.raises(runtime.RuntimeError_) as exc:
        registry.get("job-00000000")
    assert exc.value.code == "E_RUNTIME_NOT_FOUND"


def test_the_live_unit_limit_is_enforced():
    registry = runtime.ActivityRegistry("run-4", max_live=1, workers=1)
    first = registry.unit("subagent", "one")
    with first:
        with pytest.raises(runtime.RuntimeError_) as exc:
            registry.unit("subagent", "two")
        assert exc.value.code == "E_RUNTIME_LIMIT_REACHED"
    # A settled unit no longer counts against the limit.
    second = registry.unit("subagent", "two")
    assert second.unit.kind == "subagent"


def test_teardown_kills_every_live_unit_of_its_owner():
    registry = runtime.ActivityRegistry("run-5", workers=1)
    live = [registry.unit("subagent", "a"),
            registry.unit("job", "b"),
            registry.unit("phase", "c")]
    assert registry.teardown() == 3
    for handle in live:
        assert registry.get(handle.unit.id)["state"] == "killed"
    assert registry.snapshot()["live"] == 0


# ── semaphore ───────────────────────────────────────────────────────────

def test_the_semaphore_bounds_concurrency_and_resizes_in_place():
    registry = runtime.ActivityRegistry("run-6", workers=2)
    peak = 0
    live = 0
    lock = threading.Lock()

    def work() -> None:
        nonlocal peak, live
        with registry.unit("job", "bounded"):
            with lock:
                live += 1
                peak = max(peak, live)
            time.sleep(0.02)
            with lock:
                live -= 1

    threads = [threading.Thread(target=work) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert peak <= 2, peak
    registry.semaphore.resize(4)
    assert registry.semaphore.workers == 4


# ── snapshot, status line, events ───────────────────────────────────────

def test_snapshot_and_status_line_name_live_work_quietly():
    registry = runtime.ActivityRegistry("run-7", workers=2)
    agents = [registry.unit("subagent", "critic-%d" % number)
              for number in range(3)]
    job = registry.unit("job", "check")
    for handle in agents + [job]:
        registry._start(handle.unit)
    assert registry.status_line() == "3 sub-agents · 1 background job"
    snap = registry.snapshot()
    assert snap["live"] == 4
    assert snap["counts"]["subagent"]["running"] == 3
    assert sum(snap["counts"]["job"].values()) == 1
    assert {row["label"] for row in snap["units"]} == {
        "critic-0", "critic-1", "critic-2", "check"}


def test_events_are_written_and_listeners_are_not_trusted(tmp_path):
    events = tmp_path / "runtime" / "events.jsonl"
    seen = []

    def listener(payload):
        seen.append(payload)
        raise RuntimeError("a listener must not fail the run")

    registry = runtime.ActivityRegistry(
        "run-8", workers=1, events_path=events, on_update=listener)
    with registry.unit("subagent", "one") as handle:
        handle.progress("halfway")
    lines = [json.loads(line) for line in
             events.read_text(encoding="utf-8").splitlines()]
    assert [row["event"] for row in lines] == [
        "unit_created", "unit_started", "unit_progress", "unit_settled"]
    assert seen and seen[-1]["live"] == 0


def test_an_absent_registry_project_is_an_empty_snapshot():
    assert runtime.snapshot_from(None) == {
        "owner": "", "counts": {}, "live": 0, "units": []}


def test_the_snapshot_can_be_replayed_from_the_event_log(tmp_path):
    """A GUI polling another process has only events.jsonl; it must be enough."""
    events = tmp_path / "events.jsonl"
    registry = runtime.ActivityRegistry("run-9", workers=2, events_path=events)
    first = registry.unit("subagent", "critic")
    with first:
        first.progress("reading")
    second = registry.unit("job", "check")
    with second:
        pass
    snap = runtime.snapshot_from_events(events)
    assert snap["owner"] == "run-9"
    assert snap["live"] == 0
    assert snap["counts"]["subagent"]["completed"] == 1
    assert snap["counts"]["job"]["completed"] == 1
    assert runtime.status_line_from_events(events) == "idle"


def test_replay_is_lossy_safe_and_an_absent_log_is_empty(tmp_path):
    events = tmp_path / "events.jsonl"
    events.write_text('{"event": "unit_created", "id": "job-1", "kind": "job",'
                      ' "owner": "o", "label": "x", "state": "queued"}\n'
                      'not json\n'
                      '{"event": "unit_started", "id": "job-1", "kind": "job",'
                      ' "owner": "o", "label": "x", "state": "running"}\n',
                      encoding="utf-8")
    snap = runtime.snapshot_from_events(events)
    assert snap["live"] == 1
    assert runtime.status_line_from_events(events) == "1 background job"
    assert runtime.snapshot_from_events(tmp_path / "missing.jsonl") == {
        "owner": "", "counts": {}, "live": 0, "units": []}


def test_replay_reads_appended_events_after_the_first_poll(tmp_path):
    events = tmp_path / "events.jsonl"
    events.write_text('{"event": "unit_created", "id": "job-1", "kind": "job",'
                      ' "owner": "o", "label": "x", "state": "queued"}\n',
                      encoding="utf-8")
    assert runtime.snapshot_from_events(events)["live"] == 1
    with events.open("a", encoding="utf-8") as handle:
        handle.write('{"event": "unit_started", "id": "job-1", "kind": "job",'
                     ' "owner": "o", "label": "x", "state": "completed"}\n')
    snap = runtime.snapshot_from_events(events)
    assert snap["live"] == 0
    assert snap["counts"]["job"]["completed"] == 1


def test_replay_resets_when_the_log_is_replaced(tmp_path):
    events = tmp_path / "events.jsonl"
    events.write_text('{"event": "unit_created", "id": "job-1", "kind": "job",'
                      ' "owner": "o", "label": "x", "state": "running"}\n',
                      encoding="utf-8")
    assert runtime.snapshot_from_events(events)["live"] == 1
    replacement = tmp_path / "next.jsonl"
    replacement.write_text('{"event": "unit_created", "id": "job-2",'
                           ' "kind": "job", "owner": "o", "label": "y",'
                           ' "state": "running"}\n', encoding="utf-8")
    replacement.replace(events)
    snap = runtime.snapshot_from_events(events)
    assert [row["id"] for row in snap["units"]] == ["job-2"]
    assert snap["live"] == 1


def test_replay_waits_for_a_complete_line(tmp_path):
    events = tmp_path / "events.jsonl"
    events.write_text('{"event": "unit_created", "id": "job-1", "kind": "job",'
                      ' "owner": "o", "label": "x", "state": "queued"}\n'
                      '{"event": "unit_started", "id": "job-1"',
                      encoding="utf-8")
    assert runtime.snapshot_from_events(events)["live"] == 1
    with events.open("a", encoding="utf-8") as handle:
        handle.write(', "kind": "job", "owner": "o", "label": "x",'
                     ' "state": "completed"}\n')
    snap = runtime.snapshot_from_events(events)
    assert snap["live"] == 0
    assert snap["counts"]["job"]["completed"] == 1


def test_invocation_records_carry_the_runtime_provenance(tmp_path):
    """A recorded call names the live unit that produced it and its owner run."""
    from adverge.orchestration import batch, phases
    from adverge.runner.invocation import InvocationScope

    registry = runtime.ActivityRegistry("prov-run", workers=1)
    scope = InvocationScope.begin(
        tmp_path / "calls", task_id="prov-run", invocation_id="prov-run.call.1",
        harness="test", phase="explore", window=None,
        runtime_id="subagent-abcd1234", parent_id="prov-run")
    import json as _json
    start = _json.loads((scope.dir / "start.json").read_text())
    assert start["runtime_id"] == "subagent-abcd1234"
    assert start["parent_id"] == "prov-run"
