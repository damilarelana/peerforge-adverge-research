"""Crash consistency, content addressing, index, snapshots, leases and metrics.

These tests exercise the local storage layer the 3FS assessment called for:
atomic generation commits (including crash points), CAS dedup/GC, SQLite WAL
metadata queries, pinned reader snapshots with cross-process invalidation,
heartbeat leases and typed metrics with reset semantics.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from adverge.observability import typed_metrics
from adverge.paths import app_root
from adverge.retrieval import report as report_mod
from adverge.storage import (atomic, cache, cas, generations, index, leases,
                             maintenance, paths, snapshots)

ROOT = app_root()


@pytest.fixture(autouse=True)
def _fresh_state():
    typed_metrics.reset_for_tests()
    cache.reset_cache_for_tests()
    yield
    typed_metrics.reset_for_tests()
    cache.reset_cache_for_tests()


def _state(question: str = "Does cold exposure improve sleep?") -> dict:
    return {
        "task_id": "t1", "question": question, "phase": "completed",
        "output_format": "prose", "refutation": "done_no_contrary",
        "records": [{
            "id": "s1", "title": "Cold exposure sleep trial",
            "url": "https://example.org/sleep", "retrieved_by": "europe_pmc",
            "authors": ["Ada Lovelace"], "evidence_level": 2,
            "verdict": "ok",
            "text": ("Cold exposure before bedtime improved sleep quality "
                     "in a randomised trial with 120 adults."),
        }],
        "ranked_ids": ["s1"],
        "synthesis": {"status": "fallback", "reason": "test"},
    }


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_report_write_commits_one_generation_and_mirrors_every_file(tmp_path):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state(), "prose")
    pointer = generations.current_pointer(task, "report")
    assert pointer and pointer["generation"]
    manifest = generations.current_manifest(task, "report")
    assert manifest and manifest["schema"] == generations.GENERATION_SCHEMA
    assert set(manifest["files"]) == {
        "report.md", "report.json", "claims.json", "verification_result.json"}
    for name, row in manifest["files"].items():
        payload = generations.read_from_generation(
            task, "report", pointer["generation"], name)
        assert payload is not None
        assert row["sha256"] and len(row["sha256"]) == 64
        assert row["cas_sha256"] and cas.has(paths.cas_root_for(task), row["cas_sha256"])
        assert (task / name).read_bytes() == payload
        assert (task / name).stat().st_mtime_ns >= pointer["committed_at_ns"] - 2_000_000
    assert manifest["kind"] == "report"
    assert manifest["task_id"] == "t1"


def test_second_report_write_keeps_previous_generation_readable_by_snapshot(tmp_path):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state("First question?"), "prose")
    snapshot = snapshots.TaskSnapshot(task, "report")
    assert snapshot.read_json("report.json")["question"] == "First question?"
    assert not snapshot.is_stale()
    report_mod.write_report(task, _state("Second question?"), "prose")
    manifest = generations.current_manifest(task, "report")
    assert manifest["parent"] == snapshot.generation
    assert snapshot.is_stale()
    assert snapshot.read_json("report.json")["question"] == "First question?"
    assert snapshots.TaskSnapshot(task, "report").read_json("report.json")["question"] == "Second question?"
    assert json.loads((task / "report.json").read_text())["question"] == "Second question?"


def test_a_crash_before_pointer_keeps_the_previous_generation(tmp_path, monkeypatch):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state("Old?"), "prose")
    old_pointer = generations.current_pointer(task, "report")
    old_report = (task / "report.json").read_bytes()
    calls = {"n": 0}
    original = generations._write_sync

    def fail_second(path, data):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise OSError("simulated power loss before commit")
        return original(path, data)

    monkeypatch.setattr(generations, "_write_sync", fail_second)
    with pytest.raises(OSError):
        report_mod.write_report(task, _state("New?"), "prose")
    current = generations.current_pointer(task, "report")
    assert current["generation"] == old_pointer["generation"]
    assert (task / "report.json").read_bytes() == old_report
    assert generations.read_json(task, "report.json", kind="report")["question"] == "Old?"
    # No half-written temporary generation remains after the failed commit.
    leftovers = list((task / ".generations" / "report").glob(".tmp-*"))
    assert leftovers == []


def test_a_crash_after_pointer_but_before_mirror_heals_on_read(tmp_path):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state("First?"), "prose")
    first_direct = (task / "report.json").read_bytes()
    first_manifest = generations.current_manifest(task, "report")
    report_mod.write_report(task, _state("Second?"), "prose")
    pointer = generations.current_pointer(task, "report")
    # Simulate a crash after the pointer commit with the old mirror still on disk.
    (task / "report.json").write_bytes(first_direct)
    old_ns = int(pointer["committed_at_ns"]) - 5_000_000_000
    os.utime(task / "report.json", ns=(old_ns, old_ns))
    loaded = report_mod.load_report(task)
    assert loaded["question"] == "Second?"
    assert json.loads((task / "report.json").read_text())["question"] == "Second?"
    assert first_manifest["generation"] != pointer["generation"]


def test_explicit_direct_report_write_newer_than_commit_is_respected(tmp_path):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state("Original?"), "prose")
    manual = {"task_id": "t1", "question": "Manual?", "markdown": "# Manual"}
    (task / "report.json").write_text(json.dumps(manual), encoding="utf-8")
    assert report_mod.load_report(task)["question"] == "Manual?"


def test_recover_removes_dead_temp_generation_and_heals_corrupt_pointer(tmp_path):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state("Recover?"), "prose")
    tmp_dir = task / ".generations" / "report" / ".tmp-dead-999999"
    tmp_dir.mkdir(parents=True)
    (tmp_dir / "partial").write_text("x")
    result = generations.recover(task)
    assert any("tmp-dead-999999" in row for row in result["cleaned_temp"])
    assert not tmp_dir.exists()
    # A corrupt pointer is quarantined, leaving legacy direct files readable.
    pointer = generations.pointer_path(task, "report")
    pointer.write_text("{broken", encoding="utf-8")
    recovered = generations.recover(task)
    assert recovered["kinds"]["report"]["status"] == "corrupt_pointer_quarantined"
    assert (task / ".generations" / "report" / "current.corrupt").is_file()
    assert generations.current_pointer(task, "report") is None
    assert report_mod.load_report(task)["question"] == "Recover?"


def test_manuscript_sidecars_and_compile_are_generation_committed(tmp_path):
    from adverge.paper import manuscript
    from tests.test_paper_variants import _report, method_360_jepa_like

    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    built = manuscript.render_manuscript(_report(), method_360_jepa_like())
    manuscript.write_sidecars(task, built)
    first = generations.current_pointer(task, "manuscript")
    manifest = generations.current_manifest(task, "manuscript")
    assert set(manifest["files"]) == {"references.bib", "manuscript_manifest.json"}
    assert (task / "references.bib").is_file()
    assert (task / "manuscript_manifest.json").is_file()
    manuscript.record_compile(task, built, {"status": "built", "bytes": 1234,
                                            "compiler": "pdflatex", "reason": ""})
    second = generations.current_pointer(task, "manuscript")
    assert second["generation"] != first["generation"]
    saved = json.loads((task / "manuscript_manifest.json").read_text())
    assert saved["checks"]["compile"]["status"] == "built"
    assert json.loads((task / ".generations" / "manuscript" /
                       second["generation"] / "manuscript_manifest.json").read_text())["checks"]["compile"]["bytes"] == 1234


def test_cas_deduplicates_detects_corruption_and_gc_keeps_referenced(tmp_path):
    task_a = tmp_path / "tasks" / "a"
    task_b = tmp_path / "tasks" / "b"
    task_a.mkdir(parents=True)
    task_b.mkdir(parents=True)
    root_a = paths.cas_root_for(task_a)
    root_b = paths.cas_root_for(task_b)
    assert root_a == root_b == tmp_path / ".peerforge-store" / "cas"
    first = cas.put_bytes(root_a, b"same bytes")
    second = cas.put_bytes(root_b, b"same bytes")
    assert first["sha256"] == second["sha256"]
    assert first["created"] is True and second["created"] is False
    assert cas.get_bytes(root_a, first["sha256"]) == b"same bytes"
    assert cas.stats(root_a)["blobs"] == 1
    # Corrupt a blob on disk: verification must fail, not return wrong bytes.
    blob = Path(first["path"])
    blob.write_bytes(b"tampered")
    with pytest.raises(ValueError):
        cas.get_bytes(root_a, first["sha256"])
    keep = cas.put_bytes(root_a, b"keep me")
    old = cas.put_bytes(root_a, b"delete me")
    os.utime(old["path"], (time.time() - 3600, time.time() - 3600))
    young = cas.put_bytes(root_a, b"young unreferenced")
    result = cas.gc(root_a, [keep["sha256"]], min_age_seconds=60)
    assert old["sha256"] in result["removed"]
    assert young["sha256"] not in result["removed"]
    assert cas.has(root_a, keep["sha256"])
    assert not cas.has(root_a, old["sha256"])
    assert cas.has(root_a, young["sha256"])


def test_artifact_build_stores_cas_hashes_manifest_and_indexes(tmp_path):
    from adverge.retrieval import artifacts

    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    report = {"task_id": "t1", "question": "compare the evidence",
              "phase": "completed", "markdown": "# Q",
              "sources": [{"number": 1, "title": "S", "retrieved_by": "web"}],
              "claim_source_map": []}
    pipeline = {"phase": "completed", "elapsed_seconds": 1, "stages": []}
    rows = artifacts.build(task, report["question"], report, {}, pipeline)
    built = [row for row in rows if row.get("status") == "built"]
    assert built
    for row in built:
        assert row["sha256"] and row["cas_sha256"] == row["sha256"]
        assert cas.has(paths.cas_root_for(task), row["sha256"])
    manifest = json.loads((task / "final_artifacts" / "manifest.json").read_text())
    assert manifest["schema"] == "peerforge.artifact-manifest/1"
    assert any(row.get("sha256") == built[0]["sha256"] for row in manifest["artifacts"])
    indexed = index.artifacts(task, task_id="t1", kind="final_artifact")
    assert indexed and indexed[0]["cas_digest"]
    assert index.find_by_sha(task, built[0]["sha256"])


def test_sqlite_index_is_wal_and_answers_cross_task_queries(tmp_path):
    state = tmp_path
    for task_id, question in (("t1", "Alpha sleep trial"), ("t2", "Beta memory study")):
        task = state / "tasks" / task_id
        task.mkdir(parents=True)
        state_doc = _state(question)
        state_doc["task_id"] = task_id
        report_mod.write_report(task, state_doc, "prose")
    db = index.db_path(state / "tasks" / "t1")
    import sqlite3
    with sqlite3.connect(str(db)) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    rows = index.list_tasks(state, limit=10)
    assert {row["task_id"] for row in rows} == {"t1", "t2"}
    assert index.list_tasks(state, limit=10, text="memory")[0]["task_id"] == "t2"
    artifacts = index.artifacts(state, task_id="t1", kind="report")
    assert {row["name"] for row in artifacts} == {
        "report.md", "report.json", "claims.json", "verification_result.json"}
    stats = index.stats(state)
    assert stats["tasks"] >= 2 and stats["artifacts"] >= 8


def test_cache_invalidates_across_a_real_child_process(tmp_path):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    state_doc = _state("First process?")
    state_doc["task_id"] = "t1"
    report_mod.write_report(task, state_doc, "prose")
    assert report_mod.load_report(task)["question"] == "First process?"
    script = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from adverge.retrieval import report\n"
        "task = Path(sys.argv[1])\n"
        "state = json.loads(sys.argv[2])\n"
        "report.write_report(task, state, 'prose')\n"
    )
    second = _state("Second process?")
    second["task_id"] = "t1"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run([sys.executable, "-c", script, str(task), json.dumps(second)],
                          capture_output=True, text=True, timeout=60, env=env)
    assert proc.returncode == 0, proc.stderr[-1000:]
    assert report_mod.load_report(task)["question"] == "Second process?"


def test_concurrent_process_writers_keep_index_complete(tmp_path):
    state = tmp_path
    script = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from adverge.retrieval import report\n"
        "task = Path(sys.argv[1])\n"
        "state = json.loads(sys.argv[2])\n"
        "report.write_report(task, state, 'prose')\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    procs = []
    for idx in range(4):
        task = state / "tasks" / ("p%d" % idx)
        task.mkdir(parents=True)
        doc = _state("Concurrent question %d" % idx)
        doc["task_id"] = "p%d" % idx
        procs.append(subprocess.Popen(
            [sys.executable, "-c", script, str(task), json.dumps(doc)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env))
    for proc in procs:
        out, err = proc.communicate(timeout=90)
        assert proc.returncode == 0, (out, err[-1000:])
    rows = index.list_tasks(state, limit=10)
    assert {row["task_id"] for row in rows} == {"p0", "p1", "p2", "p3"}
    for row in rows:
        assert generations.current_manifest(state / "tasks" / row["task_id"], "report")


def test_lease_heartbeat_state_transition_and_stale_recovery(tmp_path):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    lock = task / "research.lock"
    lease = leases.RunLease(lock, "t1", state="running", heartbeat_interval=0.05)
    lease.acquire()
    try:
        assert lock.is_file()
        assert leases.heartbeat_path(lock).is_file()
        assert leases.lock_is_live(lock)
        second = leases.RunLease(lock, "t1")
        with pytest.raises(leases.LeaseHeld):
            second.acquire()
        lease.set_state("committing")
        info = leases.read_lease(lock)
        assert info["state"] == "committing" and info["live"] is True
        time.sleep(0.12)
        beat = json.loads(leases.heartbeat_path(lock).read_text())
        assert time.time() - beat["at"] < 2
    finally:
        lease.release()
    assert not lock.exists() and not leases.heartbeat_path(lock).exists()
    # A dead owner's lock is stale and removed by recovery.
    _write_json(lock, {"pid": 999999, "at": time.time(), "lease_id": "dead",
                       "task_id": "t1", "state": "running"})
    _write_json(leases.heartbeat_path(lock),
                {"pid": 999999, "at": time.time(), "lease_id": "dead", "state": "running"})
    assert leases.lock_is_live(lock) is False
    assert leases.recover_stale(tmp_path) == ["t1"]
    assert not lock.exists() and not leases.heartbeat_path(lock).exists()
    metrics = typed_metrics.collect()
    assert any(row["name"] == "run.lease.expired" and row["value"] >= 1
               for row in metrics["counters"])


def test_session_lease_heartbeat_run_state_and_close(tmp_path):
    from adverge.retrieval.session import ResearchSession

    task = tmp_path / "tasks" / "s1"
    session = ResearchSession("s1", task, 10, 10, 1.0)
    try:
        assert (task / "research.lock").is_file()
        assert leases.heartbeat_path(task / "research.lock").is_file()
        assert session.state["run_state"] == "running"
        session.set_phase("completed")
        assert session.state["phase"] == "completed"
        assert session.state["run_state"] == "completed"
        assert leases.read_lease(task / "research.lock")["state"] == "completed"
    finally:
        session.close()
    assert not (task / "research.lock").exists()
    assert not leases.heartbeat_path(task / "research.lock").exists()


def test_typed_metrics_reset_and_persist_semantics():
    registry = typed_metrics.reset_for_tests()
    registry.set_gauge("run.active_leases", 2)
    registry.inc_counter("storage.generation.commits", 1)
    registry.inc_interval("storage.cache.hits", 3)
    registry.observe("storage.generation.files", 4)
    registry.observe_latency("storage.generation.commit_ms", 12.5)
    first = registry.collect(reset=True)
    assert first["gauges"] == [{"name": "run.active_leases", "labels": {},
                                "kind": "gauge", "value": 2.0}]
    assert first["counters"][0]["value"] == 1.0
    assert first["interval_counters"][0]["value"] == 3.0
    assert first["distributions"][0]["count"] == 1
    second = registry.collect(reset=True)
    assert second["gauges"][0]["value"] == 2.0
    assert second["counters"][0]["value"] == 1.0
    assert second["interval_counters"] == []
    assert second["distributions"] == []
    assert typed_metrics.METRIC_SCHEMA["storage.generation.commits"] == "counter"
    assert typed_metrics.METRIC_SCHEMA["storage.cache.hits"] == "interval_counter"
    assert typed_metrics.METRIC_SCHEMA["storage.generation.commit_ms"] == "latency_ms"
    # Storage modules populate the same typed series.
    registry.clear_interval()
    # A direct generation commit is enough to confirm integration.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        generations.commit_generation(
            Path(tmp) / "tasks" / "m1", {"report.json": "{}"}, kind="report")
    snap = typed_metrics.collect()
    assert any(row["name"] == "storage.generation.commits" for row in snap["counters"])
    assert any(row["name"] == "storage.generation.files"
               for row in snap["distributions"])


def test_maintenance_gc_recover_and_index_rebuild(tmp_path):
    state = tmp_path
    task = state / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state("Maintenance?"), "prose")
    referenced = generations.referenced_digests(task)
    assert referenced
    root_cas = paths.cas_root_for(task)
    unref = cas.put_bytes(root_cas, b"unreferenced old blob")
    os.utime(unref["path"], (time.time() - 7200, time.time() - 7200))
    report = maintenance.gc_state(state, min_age_seconds=3600, prune_keep=2)
    assert unref["sha256"] in report["removed"]
    assert all(cas.has(root_cas, digest) for digest in referenced)
    recovered = maintenance.recover_state(state)
    assert "t1" in recovered["generations"] or recovered["generations"] == {}
    rebuilt = maintenance.rebuild_index(state)
    assert "t1" in rebuilt["indexed_tasks"]
    assert rebuilt["tasks"] >= 1
    # Corrupt missing generation in index recovery is reported, not hidden.
    index_db = index.db_path(state / "tasks" / "t1")
    assert index_db.is_file()
    reports = index.recover(state)
    assert "checked" in reports


def test_snapshot_is_strict_when_a_file_or_generation_is_missing(tmp_path):
    task = tmp_path / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state("Pinned?"), "prose")
    snap = snapshots.TaskSnapshot(task, "report")
    (task / "extra.json").write_text('{"newer": true}', encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        snap.read_bytes("extra.json")
    gen_dir = task / ".generations" / "report" / snap.generation
    (gen_dir / "report.json").write_bytes(b"corrupt")
    with pytest.raises(FileNotFoundError):
        snap.read_bytes("report.json")


def test_gc_state_accepts_the_tasks_directory_and_rebuild_restores_artifacts(tmp_path):
    from adverge.retrieval import artifacts

    state = tmp_path
    task = state / "tasks" / "t1"
    task.mkdir(parents=True)
    report_mod.write_report(task, _state("Rebuild?"), "prose")
    report = {"task_id": "t1", "question": "compare the evidence",
              "phase": "completed", "markdown": "# Q",
              "sources": [{"number": 1, "title": "S", "retrieved_by": "web"}],
              "claim_source_map": []}
    rows = artifacts.build(task, report["question"], report, {},
                           {"phase": "completed", "elapsed_seconds": 1,
                            "stages": []})
    built = [row for row in rows if row.get("status") == "built"]
    assert built
    root_cas = paths.cas_root_for(task)
    unref = cas.put_bytes(root_cas, b"old tasks-dir blob")
    os.utime(unref["path"], (time.time() - 7200, time.time() - 7200))
    result = maintenance.gc_state(state / "tasks", min_age_seconds=3600)
    assert unref["sha256"] in result["removed"]
    # Delete the projection and rebuild from task files: final artifacts return.
    for suffix in ("", "-wal", "-shm"):
        Path(str(index.db_path(state)) + suffix).unlink(missing_ok=True)
    rebuilt = maintenance.rebuild_index(state / "tasks")
    assert "t1" in rebuilt["indexed_tasks"]
    final_rows = index.artifacts(state, task_id="t1", kind="final_artifact")
    assert final_rows and final_rows[0]["cas_digest"]
    # A stale row in the projection is removed by a rebuild.
    index.record_task_state(state / "tasks" / "ghost",
                            {"task_id": "ghost", "question": "stale row",
                             "phase": "completed"})
    assert index.list_tasks(state, limit=10, text="stale row")
    maintenance.rebuild_index(state)
    assert index.list_tasks(state, limit=10, text="stale row") == []


def test_recover_stale_scans_a_bare_state_directory(tmp_path):
    task = tmp_path / "t1"
    task.mkdir()
    lock = task / "research.lock"
    _write_json(lock, {"pid": 999999, "at": time.time(), "lease_id": "dead",
                       "task_id": "t1", "state": "running"})
    _write_json(leases.heartbeat_path(lock),
                {"pid": 999999, "at": time.time(), "lease_id": "dead",
                 "task_id": "t1", "state": "running"})
    assert leases.recover_stale(tmp_path) == ["t1"]
    assert not lock.exists() and not leases.heartbeat_path(lock).exists()
