#!/usr/bin/env python3
"""Bounded, read-only projection for the console's Live Swarm Map.

The map draws the existing run record plus the two artifacts a run already
writes beside it: ``tasks/<id>/swarm_graph.json`` (nodes/edges/clusters) and
``tasks/<id>/runtime/events.jsonl`` (live background units). Nothing here
schedules work, writes state, or invents a status: an absent or malformed
artifact is reported in ``unreadable`` and the projected list stays bounded.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from adverge.observability.run_record import compact

MAX_COMPONENTS = 64
MAX_EDGES = 128
MAX_CLUSTERS = 32
MAX_TEXT = 160
MAX_JSON_BYTES = 2 * 1024 * 1024

_GRAPH_NAME = "swarm_graph.json"
_EVENTS_PARTS = ("runtime", "events.jsonl")
_RESULT_NAME = "result.json"
_REPORT_PARTS = (("phases", "report.json"), ("seq", "handoff.json"))

_RUNTIME_STATES = {
    "queued", "running", "stopping", "completed", "killed", "failed",
    "cancelling", "cancelled", "interrupted", "blocked", "timeout", "partial",
    "unknown",
}


def _text(value: Any) -> str:
    return str(value or "")[:MAX_TEXT]


def _status(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in ("pass", "passed", "ok", "success", "verified"):
        return "completed"
    if text in ("fail", "failed", "error", "rejected"):
        return "failed"
    return text if text in _RUNTIME_STATES else "unknown"


def _verification_status(verification: Any) -> str:
    if not isinstance(verification, dict):
        return "unknown"
    passed = verification.get("passed")
    if isinstance(passed, bool):
        return "completed" if passed else "failed"
    return _status(verification.get("status") or verification.get("verdict"))


def _read_json(path: Path, unreadable: List[Dict[str, str]], source: str) -> Optional[dict]:
    try:
        if path.stat().st_size > MAX_JSON_BYTES:
            unreadable.append({"source": source, "reason": "file is larger than %d bytes" % MAX_JSON_BYTES})
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        unreadable.append({"source": source, "reason": "cannot read: %s" % exc})
        return None
    except (ValueError, TypeError) as exc:
        unreadable.append({"source": source, "reason": "not valid JSON: %s" % exc})
        return None
    if not isinstance(data, dict):
        unreadable.append({"source": source, "reason": "not an object"})
        return None
    return data


def _task_candidates(root: Path) -> List[tuple[float, str, Path]]:
    rows: List[tuple[float, str, Path]] = []
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        stamps: List[float] = []
        for rel in ((_GRAPH_NAME,), _EVENTS_PARTS, (_RESULT_NAME,), *_REPORT_PARTS):
            path = entry.joinpath(*rel)
            if path.is_file():
                try:
                    stamps.append(path.stat().st_mtime)
                except OSError:
                    stamps.append(0.0)
        try:
            for report in sorted((entry / "pattern").glob("*/report.json"))[:8]:
                stamps.append(report.stat().st_mtime)
        except OSError:
            pass
        if stamps:
            rows.append((max(stamps), entry.name, entry))
    rows.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return rows


def build_swarm_map(tasks_root: Path | str, task_id: Optional[str] = None) -> Dict[str, Any]:
    """Project one bounded map payload from the newest task's existing files."""
    root = Path(tasks_root)
    empty: Dict[str, Any] = {
        "available": False, "task_id": None, "phase": None, "run": None,
        "components": [], "edges": [], "clusters": [],
        "counts": {"total": 0, "by_status": {}},
        "truncated": False, "unreadable": [], "detail": "",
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
        candidates = _task_candidates(root)
        if candidates:
            _mtime, chosen, task_dir = candidates[0]
    if task_dir is None:
        empty["detail"] = "no task with swarm_graph.json, runtime/events.jsonl or result.json"
        return empty

    unreadable: List[Dict[str, str]] = []
    truncated = False
    components: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    by_status: Dict[str, int] = {}

    def add_component(component: Dict[str, Any]) -> bool:
        nonlocal truncated
        cid = _text(component.get("id"))
        if not cid or cid in seen_ids:
            return False
        if len(components) >= MAX_COMPONENTS:
            truncated = True
            return False
        component["id"] = cid
        component["label"] = _text(component.get("label") or cid)
        component["status"] = _status(component.get("status"))
        component["kind"] = _text(component.get("kind") or "component")
        component["group"] = _text(component.get("group") or "")
        component["progress"] = _text(component.get("progress") or "")
        component["detail"] = _text(component.get("detail") or "")
        seen_ids.add(cid)
        components.append(component)
        status = component["status"]
        by_status[status] = by_status.get(status, 0) + 1
        return True

    # Runtime events: live units first, bounded by the same component ceiling.
    events_path = task_dir.joinpath(*_EVENTS_PARTS)
    if events_path.is_file():
        try:
            from adverge.orchestration.runtime import snapshot_from_events
            snapshot = snapshot_from_events(events_path)
        except Exception as exc:  # noqa: BLE001 - a projection must not raise
            unreadable.append({"source": "runtime/events.jsonl", "reason": str(exc)[:MAX_TEXT]})
            snapshot = {}
        units = snapshot.get("units") if isinstance(snapshot, dict) else []
        for unit in units or []:
            if not isinstance(unit, dict):
                continue
            label = unit.get("label") or unit.get("id") or unit.get("kind")
            add_component({
                "id": unit.get("id"), "label": label,
                "kind": unit.get("kind") or "component",
                "status": unit.get("state"),
                "progress": unit.get("progress"),
                "detail": unit.get("detail") or unit.get("error"),
            })

    # Swarm graph: one component per recorded node, plus bounded edges.
    graph_path = task_dir / _GRAPH_NAME
    graph: Optional[dict] = None
    if graph_path.is_file():
        graph = _read_json(graph_path, unreadable, _GRAPH_NAME)
    graph_ids: set[str] = set()
    if isinstance(graph, dict):
        nodes = graph.get("nodes")
        if isinstance(nodes, list):
            if len(nodes) > MAX_COMPONENTS:
                truncated = True
            for node in nodes[:MAX_COMPONENTS]:
                if not isinstance(node, dict):
                    continue
                cid = _text(node.get("id"))
                if not cid or cid in seen_ids:
                    continue
                if len(components) >= MAX_COMPONENTS:
                    truncated = True
                    break
                status = _verification_status(node.get("verification"))
                if add_component({
                    "id": cid,
                    "label": node.get("agent_id") or cid,
                    "kind": "agent",
                    "status": status,
                    "group": node.get("cluster_id") or "",
                    "detail": ("degree %s" % node.get("degree")
                               if isinstance(node.get("degree"), int) else ""),
                }):
                    graph_ids.add(cid)

    edges: List[Dict[str, Any]] = []
    if isinstance(graph, dict) and isinstance(graph.get("edges"), list):
        if len(graph["edges"]) > MAX_EDGES:
            truncated = True
        for edge in graph["edges"][:MAX_EDGES]:
            if not isinstance(edge, dict):
                continue
            source = _text(edge.get("source"))
            target = _text(edge.get("target"))
            if source not in graph_ids or target not in graph_ids:
                continue
            edges.append({"source": source, "target": target,
                          "label": _text(edge.get("label"))})

    clusters: List[str] = []
    if isinstance(graph, dict) and isinstance(graph.get("clusters"), list):
        for cluster in graph["clusters"][:MAX_CLUSTERS]:
            if isinstance(cluster, dict) and cluster.get("id"):
                clusters.append(_text(cluster["id"]))

    run_row: Optional[dict] = None
    result_path = task_dir / _RESULT_NAME
    if result_path.is_file():
        result = _read_json(result_path, unreadable, _RESULT_NAME)
        if result is not None:
            try:
                mtime = result_path.stat().st_mtime
            except OSError:
                mtime = 0.0
            run_row = compact(chosen, result, mtime)

    # Modes without a swarm graph or runtime units (task tree, sequential,
    # report-only phased runs) still have agent/stage records. Reuse the
    # bounded activity projection as a fallback so switching swarm mode never
    # leaves the map silently blank when real work is recorded.
    if not components:
        try:
            from adverge.observability.swarm_activity import build_swarm_activity

            activity = build_swarm_activity(root, chosen)
        except Exception as exc:  # noqa: BLE001 - a projection must not raise
            activity = {}
            unreadable.append({"source": "swarm_activity",
                               "reason": str(exc)[:MAX_TEXT]})
        if isinstance(activity, dict) and activity.get("available"):
            for row in (activity.get("agents") or [])[:MAX_COMPONENTS]:
                if not isinstance(row, dict):
                    continue
                state = str(row.get("state") or "unknown")
                status = _status(state)
                name = _text(row.get("agent"))
                if name:
                    add_component({
                        "id": "agent:%s" % name, "label": name,
                        "kind": "agent", "status": status,
                        "group": _text(row.get("state_source") or "activity"),
                        "detail": _text(row.get("llm") or ""),
                    })
            stage_kind = _text(activity.get("stage_label_singular") or "stage")
            for row in (activity.get("phases") or [])[:MAX_CLUSTERS]:
                if not isinstance(row, dict):
                    continue
                name = _text(row.get("phase"))
                if not name:
                    continue
                ok = int(row.get("ok") or 0)
                failed = int(row.get("failed") or 0)
                status = ("completed" if failed == 0 and ok > 0 else
                          "failed" if failed > 0 and ok == 0 else
                          "partial" if failed > 0 else "unknown")
                add_component({
                    "id": "stage:%s" % name, "label": name,
                    "kind": stage_kind, "status": status,
                    "group": "activity",
                    "detail": "%d ok / %d failed" % (ok, failed),
                })
            for flow in (activity.get("flows") or [])[:MAX_EDGES]:
                if not isinstance(flow, dict):
                    continue
                source = "agent:%s" % _text(flow.get("agent"))
                target = "stage:%s" % _text(flow.get("phase"))
                if source not in seen_ids or target not in seen_ids:
                    continue
                if len(edges) >= MAX_EDGES:
                    truncated = True
                    break
                edges.append({
                    "source": source, "target": target,
                    "label": "%d call%s" % (
                        int(flow.get("count") or 0),
                        "" if int(flow.get("count") or 0) == 1 else "s"),
                })
            for row in activity.get("unreadable") or []:
                if row not in unreadable:
                    unreadable.append(row)

    detail = ""
    if not components:
        detail = "no swarm graph nodes, runtime units or agent activity recorded for this task"
    return {
        "available": True,
        "task_id": chosen,
        "phase": _text(graph.get("phase")) if isinstance(graph, dict) and graph.get("phase") else None,
        "run": run_row,
        "components": components,
        "edges": edges,
        "clusters": clusters,
        "counts": {"total": len(components), "by_status": by_status},
        "truncated": truncated,
        "unreadable": unreadable,
        "detail": detail,
    }
