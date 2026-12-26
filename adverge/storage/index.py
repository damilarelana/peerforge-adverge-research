"""SQLite WAL metadata index for cross-task and artifact queries.

Task directories remain the source of truth; this index is a rebuildable
projection of committed generation manifests and built artifact manifests.
SQLite WAL gives concurrent readers while one writer commits, with a short
busy timeout and explicit transactions.  A failed index write is never allowed
to invalidate an already-committed artifact file (callers wrap integration in
try/except), but direct callers see database errors normally.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Mapping, Optional

from . import paths
from ..observability import typed_metrics as _metrics

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    question TEXT NOT NULL DEFAULT '',
    phase TEXT NOT NULL DEFAULT '',
    run_state TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL DEFAULT 0,
    report_generation TEXT NOT NULL DEFAULT '',
    manuscript_generation TEXT NOT NULL DEFAULT '',
    artifact_generation TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS generations (
    task_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    generation TEXT NOT NULL,
    created_at REAL NOT NULL DEFAULT 0,
    manifest_sha256 TEXT NOT NULL DEFAULT '',
    current INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (task_id, kind, generation)
);
CREATE TABLE IF NOT EXISTS artifacts (
    task_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    generation TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL DEFAULT '',
    cas_digest TEXT NOT NULL DEFAULT '',
    size INTEGER NOT NULL DEFAULT 0,
    path TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (task_id, kind, name)
);
CREATE INDEX IF NOT EXISTS idx_tasks_updated ON tasks(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_artifacts_sha ON artifacts(sha256);
CREATE INDEX IF NOT EXISTS idx_artifacts_task ON artifacts(task_id);
CREATE INDEX IF NOT EXISTS idx_generations_current ON generations(task_id, kind, current);
"""


def db_path(target: Path | str) -> Path:
    """Index path for a task directory or state base."""
    return paths.index_path_for(target)


@contextmanager
def _connect(target: Path | str) -> Iterator[sqlite3.Connection]:
    path = db_path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=10000")
        conn.executescript(SCHEMA)
        yield conn
    finally:
        conn.close()


def _now() -> float:
    return time.time()


def _safe_metrics(action, *args) -> None:
    try:
        action(*args)
    except Exception:
        pass


def _task_row(conn: sqlite3.Connection, task_id: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()


def record_generation(
    task_dir: Path | str,
    manifest: Mapping[str, Any],
    *,
    state: Optional[Mapping[str, Any]] = None,
    report: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Upsert one committed generation and its file rows in one transaction."""
    task_path = Path(task_dir)
    task_id = str(manifest.get("task_id") or task_path.name)
    kind = str(manifest.get("kind") or "report")
    generation = str(manifest.get("generation") or "")
    if not generation:
        raise ValueError("generation manifest missing generation id")
    files = manifest.get("files") if isinstance(manifest.get("files"), Mapping) else {}
    state_map = state if isinstance(state, Mapping) else {}
    report_map = report if isinstance(report, Mapping) else {}
    question = str(report_map.get("question") or state_map.get("question") or "")
    phase = str(report_map.get("phase") or state_map.get("phase") or "")
    run_state = str(state_map.get("run_state") or "")
    now = _now()
    with _connect(task_path) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = _task_row(conn, task_id)
            report_gen = str((existing["report_generation"] if existing else "") or "")
            manuscript_gen = str((existing["manuscript_generation"] if existing else "") or "")
            artifact_gen = str((existing["artifact_generation"] if existing else "") or "")
            if kind == "report":
                report_gen = generation
            elif kind == "manuscript":
                manuscript_gen = generation
            elif kind == "artifacts":
                artifact_gen = generation
            conn.execute(
                "INSERT INTO tasks (task_id, question, phase, run_state, updated_at, "
                "report_generation, manuscript_generation, artifact_generation, error) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, '') "
                "ON CONFLICT(task_id) DO UPDATE SET "
                "question=CASE WHEN excluded.question != '' THEN excluded.question ELSE tasks.question END, "
                "phase=CASE WHEN excluded.phase != '' THEN excluded.phase ELSE tasks.phase END, "
                "run_state=CASE WHEN excluded.run_state != '' THEN excluded.run_state ELSE tasks.run_state END, "
                "updated_at=excluded.updated_at, report_generation=excluded.report_generation, "
                "manuscript_generation=excluded.manuscript_generation, "
                "artifact_generation=excluded.artifact_generation",
                (task_id, question, phase, run_state, now, report_gen,
                 manuscript_gen, artifact_gen))
            conn.execute(
                "UPDATE generations SET current = 0 WHERE task_id = ? AND kind = ?",
                (task_id, kind))
            conn.execute(
                "INSERT INTO generations (task_id, kind, generation, created_at, "
                "manifest_sha256, current) VALUES (?, ?, ?, ?, ?, 1) "
                "ON CONFLICT(task_id, kind, generation) DO UPDATE SET "
                "created_at=excluded.created_at, manifest_sha256=excluded.manifest_sha256, current=1",
                (task_id, kind, generation, float(manifest.get("committed_at") or now),
                 str(manifest.get("manifest_sha256") or "")))
            conn.execute("DELETE FROM artifacts WHERE task_id = ? AND kind = ?",
                         (task_id, kind))
            for name in sorted(files):
                entry = files[name] if isinstance(files[name], Mapping) else {}
                conn.execute(
                    "INSERT INTO artifacts (task_id, kind, name, generation, sha256, "
                    "cas_digest, size, path, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (task_id, kind, str(name), generation,
                     str(entry.get("sha256") or ""),
                     str(entry.get("cas_sha256") or entry.get("sha256") or ""),
                     int(entry.get("bytes") or entry.get("size") or 0),
                     str(entry.get("path") or name), now))
            conn.commit()
        except Exception:
            conn.rollback()
            _safe_metrics(_metrics.counter, "storage", "index.errors", 1)
            raise
    _safe_metrics(_metrics.interval, "storage.index.writes", 1)
    return {"task_id": task_id, "kind": kind, "generation": generation,
            "files": len(files)}


def record_artifact_manifest(task_dir: Path | str,
                             manifest: Mapping[str, Any]) -> Dict[str, Any]:
    """Index the built final artifacts described by ``artifacts.build``."""
    task_path = Path(task_dir)
    task_id = str(manifest.get("task_id") or task_path.name)
    generation = str(manifest.get("generation") or "live")
    rows = manifest.get("artifacts") if isinstance(manifest.get("artifacts"), list) else []
    now = _now()
    with _connect(task_path) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO tasks (task_id, updated_at) VALUES (?, ?) "
                "ON CONFLICT(task_id) DO UPDATE SET updated_at=excluded.updated_at",
                (task_id, now))
            conn.execute(
                "UPDATE tasks SET artifact_generation = ? WHERE task_id = ?",
                (generation, task_id))
            conn.execute("DELETE FROM artifacts WHERE task_id = ? AND kind = 'final_artifact'",
                         (task_id,))
            for row in rows:
                if not isinstance(row, Mapping):
                    continue
                if str(row.get("status") or "") != "built":
                    continue
                sha = str(row.get("sha256") or "")
                conn.execute(
                    "INSERT INTO artifacts (task_id, kind, name, generation, sha256, "
                    "cas_digest, size, path, updated_at) VALUES (?, 'final_artifact', ?, ?, ?, ?, ?, ?, ?)",
                    (task_id, str(row.get("id") or row.get("filename") or sha),
                     generation, sha, str(row.get("cas_sha256") or sha),
                     int(row.get("bytes") or 0), str(row.get("path") or ""), now))
            conn.commit()
        except Exception:
            conn.rollback()
            _safe_metrics(_metrics.counter, "storage", "index.errors", 1)
            raise
    _safe_metrics(_metrics.interval, "storage.index.writes", 1)
    _refresh_counts(task_path)
    return {"task_id": task_id, "artifacts": len(rows)}


def record_task_state(task_dir: Path | str, state: Mapping[str, Any]) -> None:
    """Update the task projection from a session state without a generation."""
    task_path = Path(task_dir)
    task_id = str(state.get("task_id") or task_path.name)
    with _connect(task_path) as conn:
        conn.execute(
            "INSERT INTO tasks (task_id, question, phase, run_state, updated_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(task_id) DO UPDATE SET "
            "question=CASE WHEN excluded.question != '' THEN excluded.question ELSE tasks.question END, "
            "phase=CASE WHEN excluded.phase != '' THEN excluded.phase ELSE tasks.phase END, "
            "run_state=CASE WHEN excluded.run_state != '' THEN excluded.run_state ELSE tasks.run_state END, "
            "updated_at=excluded.updated_at",
            (task_id, str(state.get("question") or ""), str(state.get("phase") or ""),
             str(state.get("run_state") or ""), _now()))
        conn.commit()
    _safe_metrics(_metrics.interval, "storage.index.writes", 1)
    _refresh_counts(task_path)


def _refresh_counts(target: Path | str) -> None:
    try:
        rows = stats(target)
        _safe_metrics(_metrics.gauge, "storage.index.tasks", rows["tasks"])
        _safe_metrics(_metrics.gauge, "storage.index.artifacts", rows["artifacts"])
    except Exception:
        pass


def stats(target: Path | str) -> Dict[str, int]:
    with _connect(target) as conn:
        tasks = int(conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0])
        generations = int(conn.execute("SELECT COUNT(*) FROM generations").fetchone()[0])
        artifacts = int(conn.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0])
    _safe_metrics(_metrics.interval, "storage.index.queries", 1)
    return {"tasks": tasks, "generations": generations, "artifacts": artifacts,
            "path": str(db_path(target))}


def list_tasks(target: Path | str, *, limit: int = 50,
               text: str = "") -> List[Dict[str, Any]]:
    limit = max(1, min(int(limit), 500))
    pattern = "%" + str(text).strip().lower() + "%"
    with _connect(target) as conn:
        if str(text).strip():
            rows = conn.execute(
                "SELECT * FROM tasks WHERE lower(task_id) LIKE ? OR lower(question) LIKE ? "
                "ORDER BY updated_at DESC, task_id DESC LIMIT ?",
                (pattern, pattern, limit)).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY updated_at DESC, task_id DESC LIMIT ?",
                (limit,)).fetchall()
    _safe_metrics(_metrics.interval, "storage.index.queries", 1)
    return [{key: row[key] for key in row.keys()} for row in rows]


def artifacts(target: Path | str, *, task_id: str = "",
              kind: str = "") -> List[Dict[str, Any]]:
    with _connect(target) as conn:
        clauses = []
        args: List[Any] = []
        if task_id:
            clauses.append("task_id = ?")
            args.append(str(task_id))
        if kind:
            clauses.append("kind = ?")
            args.append(str(kind))
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = conn.execute(
            "SELECT * FROM artifacts" + where + " ORDER BY task_id, kind, name",
            tuple(args)).fetchall()
    _safe_metrics(_metrics.interval, "storage.index.queries", 1)
    return [{key: row[key] for key in row.keys()} for row in rows]


def find_by_sha(target: Path | str, sha256: str) -> List[Dict[str, Any]]:
    digest = str(sha256 or "").strip().lower()
    if not digest:
        return []
    with _connect(target) as conn:
        rows = conn.execute(
            "SELECT * FROM artifacts WHERE sha256 = ? OR cas_digest = ? "
            "ORDER BY task_id, kind, name", (digest, digest)).fetchall()
    _safe_metrics(_metrics.interval, "storage.index.queries", 1)
    return [{key: row[key] for key in row.keys()} for row in rows]


def reset(target: Path | str) -> Dict[str, Any]:
    """Clear the projection tables so a rebuild starts from task files."""
    with _connect(target) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            for table in ("artifacts", "generations", "tasks"):
                conn.execute("DELETE FROM " + table)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    _safe_metrics(_metrics.interval, "storage.index.writes", 1)
    return {"reset": True}


def recover(target: Path | str) -> Dict[str, Any]:
    """Detect task rows whose generation directory vanished and report them."""
    missing: List[Dict[str, str]] = []
    base = Path(target)
    with _connect(target) as conn:
        rows = conn.execute(
            "SELECT task_id, kind, generation FROM generations WHERE current = 1"
        ).fetchall()
        for row in rows:
            if base.name == "tasks":
                task_dir = base / row["task_id"]
            elif (base / "tasks").is_dir():
                task_dir = base / "tasks" / row["task_id"]
            elif (base / row["task_id"]).is_dir():
                task_dir = base / row["task_id"]
            else:
                task_dir = base / "tasks" / row["task_id"]
            gen_dir = task_dir / ".generations" / row["kind"] / row["generation"]
            if not gen_dir.exists():
                missing.append({"task_id": row["task_id"], "kind": row["kind"],
                                "generation": row["generation"]})
                conn.execute(
                    "UPDATE generations SET current = 0 WHERE task_id = ? AND kind = ? AND generation = ?",
                    (row["task_id"], row["kind"], row["generation"]))
        conn.commit()
    _safe_metrics(_metrics.counter, "storage", "index.errors", len(missing))
    return {"missing": missing, "checked": len(rows)}


#: Convenience alias for code that reads a state/task directory.
def index_path(target: Path | str) -> Path:
    return db_path(target)
