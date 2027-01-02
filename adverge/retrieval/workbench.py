# adverge/retrieval/workbench.py
"""The research tree and node evidence (PART 373).

The research loop is not an ExecuGraph run. It has its own honest topology:
question -> sub-question -> round -> query -> source. The console draws that
tree instead of borrowing an agent graph it does not have. Ids are stable and
derived from the session file (`q0`, `q0.r1`, `q0.r1.s3`) so a link to a node
survives a re-read and a report can name the node a claim came from.

`tree()` is pure over a session state and its report. `evidence()` returns the
same facts the Evidence drawer prints: the record, the verification block, the
claim whose span names the node, and the trace rows for the queries. Missing
facts are `None` / empty lists with a `missing` note; nothing is invented.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import report as report_mod


def _records(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = [r for r in (state.get("records") or []) if isinstance(r, dict)]
    return rows


def _rounds(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    subs = state.get("sub_questions") or [{"id": "q0", "question": state.get("question"),
                                           "rounds": []}]
    out: List[Dict[str, Any]] = []
    for sub_index, sub in enumerate(subs):
        qid = str(sub.get("id") or "q%d" % sub_index)
        for rd in sub.get("rounds") or []:
            if not isinstance(rd, dict):
                continue
            out.append({"qid": qid, "question": str(sub.get("question") or ""),
                        "round": int(rd.get("round") or 0),
                        "status": str(rd.get("status") or "unknown"),
                        "queries": list(rd.get("queries") or []),
                        # PART 487: rounds store identities; resolve them here so
                        # every existing reader still sees full records.
                        "records": _resolve_round(state, rd),
                        "contradicts": bool(rd.get("contradicts"))})
    return out


def _resolve_round(state: Dict[str, Any],
                   row: Dict[str, Any]) -> List[Dict[str, Any]]:
    from adverge.retrieval.session import resolve_round_records

    return resolve_round_records(state, row)


def tree(state: Dict[str, Any], task_dir: Optional[Path | str] = None) -> Dict[str, Any]:
    """The run as a tree of first-class nodes. Pure and deterministic."""
    records = _records(state)
    rounds = _rounds(state)
    nodes: List[Dict[str, Any]] = []
    root = {
        "id": "root", "kind": "question", "parent": None,
        "label": str(state.get("question") or "Untitled question"),
        "status": str(state.get("phase") or "absent"),
        "detail": {"category": state.get("category"),
                   "plan_version": state.get("plan_version"),
                   "run_mode": state.get("run_mode"),
                   "source_types": state.get("source_types")},
    }
    nodes.append(root)
    seen_round = set()
    for row in rounds:
        node_id = "%s.r%d" % (row["qid"], row["round"])
        if node_id in seen_round:
            continue
        seen_round.add(node_id)
        nodes.append({
            "id": node_id, "kind": "round", "parent": "root",
            "label": "Round %d · %s" % (row["round"], row["status"]),
            "status": row["status"],
            "detail": {"queries": row["queries"],
                       "contradicts": row["contradicts"],
                       "records": len(row["records"])},
        })
        for index, rec in enumerate(row["records"]):
            if not isinstance(rec, dict):
                continue
            rid = str(rec.get("id") or "record")
            source_node = "%s.s%d" % (node_id, index + 1)
            nodes.append({
                "id": source_node, "kind": "source", "parent": node_id,
                "label": str(rec.get("title") or rid),
                "status": str(rec.get("verdict") or "unknown"),
                "detail": {"source_id": rid,
                           "url": rec.get("url") or "",
                           "evidence_level": rec.get("evidence_level"),
                           "retracted": rec.get("retracted"),
                           "authority": rec.get("authority")},
            })
    # Records that arrived outside a round (resume, identity merge) still get a
    # node under the root, so no evidence is invisible in the tree.
    placed = {n["detail"].get("source_id") for n in nodes if n["kind"] == "source"}
    for index, rec in enumerate(records):
        rid = str(rec.get("id") or "")
        if not rid or rid in placed:
            continue
        nodes.append({
            "id": "root.s%d" % (index + 1), "kind": "source", "parent": "root",
            "label": str(rec.get("title") or rid),
            "status": str(rec.get("verdict") or "unknown"),
            "detail": {"source_id": rid, "url": rec.get("url") or "",
                       "evidence_level": rec.get("evidence_level"),
                       "retracted": rec.get("retracted"),
                       "authority": rec.get("authority")},
        })
    report = report_mod.load_report(task_dir) if task_dir else None
    if report:
        for claim in report.get("claim_source_map") or []:
            nodes.append({
                "id": "claim:" + str(claim.get("claim_id")), "kind": "claim",
                "parent": "root",
                "label": str(claim.get("text") or "")[:120],
                "status": str(claim.get("verification_status") or "unverified"),
                "detail": {"claim_id": claim.get("claim_id"),
                           "source_id": claim.get("source_id"),
                           "source_number": claim.get("source_number")},
            })
    return {"schema_version": 1, "task_id": state.get("task_id"),
            "phase": state.get("phase"),
            "root": "root", "nodes": nodes,
            "counts": {"nodes": len(nodes),
                       "records": len(records),
                       "rounds": len(seen_round)}}


def node_evidence(task_dir: Path | str, state: Dict[str, Any],
                  node_id: str) -> Dict[str, Any]:
    """Everything the drawer prints for one node. Missing facts are named."""
    task_dir = Path(task_dir)
    records = {str(r.get("id")): r for r in _records(state) if r.get("id")}
    payload: Dict[str, Any] = {
        "schema_version": 1, "task_id": state.get("task_id"),
        "node_id": node_id, "missing": [],
        "record": None, "claim": None, "verification": None,
        "trace": [], "artifacts": {},
    }
    rid = ""
    if node_id == "root":
        payload["kind"] = "question"
    elif node_id.startswith("claim:"):
        claim = report_mod.find_claim(task_dir, node_id.split(":", 1)[1])
        payload["kind"] = "claim"
        payload["claim"] = claim
        if claim:
            rid = str(claim.get("source_id") or "")
        else:
            payload["missing"].append("claim")
    elif ".r" in node_id and ".s" not in node_id:
        payload["kind"] = "round"
    else:
        payload["kind"] = "source"
        parts = node_id.rsplit(".s", 1)
        if len(parts) == 2 and parts[1].isdigit():
            index = int(parts[1]) - 1
            for row in _rounds(state):
                if ("%s.r%d" % (row["qid"], row["round"])) == parts[0]:
                    if 0 <= index < len(row["records"]):
                        rid = str((row["records"][index] or {}).get("id") or "")
                    break
        if not rid:
            # A root-level record node: `root.sN`. Root records are those the
            # round structure does not already own, in session order.
            if node_id.startswith("root.s"):
                in_rounds = {str((rec or {}).get("id") or "")
                             for row in _rounds(state) for rec in row["records"]}
                loose = [r for r in _records(state)
                         if str(r.get("id") or "") not in in_rounds]
                index = int(node_id.rsplit(".s", 1)[1]) - 1
                if 0 <= index < len(loose):
                    rid = str(loose[index].get("id") or "")
    if rid:
        payload["record"] = records.get(rid)
        if payload["record"] is None:
            payload["missing"].append("record")
    report = report_mod.ensure_report(task_dir)
    payload["verification"] = report
    if report is None:
        payload["missing"].append("verification_result")
    trace_path = task_dir / "retrieval_trace.jsonl"
    if trace_path.exists():
        try:
            lines = trace_path.read_text(encoding="utf-8", errors="replace").splitlines()
            payload["trace"] = [json.loads(line) for line in lines[-40:]
                                if line.strip()]
        except (OSError, ValueError):
            payload["missing"].append("trace")
    else:
        payload["missing"].append("trace")
    for name in ("report.md", "report.json", "claims.json",
                 "verification_result.json", "run.log"):
        path = task_dir / name
        if path.exists():
            payload["artifacts"][name] = {"bytes": path.stat().st_size}
    return payload


def gaps(state: Dict[str, Any], task_dir: Path | str) -> List[Dict[str, Any]]:
    report = report_mod.ensure_report(task_dir)
    if report:
        return list(report.get("gaps") or [])
    return [{"id": "report_missing",
             "text": "No report was written for this run yet."}]
