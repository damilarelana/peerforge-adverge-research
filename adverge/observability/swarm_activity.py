#!/usr/bin/env python3
"""Bounded, read-only projection for the console's Swarm Activity view.

The view has two questions to answer from records that already exist on disk:

* what did the whole team do — which agent worked in which phase, with what
  outcome and effect count — and
* what did each individual agent do — its state, phases, invocations and the
  recorded attempt history.

Sources are the task's own artifacts, never a second ledger: ``result.json``
(attempts, members, plan, winner), ``activation.json``, ``mode_handoff.json``,
``invocations/*/start.json|summary.json|handoff.json``,
``ledger/agent_membership.jsonl``, ``session.jsonl`` (phase records),
``runtime/events.jsonl`` (live units) and ``swarm_graph.json`` (overlap links).
Missing or malformed files are reported in ``unreadable`` and never turned into
a zero; every list is bounded.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from adverge.observability.swarm_map import (
    _task_candidates,
    _status as _unit_status,
)

MAX_INVOCATIONS = 512
MAX_ATTEMPTS = 512
MAX_EVENTS = 600
MAX_UNITS = 128
MAX_AGENTS = 64
MAX_FLOWS = 256
MAX_LINKS = 200
MAX_TEXT = 160
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_JSONL_BYTES = 4 * 1024 * 1024

_ACTIVITY_FILES = (
    "result.json",
    "activation.json",
    "mode_handoff.json",
    "swarm_graph.json",
    "seq.json",
    "seq/handoff.json",
    "phases/report.json",
    "ledger/agent_membership.jsonl",
    "session.jsonl",
    "runtime/events.jsonl",
)


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or "")[:limit]


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not (number == number) or number in (float("inf"), float("-inf")):
        return None
    return number


def _int(value: Any) -> Optional[int]:
    number = _num(value)
    return int(number) if number is not None else None


def _iso_epoch(value: Any) -> Optional[float]:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def _read_json(path: Path, unreadable: List[Dict[str, str]], source: str) -> Optional[dict]:
    try:
        if not path.exists():
            return None
        if path.stat().st_size > MAX_JSON_BYTES:
            unreadable.append({"source": source, "reason": "file is larger than %d bytes" % MAX_JSON_BYTES})
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        unreadable.append({"source": source, "reason": "cannot read: %s" % _text(exc)})
        return None
    except (ValueError, TypeError) as exc:
        unreadable.append({"source": source, "reason": "not valid JSON: %s" % _text(exc)})
        return None
    if not isinstance(data, dict):
        unreadable.append({"source": source, "reason": "not an object"})
        return None
    return data


def _read_jsonl(path: Path, unreadable: List[Dict[str, str]], source: str,
                limit: int) -> List[dict]:
    rows: List[dict] = []
    if not path.is_file():
        return rows
    try:
        size = path.stat().st_size
        if size > MAX_JSONL_BYTES:
            unreadable.append({"source": source, "reason": "file is larger than %d bytes" % MAX_JSONL_BYTES})
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for index, line in enumerate(handle):
                if index >= limit:
                    break
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped)
                except (ValueError, TypeError):
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError as exc:
        unreadable.append({"source": source, "reason": "cannot read: %s" % _text(exc)})
    return rows


def _activity_task_candidates(root: Path) -> List[Tuple[float, str, Path]]:
    base = _task_candidates(root)
    seen = {name for _stamp, name, _path in base}
    rows = list(base)
    try:
        entries = sorted(root.iterdir())
    except OSError:
        return rows
    for entry in entries:
        if not entry.is_dir() or entry.name in seen:
            continue
        stamps: List[float] = []
        for relative in _ACTIVITY_FILES:
            candidate = entry / relative
            if candidate.is_file():
                try:
                    stamps.append(candidate.stat().st_mtime)
                except OSError:
                    stamps.append(0.0)
        invocations = entry / "invocations"
        if invocations.is_dir():
            try:
                stamps.append(invocations.stat().st_mtime)
            except OSError:
                stamps.append(0.0)
        try:
            pattern_reports = sorted((entry / "pattern").glob("*/report.json"))[:8]
        except OSError:
            pattern_reports = []
        for report in pattern_reports:
            try:
                stamps.append(report.stat().st_mtime)
            except OSError:
                stamps.append(0.0)
        if stamps:
            rows.append((max(stamps), entry.name, entry))
    rows.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return rows


def _outcome(status: Any, ok: Any) -> str:
    if ok is False:
        return "failed"
    text = str(status or "").strip().lower()
    if text in ("failed", "error", "stalled", "timeout", "cancelled", "killed",
                "aborted"):
        return "failed"
    if ok is True or text in ("ok", "completed", "complete", "spawned", "succeeded",
                              "success", "ready", "done", "passed", "accepted",
                              "no_change", "rejected_regression", "landed"):
        return "ok"
    return "unknown"


def _decision_outcome(row: dict) -> Tuple[Optional[bool], str]:
    decision = str(row.get("decision") or "").strip().lower()
    status = row.get("status")
    error = row.get("error")
    if decision == "failed" or error:
        return False, "failed"
    if decision in ("accepted", "no_change", "rejected_regression", "landed"):
        return True, "ok"
    if row.get("ok") is True or row.get("ok") is False:
        ok = bool(row.get("ok"))
        return ok, "ok" if ok else "failed"
    if status in (None, ""):
        return None, "unknown"
    outcome = _outcome(status, None)
    return (True if outcome == "ok" else False if outcome == "failed" else None,
            outcome)


def _effect_ts(handoff: Any) -> Optional[float]:
    if not isinstance(handoff, dict):
        return None
    stamps: List[float] = []
    finished = _iso_epoch(handoff.get("finished_at"))
    if finished is not None:
        stamps.append(finished)
    for effect in handoff.get("effects") or []:
        if not isinstance(effect, dict):
            continue
        stamp = _num(effect.get("ts")) or _iso_epoch(effect.get("at"))
        if stamp is not None:
            stamps.append(stamp)
    return max(stamps) if stamps else None


def _invocation_dirs(task_dir: Path) -> List[Path]:
    """Find invocation folders for any mode layout, bounded in depth and count.

    Convergence writes ``<task>/invocations``; phased writes under
    ``<task>/phases/attempt-NN/<phase>/.../<role>/invocations``; pattern runs
    under ``<task>/pattern/<pattern>/<step>/<role>/invocations``; the chain
    under ``<task>/seq/invocations``. Future modes that follow the same
    InvocationScope convention are discovered without a per-mode branch.
    """
    found: List[Path] = []
    base_depth = len(task_dir.parts)
    try:
        walk = os.walk(task_dir)
        for current, dirs, _files in walk:
            current_path = Path(current)
            if len(current_path.parts) - base_depth > 7:
                dirs[:] = []
                continue
            if "invocations" in dirs:
                found.append(current_path / "invocations")
                dirs.remove("invocations")
                if len(found) >= 64:
                    break
    except OSError:
        return found
    return sorted(found)


def _read_invocations(task_dir: Path, unreadable: List[Dict[str, str]]
                      ) -> Tuple[List[dict], bool]:
    rows: List[dict] = []
    folders = _invocation_dirs(task_dir)
    if not folders:
        return rows, False
    truncated = len(folders) > 8
    total_dirs = 0
    for folder in folders[:8]:
        if not folder.is_dir():
            continue
        try:
            dirs = sorted((entry for entry in folder.iterdir() if entry.is_dir()),
                          key=lambda entry: entry.name)
        except OSError as exc:
            unreadable.append({"source": str(folder.relative_to(task_dir)),
                               "reason": _text(exc)})
            continue
        total_dirs += len(dirs)
        if total_dirs > MAX_INVOCATIONS:
            truncated = True
        for entry in dirs:
            if len(rows) >= MAX_INVOCATIONS:
                truncated = True
                break
            invocation_id = entry.name
            start = _read_json(entry / "start.json", unreadable,
                               "invocations/%s/start.json" % invocation_id)
            summary = _read_json(entry / "summary.json", unreadable,
                                 "invocations/%s/summary.json" % invocation_id)
            handoff = _read_json(entry / "handoff.json", unreadable,
                                 "invocations/%s/handoff.json" % invocation_id)
            if start is None and summary is None and handoff is None:
                continue
            start = start or {}
            summary = summary or {}
            handoff = handoff or {}
            harness = _text(start.get("harness") or summary.get("harness") or
                            handoff.get("harness") or "", 80)
            phase = _text(start.get("phase") or summary.get("phase") or
                          handoff.get("phase") or "unknown", 80)
            # Phased/pattern invocations record a generic harness name; the
            # role folder above the invocations directory is the agent identity.
            parent = folder.parent
            if (not harness or harness in ("phased", "pattern")) and parent.name \
                    not in ("", "seq", task_dir.name):
                harness = _text(parent.name, 80) or harness
            if not harness:
                parts = invocation_id.split(".")
                harness = _text(parts[1] if len(parts) > 2 else invocation_id, 80)
            started_at = _num(start.get("started_at"))
            ended_at = _effect_ts(handoff)
            if ended_at is None and started_at is not None:
                # No explicit completion stamp: do not guess a duration.
                ended_at = None
            status = _text(summary.get("status") or handoff.get("status") or "", 60)
            ok_value = summary.get("ok")
            ok = bool(ok_value) if isinstance(ok_value, bool) else None
            outcome = _outcome(status, ok_value)
            rows.append({
                "id": _text(summary.get("invocation_id") or start.get("invocation_id") or invocation_id, 140),
                "agent": harness or "unknown",
                "phase": phase,
                "role": _text(parent.name, 80) if parent.name not in ("", "seq", task_dir.name) else "",
                "status": status or outcome,
                "outcome": outcome,
                "ok": ok,
                "started_at": started_at,
                "ended_at": ended_at,
                "effects": _int(summary.get("effects") if "effects" in summary else handoff.get("effects")),
                "observations": _int(summary.get("observations")),
                "reason": _text(summary.get("reason") or handoff.get("error") or "", MAX_TEXT),
                "stalled": bool(summary.get("stalled")) if "stalled" in summary else False,
            })
    rows.sort(key=lambda row: (row["started_at"] is None,
                               row["started_at"] if row["started_at"] is not None else 0.0,
                               row["id"]))
    return rows[:MAX_INVOCATIONS], truncated


def _read_attempt_row(row: dict, *, phase_key: str = "") -> Optional[dict]:
    if not isinstance(row, dict):
        return None
    agent = _text(row.get("agent") or row.get("harness") or row.get("role")
                  or row.get("name") or "", 80)
    if not agent:
        return None
    phase = _text(row.get("phase") or row.get("kind") or row.get("step")
                  or row.get("role") or phase_key or "unknown", 80)
    ok_value = row.get("ok")
    ok = bool(ok_value) if isinstance(ok_value, bool) else None
    outcome = _outcome(row.get("status"), ok_value)
    if outcome == "unknown":
        ok2, outcome = _decision_outcome(row)
        if ok2 is not None and ok is None:
            ok = ok2
    round_value = row.get("round")
    if round_value is None:
        round_value = row.get("round_index")
    attempt = row.get("attempt")
    return {
        "agent": agent,
        "phase": phase,
        "role": _text(row.get("role") or "", 80),
        "kind": _text(row.get("kind") or "", 80),
        "round": _int(round_value),
        "attempt": _int(attempt),
        "ok": ok,
        "outcome": outcome,
    }


def _read_attempts(result: Optional[dict]) -> Tuple[List[dict], bool]:
    """Normalize per-agent work records from every mode's recorded shape.

    Recognised records, in precedence order: ``agent_attempts`` (engine and
    task-tree), ``phase_calls`` (phased, flat or grouped by phase), ``steps``
    (sequential chain), and ``calls`` (pattern report or task-tree calls).
    Each normalized row carries the same agent/phase/outcome shape, so the view
    does not depend on which swarm mode produced the task.
    """
    rows: List[dict] = []
    if not isinstance(result, dict):
        return rows, False
    truncated = False

    raw = result.get("agent_attempts")
    if isinstance(raw, list) and raw:
        truncated = len(raw) > MAX_ATTEMPTS
        for row in raw[:MAX_ATTEMPTS]:
            normalized = _read_attempt_row(row)
            if normalized is not None:
                rows.append(normalized)
        return rows, truncated

    phase_calls = result.get("phase_calls")
    if not phase_calls and isinstance(result.get("phased"), dict):
        phase_calls = result["phased"].get("phase_calls")
    if isinstance(phase_calls, dict):
        flat: List[Tuple[str, dict]] = []
        for key in phase_calls:
            group = phase_calls.get(key)
            if isinstance(group, list):
                flat.extend((str(key), row) for row in group if isinstance(row, dict))
        truncated = len(flat) > MAX_ATTEMPTS
        for key, row in flat[:MAX_ATTEMPTS]:
            normalized = _read_attempt_row(row, phase_key=key)
            if normalized is not None:
                rows.append(normalized)
        if rows:
            return rows, truncated
    elif isinstance(phase_calls, list):
        truncated = len(phase_calls) > MAX_ATTEMPTS
        for row in phase_calls[:MAX_ATTEMPTS]:
            normalized = _read_attempt_row(row)
            if normalized is not None:
                rows.append(normalized)
        if rows:
            return rows, truncated

    steps = result.get("steps")
    if isinstance(steps, list) and steps:
        truncated = len(steps) > MAX_ATTEMPTS
        for index, row in enumerate(steps[:MAX_ATTEMPTS], 1):
            if not isinstance(row, dict):
                continue
            item = dict(row)
            number = _int(row.get("n")) or index
            item.setdefault("phase", "step-%02d" % number)
            normalized = _read_attempt_row(item)
            if normalized is not None:
                rows.append(normalized)
        if rows:
            return rows, truncated

    calls = result.get("calls")
    if not calls and isinstance(result.get("phased"), dict):
        calls = result["phased"].get("calls")
    if isinstance(calls, list) and calls:
        truncated = len(calls) > MAX_ATTEMPTS
        for row in calls[:MAX_ATTEMPTS]:
            normalized = _read_attempt_row(row)
            if normalized is not None:
                rows.append(normalized)
        return rows, truncated

    return rows, truncated


def _read_activity_doc(task_dir: Path, unreadable: List[Dict[str, str]]
                       ) -> Tuple[Optional[dict], str]:
    """Read the run record, falling back to mode-specific report artifacts.

    Convergence/engine, sequential and task-tree write ``result.json``.  Phased
    (general or pattern) may predate that and only have ``phases/report.json``
    or ``pattern/<id>/report.json``; reading those keeps the visualization
    working across modes without a mode-specific frontend branch.
    """
    result = _read_json(task_dir / "result.json", unreadable, "result.json")
    if result is not None:
        return result, "result.json"
    candidates: List[Tuple[str, Path]] = [("phases/report.json",
                                            task_dir / "phases" / "report.json")]
    try:
        for path in sorted((task_dir / "pattern").glob("*/report.json"))[:8]:
            candidates.append((str(path.relative_to(task_dir)), path))
    except OSError:
        pass
    if (task_dir / "seq.json").is_file():
        candidates.append(("seq/handoff.json", task_dir / "seq" / "handoff.json"))
    for source, path in candidates:
        if not path.is_file():
            continue
        doc = _read_json(path, unreadable, source)
        if doc is None:
            continue
        if source == "phases/report.json":
            doc.setdefault("mode", "swarm_phased")
        elif source.startswith("pattern/"):
            doc.setdefault("mode", "swarm_phased")
            doc.setdefault("_pattern_report", True)
        elif source == "seq/handoff.json":
            seq = _read_json(task_dir / "seq.json", unreadable, "seq.json") or {}
            merged = dict(seq)
            merged.update(doc)
            merged.setdefault("mode", "swarm_sequential")
            doc = merged
        return doc, source
    return None, ""


def _read_membership(task_dir: Path, unreadable: List[Dict[str, str]]
                     ) -> Tuple[List[dict], Dict[str, dict]]:
    source = "ledger/agent_membership.jsonl"
    path = task_dir / source
    rows = _read_jsonl(path, unreadable, source, 4000)
    timeline: List[dict] = []
    latest: Dict[str, dict] = {}
    for row in rows[-MAX_EVENTS:]:
        harness = _text(row.get("harness") or row.get("agent") or "", 80)
        if not harness:
            continue
        at = _num(row.get("ts")) or _iso_epoch(row.get("at"))
        state = _text(row.get("state") or row.get("event") or "", 60)
        record = {
            "at": at,
            "agent": harness,
            "state": state,
            "event": _text(row.get("event") or "", 80),
            "cause": _text(row.get("cause") or "", 80),
            "round": _int(row.get("round")),
            "phase": _text(row.get("phase") or "", 80),
            "llm": _text(row.get("llm") or "", 80),
        }
        timeline.append(record)
        previous = latest.get(harness)
        if previous is None or (at is not None and (previous.get("at") is None or at >= previous["at"])):
            latest[harness] = record
    return timeline, latest


def _read_phase_events(task_dir: Path, unreadable: List[Dict[str, str]]) -> List[dict]:
    source = "session.jsonl"
    rows = _read_jsonl(task_dir / source, unreadable, source, 2000)
    events: List[dict] = []
    for row in rows[-MAX_EVENTS:]:
        if str(row.get("type") or "") != "phase":
            continue
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        at = _iso_epoch(row.get("timestamp"))
        events.append({
            "at": at,
            "kind": "phase",
            "agent": "",
            "phase": "",
            "state": "",
            "label": _text(payload.get("name") or payload.get("phase") or "phase", 80),
            "detail": _text(payload.get("status") or payload.get("mode") or "", MAX_TEXT),
        })
    return events


def _read_graph(task_dir: Path, unreadable: List[Dict[str, str]]
                ) -> Tuple[dict, List[dict]]:
    source = "swarm_graph.json"
    graph = _read_json(task_dir / source, unreadable, source)
    if not graph:
        return {"nodes": 0, "edges": 0, "clusters": 0}, []
    node_agent: Dict[str, str] = {}
    nodes = graph.get("nodes") if isinstance(graph.get("nodes"), list) else []
    for node in nodes[:MAX_AGENTS * 8]:
        if not isinstance(node, dict):
            continue
        node_id = _text(node.get("id") or node.get("node_id") or "", 100)
        agent = _text(node.get("agent_id") or node.get("agent") or "", 80)
        if node_id and agent:
            node_agent[node_id] = agent
    links: Dict[Tuple[str, str], dict] = {}
    edges = graph.get("edges") if isinstance(graph.get("edges"), list) else []
    for edge in edges[:MAX_LINKS * 4]:
        if not isinstance(edge, dict):
            continue
        source_agent = node_agent.get(_text(edge.get("source") or edge.get("from") or "", 100))
        target_agent = node_agent.get(_text(edge.get("target") or edge.get("to") or "", 100))
        if not source_agent or not target_agent or source_agent == target_agent:
            continue
        key = tuple(sorted((source_agent, target_agent)))
        bucket = links.get(key)
        if bucket is None:
            bucket = {"source": key[0], "target": key[1], "count": 0, "labels": []}
            links[key] = bucket
        bucket["count"] += 1
        label = _text(edge.get("label") or "", 80)
        if label and label not in bucket["labels"] and len(bucket["labels"]) < 8:
            bucket["labels"].append(label)
    link_rows = sorted(links.values(), key=lambda row: (-row["count"], row["source"], row["target"]))
    return {
        "nodes": min(len(nodes), MAX_AGENTS * 8),
        "edges": min(len(edges), MAX_LINKS * 4),
        "clusters": len(graph.get("clusters") or []) if isinstance(graph.get("clusters"), list) else 0,
    }, link_rows[:MAX_LINKS]


def _read_units(task_dir: Path) -> Tuple[List[dict], int]:
    path = task_dir / "runtime" / "events.jsonl"
    if not path.is_file():
        return [], 0
    try:
        from adverge.orchestration.runtime import snapshot_from_events
        snapshot = snapshot_from_events(path)
    except Exception:  # noqa: BLE001 - a projection must not raise
        return [], 0
    raw = snapshot.get("units") if isinstance(snapshot, dict) else []
    units: List[dict] = []
    for row in (raw or [])[:MAX_UNITS]:
        if not isinstance(row, dict):
            continue
        units.append({
            "id": _text(row.get("id") or "", 100),
            "kind": _text(row.get("kind") or "", 40),
            "owner": _text(row.get("owner") or "", 100),
            "label": _text(row.get("label") or row.get("id") or "", 120),
            "state": _unit_status(row.get("state")),
            "progress": _text(row.get("progress") or "", MAX_TEXT),
            "elapsed_s": _num(row.get("elapsed_s")),
            "error": _text(row.get("error") or "", MAX_TEXT),
            "detail": _text(row.get("detail") or "", MAX_TEXT),
        })
    live = snapshot.get("live") if isinstance(snapshot, dict) else 0
    return units, int(live) if isinstance(live, (int, float)) else 0


def build_swarm_activity(tasks_root: Path | str, task_id: Optional[str] = None) -> Dict[str, Any]:
    """Project bounded per-agent and system-wide activity for one task."""
    root = Path(tasks_root)
    empty: Dict[str, Any] = {
        "available": False,
        "task_id": None,
        "mode": "",
        "status": "",
        "verdict": "",
        "run_class": "",
        "activity_source": "none",
        "record_source": "",
        "stage_label": "phases",
        "stage_label_singular": "phase",
        "window": {"start": None, "end": None, "duration_s": None},
        "summary": {},
        "agents": [],
        "invocations": [],
        "phases": [],
        "flows": [],
        "links": [],
        "units": [],
        "events": [],
        "graph": {"nodes": 0, "edges": 0, "clusters": 0},
        "truncated": False,
        "unreadable": [],
        "detail": "",
    }
    if not root.is_dir():
        empty["detail"] = "no task directory at %s" % root
        return empty

    task_dir: Optional[Path] = None
    chosen = ""
    if task_id:
        candidate = root / str(task_id)
        if candidate.is_dir():
            task_dir = candidate
            chosen = str(task_id)
    else:
        candidates = _activity_task_candidates(root)
        if candidates:
            _stamp, chosen, task_dir = candidates[0]
    if task_dir is None:
        empty["detail"] = "no task with swarm activity records"
        return empty

    unreadable: List[Dict[str, str]] = []
    truncated = False

    result, record_source = _read_activity_doc(task_dir, unreadable)
    activation = _read_json(task_dir / "activation.json", unreadable, "activation.json")
    handoff = _read_json(task_dir / "mode_handoff.json", unreadable, "mode_handoff.json")

    invocation_rows, inv_truncated = _read_invocations(task_dir, unreadable)
    truncated = truncated or inv_truncated
    attempt_rows, att_truncated = _read_attempts(result)
    truncated = truncated or att_truncated

    # The sequential chain records each step's order in result.json/handoff.json
    # while its InvocationScope uses the generic phase "sequential_step". Name
    # the step when both are present so the stage axis is meaningful.
    if isinstance(result, dict) and result.get("mode") == "swarm_sequential":
        step_numbers: Dict[str, int] = {}
        for index, step in enumerate(result.get("steps") or [], 1):
            if not isinstance(step, dict):
                continue
            name = _text(step.get("harness") or step.get("agent") or "", 80)
            if name and name not in step_numbers:
                step_numbers[name] = _int(step.get("n")) or index
        for row in invocation_rows:
            if row.get("phase") in ("sequential_step", "unknown", "") \
                    and row.get("agent") in step_numbers:
                row["phase"] = "step-%02d" % step_numbers[row["agent"]]
    membership_events, membership_latest = _read_membership(task_dir, unreadable)
    phase_events = _read_phase_events(task_dir, unreadable)
    graph_stats, graph_links = _read_graph(task_dir, unreadable)
    units, live_units = _read_units(task_dir)

    activity_source = "invocations" if invocation_rows else ("attempts" if attempt_rows else "none")
    activity_rows: Iterable[dict]
    if invocation_rows:
        # Invocations carry timing/effect detail; attempts with no matching
        # invocation (a failed preflight, an uninstrumented mode call) still
        # count as recorded agent/stage work rather than disappearing.
        matched = {(row.get("agent"), row.get("phase")) for row in invocation_rows}
        extra = [row for row in attempt_rows
                 if (row.get("agent"), row.get("phase")) not in matched]
        activity_rows = list(invocation_rows) + extra
    else:
        activity_rows = attempt_rows

    agents: Dict[str, dict] = {}

    def agent(name: str) -> dict:
        value = _text(name, 80) or "unknown"
        entry = agents.get(value)
        if entry is None:
            entry = {
                "agent": value,
                "llm": "",
                "membership_state": "",
                "membership_cause": "",
                "membership_at": None,
                "runtime_state": "",
                "eligible": None,
                "winner": False,
                "invocations": 0,
                "ok": 0,
                "failed": 0,
                "unknown": 0,
                "attempts": 0,
                "attempts_ok": 0,
                "attempts_failed": 0,
                "effects": 0,
                "observations": 0,
                "first_at": None,
                "last_at": None,
                "phases": [],
                "latest": None,
                "records": [],
            }
            agents[value] = entry
        return entry

    def note_phase(entry: dict, phase: str) -> None:
        phase = _text(phase, 80) or "unknown"
        if phase not in entry["phases"] and len(entry["phases"]) < 24:
            entry["phases"].append(phase)

    def note_time(entry: dict, stamp: Optional[float]) -> None:
        if stamp is None:
            return
        if entry["first_at"] is None or stamp < entry["first_at"]:
            entry["first_at"] = stamp
        if entry["last_at"] is None or stamp > entry["last_at"]:
            entry["last_at"] = stamp

    # Activation cells and membership latest establish identity and LLM facts.
    if isinstance(activation, dict):
        cells = activation.get("cells") if isinstance(activation.get("cells"), list) else []
        for cell in cells[:MAX_AGENTS]:
            if not isinstance(cell, dict):
                continue
            name = _text(cell.get("harness") or cell.get("cell_id") or "", 80)
            if not name:
                continue
            entry = agent(name)
            if cell.get("llm"):
                entry["llm"] = _text(cell.get("llm"), 80)
            if cell.get("eligible") is True or cell.get("eligible") is False:
                entry["eligible"] = bool(cell.get("eligible"))
            if cell.get("runtime_state"):
                entry["runtime_state"] = _text(cell.get("runtime_state"), 60)
            frozen = _num(activation.get("frozen_at"))
            note_time(entry, frozen)
    if isinstance(result, dict):
        members = result.get("members") if isinstance(result.get("members"), list) else []
        for member in members[:MAX_AGENTS * 4]:
            if not isinstance(member, dict):
                continue
            name = _text(member.get("harness") or member.get("agent") or "", 80)
            if not name:
                continue
            entry = agent(name)
            if member.get("llm"):
                entry["llm"] = _text(member.get("llm"), 80)
            if not entry["membership_state"]:
                entry["membership_state"] = _text(member.get("state") or "", 60)
                entry["membership_cause"] = _text(member.get("cause") or "", 80)
                entry["membership_at"] = _num(member.get("decided_at"))
            note_time(entry, _num(member.get("decided_at")))

    for name, record in membership_latest.items():
        entry = agent(name)
        entry["membership_state"] = _text(record.get("state") or "", 60)
        entry["membership_cause"] = _text(record.get("cause") or "", 80)
        entry["membership_at"] = record.get("at")
        if record.get("llm") and not entry["llm"]:
            entry["llm"] = record["llm"]
        note_time(entry, record.get("at"))

    # Winner and plan-selected agents are named even with no invocation records.
    if isinstance(result, dict):
        winner = _text(result.get("winner") or "", 80)
        if winner:
            agent(winner)["winner"] = True
        plan = result.get("agent_plan") if isinstance(result.get("agent_plan"), dict) else {}
        for name in plan.get("selected") or []:
            if isinstance(name, str) and name:
                agent(name)
        route = result.get("route") if isinstance(result.get("route"), dict) else {}
        answered = route.get("answered_by") if isinstance(route.get("answered_by"), dict) else {}
        for name, llm in answered.items():
            entry = agent(str(name))
            if llm and not entry["llm"]:
                entry["llm"] = _text(llm, 80)
        # Mode-neutral identity fields: task-tree roles/lead/helpers, generic
        # agents lists and sequential step harnesses are named even when the
        # task has no activation snapshot, invocations or attempts.
        roles = result.get("roles") if isinstance(result.get("roles"), dict) else {}
        for name in roles.values():
            if isinstance(name, str) and name:
                agent(name)
        for key in ("lead",):
            value = result.get(key)
            if isinstance(value, str) and value:
                agent(value)
        for key in ("helpers",):
            values = result.get(key)
            if isinstance(values, list):
                for value in values:
                    if isinstance(value, str) and value:
                        agent(value)
        for value in result.get("agents") or []:
            if isinstance(value, str):
                agent(value)
            elif isinstance(value, dict):
                name = value.get("name") or value.get("agent") or value.get("harness")
                if isinstance(name, str) and name:
                    agent(name)
        for step in result.get("steps") or []:
            if isinstance(step, dict):
                name = step.get("harness") or step.get("agent")
                if isinstance(name, str) and name:
                    agent(name)
        phased = result.get("phased") if isinstance(result.get("phased"), dict) else {}
        for call in result.get("calls") or phased.get("calls") or []:
            if isinstance(call, dict):
                name = call.get("agent") or call.get("role") or call.get("harness")
                if isinstance(name, str) and name:
                    agent(name)
        phase_calls = result.get("phase_calls") or phased.get("phase_calls")
        groups = (phase_calls.values() if isinstance(phase_calls, dict)
                  else [phase_calls] if isinstance(phase_calls, list) else [])
        for group in groups:
            if not isinstance(group, list):
                continue
            for call in group:
                if isinstance(call, dict):
                    name = call.get("agent") or call.get("role") or call.get("harness")
                    if isinstance(name, str) and name:
                        agent(name)

    for row in attempt_rows:
        entry = agent(row["agent"])
        entry["attempts"] += 1
        if row["outcome"] == "ok":
            entry["attempts_ok"] += 1
        elif row["outcome"] == "failed":
            entry["attempts_failed"] += 1
        note_phase(entry, row["phase"])
        record = {
            "kind": "attempt",
            "id": "",
            "phase": row["phase"],
            "status": row["outcome"],
            "outcome": row["outcome"],
            "ok": row["ok"],
            "round": row["round"],
            "attempt": row["attempt"],
            "started_at": None,
            "ended_at": None,
            "effects": None,
            "observations": None,
            "reason": "",
        }
        if len(entry["records"]) < 64:
            entry["records"].append(record)

    for row in invocation_rows:
        entry = agent(row["agent"])
        entry["invocations"] += 1
        if row["outcome"] == "ok":
            entry["ok"] += 1
        elif row["outcome"] == "failed":
            entry["failed"] += 1
        else:
            entry["unknown"] += 1
        entry["effects"] += row["effects"] or 0
        entry["observations"] += row["observations"] or 0
        note_phase(entry, row["phase"])
        note_time(entry, row["started_at"])
        note_time(entry, row["ended_at"])
        record = dict(row)
        record["kind"] = "invocation"
        if len(entry["records"]) < 64:
            entry["records"].append(record)
        if row["started_at"] is not None:
            previous = entry["latest"]
            if previous is None or (previous.get("at") is None or row["started_at"] >= previous["at"]):
                entry["latest"] = {
                    "phase": row["phase"],
                    "status": row["status"],
                    "outcome": row["outcome"],
                    "at": row["started_at"],
                    "detail": row["reason"] or (
                        "%s effect%s" % (row["effects"] or 0, "" if row["effects"] == 1 else "s")),
                }

    # Finalize each agent entry with a transparent state precedence.
    agent_rows: List[dict] = []
    for name in sorted(agents):
        entry = agents[name]
        derived_state = "unknown"
        state_source = "none"
        if entry["membership_state"]:
            derived_state = entry["membership_state"]
            state_source = "membership"
        elif entry["runtime_state"]:
            derived_state = entry["runtime_state"]
            state_source = "activation"
        elif entry["failed"] or entry["attempts_failed"]:
            derived_state = "failed"
            state_source = "outcomes"
        elif entry["ok"] or entry["attempts_ok"]:
            derived_state = "completed"
            state_source = "outcomes"
        elif entry["invocations"] or entry["attempts"]:
            derived_state = "recorded"
            state_source = "outcomes"
        entry["state"] = derived_state
        entry["state_source"] = state_source
        entry["duration_s"] = (
            round(entry["last_at"] - entry["first_at"], 3)
            if entry["first_at"] is not None and entry["last_at"] is not None
            else None
        )
        agent_rows.append(entry)
    agent_rows = agent_rows[:MAX_AGENTS]

    phases: Dict[str, dict] = {}

    def phase_entry(name: str) -> dict:
        key = _text(name, 80) or "unknown"
        entry = phases.get(key)
        if entry is None:
            entry = {
                "phase": key,
                "count": 0,
                "ok": 0,
                "failed": 0,
                "unknown": 0,
                "effects": 0,
                "observations": 0,
                "agents": [],
                "first_at": None,
                "last_at": None,
            }
            phases[key] = entry
        return entry

    flows: Dict[Tuple[str, str], dict] = {}

    def flow_entry(name: str, phase: str) -> dict:
        key = (name, phase)
        entry = flows.get(key)
        if entry is None:
            entry = {
                "agent": name,
                "phase": phase,
                "count": 0,
                "ok": 0,
                "failed": 0,
                "effects": 0,
                "observations": 0,
                "first_at": None,
                "last_at": None,
            }
            flows[key] = entry
        return entry

    for row in activity_rows:
        name = _text(row.get("agent") or row.get("harness") or "unknown", 80)
        phase = _text(row.get("phase") or "unknown", 80)
        outcome = row.get("outcome") or _outcome(row.get("status"), row.get("ok"))
        p = phase_entry(phase)
        f = flow_entry(name, phase)
        stamp = row.get("started_at")
        for entry in (p, f):
            entry["count"] += 1
            if outcome == "ok":
                entry["ok"] += 1
            elif outcome == "failed":
                entry["failed"] += 1
            else:
                entry["unknown"] = entry.get("unknown", 0) + 1
            effects = _int(row.get("effects")) or 0
            observations = _int(row.get("observations")) or 0
            entry["effects"] += effects
            entry["observations"] += observations
            if stamp is not None:
                if entry["first_at"] is None or stamp < entry["first_at"]:
                    entry["first_at"] = stamp
                if entry["last_at"] is None or stamp > entry["last_at"]:
                    entry["last_at"] = stamp
        if name not in p["agents"] and len(p["agents"]) < MAX_AGENTS:
            p["agents"].append(name)

    phase_rows = sorted(phases.values(), key=lambda row: (-row["count"], row["phase"]))
    flow_rows = sorted(flows.values(), key=lambda row: (-row["count"], row["agent"], row["phase"]))[:MAX_FLOWS]

    # Timeline events: membership transitions, phase records and invocation starts.
    events: List[dict] = []
    for row in membership_events:
        events.append({
            "at": row.get("at"),
            "kind": "membership",
            "agent": row.get("agent") or "",
            "phase": row.get("phase") or "",
            "state": row.get("state") or "",
            "label": row.get("event") or "membership",
            "detail": row.get("cause") or "",
        })
    events.extend(phase_events)
    for row in invocation_rows:
        if row.get("started_at") is None:
            continue
        events.append({
            "at": row.get("started_at"),
            "kind": "invocation",
            "agent": row.get("agent") or "",
            "phase": row.get("phase") or "",
            "state": row.get("outcome") or "",
            "label": row.get("status") or row.get("outcome") or "invocation",
            "detail": row.get("reason") or "",
        })
    events = [row for row in events if row.get("at") is not None]
    events.sort(key=lambda row: (row.get("at"), row.get("kind", ""), row.get("agent", ""), row.get("label", "")))
    if len(events) > MAX_EVENTS:
        truncated = True
        events = events[:MAX_EVENTS]

    stamps: List[float] = []
    for row in invocation_rows:
        for key in ("started_at", "ended_at"):
            if row.get(key) is not None:
                stamps.append(row[key])
    for row in membership_events:
        if row.get("at") is not None:
            stamps.append(row["at"])
    for row in phase_events:
        if row.get("at") is not None:
            stamps.append(row["at"])
    for row in agent_rows:
        for key in ("first_at", "last_at"):
            if row.get(key) is not None:
                stamps.append(row[key])
    if isinstance(handoff, dict):
        for key in ("started_at", "finished_at"):
            stamp = _iso_epoch(handoff.get(key))
            if stamp is not None:
                stamps.append(stamp)
    if isinstance(activation, dict):
        frozen = _num(activation.get("frozen_at"))
        if frozen is not None:
            stamps.append(frozen)
    window = {
        "start": min(stamps) if stamps else None,
        "end": max(stamps) if stamps else None,
        "duration_s": round(max(stamps) - min(stamps), 3) if stamps else None,
    }

    result = result if isinstance(result, dict) else {}
    handoff = handoff if isinstance(handoff, dict) else {}
    phased_doc = result.get("phased") if isinstance(result.get("phased"), dict) else {}
    mode = _text(result.get("mode") or handoff.get("mode") or "", 80)
    status = _text(result.get("status") or phased_doc.get("status")
                   or handoff.get("status") or "", 60)
    verdict = _text(result.get("verdict") or phased_doc.get("verdict") or "", 60)
    run_class = _text(result.get("run_class") or "", 80)
    pattern_steps = bool(
        result.get("_pattern_report")
        or (result.get("pattern") and not result.get("phase_calls")
            and not phased_doc.get("phase_calls")))
    if mode == "swarm_sequential" or pattern_steps:
        stage_label, stage_label_singular = "steps", "step"
    else:
        stage_label, stage_label_singular = "phases", "phase"

    summary = {
        "agents": len(agent_rows),
        "active_members": sum(1 for row in agent_rows if row["state"] in ("active", "running")),
        "failed_agents": sum(1 for row in agent_rows if row["state"] in ("failed", "quarantined")),
        "invocations": len(invocation_rows),
        "invocations_ok": sum(1 for row in invocation_rows if row["outcome"] == "ok"),
        "invocations_failed": sum(1 for row in invocation_rows if row["outcome"] == "failed"),
        "attempts": len(attempt_rows),
        "effects": sum(row["effects"] or 0 for row in invocation_rows),
        "observations": sum(row["observations"] or 0 for row in invocation_rows),
        "rounds": _int(result.get("rounds")
                       if result.get("rounds") is not None
                       else phased_doc.get("rounds")),
        "phases": len(phase_rows),
        "units": len(units),
        "live_units": live_units,
    }

    detail = ""
    if not agent_rows:
        detail = "no agent, attempt or invocation records for this task"
    return {
        "available": True,
        "task_id": chosen,
        "mode": mode,
        "status": status,
        "verdict": verdict,
        "run_class": run_class,
        "activity_source": activity_source,
        "record_source": record_source,
        "stage_label": stage_label,
        "stage_label_singular": stage_label_singular,
        "window": window,
        "summary": summary,
        "agents": agent_rows,
        "invocations": invocation_rows,
        "phases": phase_rows,
        "flows": flow_rows,
        "links": graph_links,
        "units": units,
        "events": events,
        "graph": graph_stats,
        "truncated": truncated,
        "unreadable": unreadable,
        "detail": detail,
    }


__all__ = ["build_swarm_activity", "MAX_AGENTS", "MAX_EVENTS", "MAX_FLOWS",
           "MAX_INVOCATIONS", "MAX_UNITS"]
