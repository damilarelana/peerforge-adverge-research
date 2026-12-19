#!/usr/bin/env python3
# adverge/core/session_branch.py — v9.6 PART 293 (INV-5139..5145)
"""
Lightweight session branches. Self-contained: pointer + delta, lazy materialize.
INV-5139: branch creation never copies workspace content (pointer + snapshot id).
INV-5140: switching branches atomic w.r.t. active session view file.
INV-5141: branch metadata in adverge/ledger/branches.jsonl (append-only).
INV-5142: diff_against_parent returns bounded message-count/ref delta vs parent.
INV-5143: list_children O(depth); creation cost independent of workspace size.
INV-5144: branches session-scoped; teardown deletes view pointers, never blobs.
INV-5145: max 32 branches per session; 33rd creation rejected (fail-closed).
"""
import json
import time
import hashlib
from pathlib import Path
from typing import Dict, List, Optional

from adverge.paths import state_location

BRANCH_LEDGER = state_location("adverge/ledger/branches.jsonl")
MAX_BRANCHES = 32
MAX_DIFF_REFS = 64
MAX_REF_CHARS = 200


def _branch_id(parent_id: str, label: str, now: float) -> str:
    seed = f"{parent_id}|{label}|{now}".encode("utf-8")
    return "br_" + hashlib.sha256(seed).hexdigest()[:12]


def _bounded_refs(refs) -> List[str]:
    if not isinstance(refs, (list, tuple)):
        return []
    out: List[str] = []
    seen = set()
    for ref in refs:
        if len(out) >= MAX_DIFF_REFS:
            break
        text = str(ref)[:MAX_REF_CHARS]
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def create_branch(parent_id: str, session_id: str, label: str | None = None,
                  now: float | None = None,
                  message_count: int | None = None,
                  refs: list | None = None) -> Dict:
    """Create branch pointer. Verdict dict; never copies workspace.

    ``message_count`` and ``refs`` are optional metadata snapshots; when given
    they are bounded and stored with the pointer so :func:`diff_against_parent`
    can report a real delta instead of inventing one.
    """
    now = time.time() if now is None else now
    label = label or "explore"
    existing = list_session_branches(session_id)
    if len(existing) >= MAX_BRANCHES:
        return {"ok": False, "reason": "branch quota full (32)"}
    bid = _branch_id(parent_id, label, now)
    record = {"branch_id": bid, "parent_id": parent_id, "session_id": session_id,
              "label": label, "created_at": now}
    if message_count is not None:
        try:
            record["message_count"] = max(0, int(message_count))
        except (TypeError, ValueError):
            pass
    if refs is not None:
        record["refs"] = _bounded_refs(refs)
        raw_count = len({str(item)[:MAX_REF_CHARS] for item in refs
                         if isinstance(item, (str, int, float)) and str(item)})
        if raw_count > MAX_DIFF_REFS:
            record["refs_truncated"] = True
    BRANCH_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with BRANCH_LEDGER.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    return {"ok": True, "branch_id": bid, "record": record}


def list_session_branches(session_id: str) -> List[Dict]:
    """All branch records for session. Skips corrupt lines."""
    if not BRANCH_LEDGER.exists():
        return []
    out = []
    with BRANCH_LEDGER.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("session_id") == session_id:
                out.append(record)
    return out


def list_children(branch_id: str, session_id: str) -> List[str]:
    """Direct children of branch_id within session."""
    return [r["branch_id"] for r in list_session_branches(session_id)
            if r.get("parent_id") == branch_id]


def switch_to(branch_id: str, session_view: Path) -> Dict:
    """Atomically point session view file at branch. View file rewritten tmp+rename."""
    session_view = Path(session_view)
    session_view.parent.mkdir(parents=True, exist_ok=True)
    tmp = session_view.with_suffix(".tmp")
    tmp.write_text(json.dumps({"active_branch": branch_id}, sort_keys=True), encoding="utf-8")
    tmp.replace(session_view)
    return {"ok": True, "active_branch": branch_id}


def _message_count(record: Optional[Dict]) -> Optional[int]:
    if not isinstance(record, dict):
        return None
    value = record.get("message_count")
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value >= 0:
        return value
    messages = record.get("messages")
    if isinstance(messages, list):
        return len(messages)
    return None


def _record_refs(record: Optional[Dict]) -> tuple[List[str], bool]:
    if not isinstance(record, dict):
        return [], False
    refs = record.get("refs")
    raw = refs if isinstance(refs, list) else []
    truncated = bool(record.get("refs_truncated")) or len(raw) > MAX_DIFF_REFS
    return _bounded_refs(raw), truncated


def diff_against_parent(branch_id: str, session_id: str) -> Dict:
    """Describe branch vs parent: bounded message-count + ref delta + children.

    Missing metadata stays ``None`` / empty with ``available: False`` rather
    than being reported as a fabricated zero. The delta is capped at
    ``MAX_DIFF_REFS`` entries per side and sets ``truncated`` when that bound
    was reached.
    """
    branches = {r["branch_id"]: r for r in list_session_branches(session_id)}
    node = branches.get(branch_id)
    if not node:
        return {"ok": False, "reason": "unknown branch"}
    parent_id = node.get("parent_id")
    parent = branches.get(parent_id) if parent_id else None
    branch_messages = _message_count(node)
    parent_messages = _message_count(parent)
    message_delta = (branch_messages - parent_messages
                     if branch_messages is not None and parent_messages is not None
                     else None)
    branch_refs, branch_refs_truncated = _record_refs(node)
    parent_refs, parent_refs_truncated = _record_refs(parent)
    branch_set, parent_set = set(branch_refs), set(parent_refs)
    all_added = sorted(branch_set - parent_set)
    all_removed = sorted(parent_set - branch_set)
    truncated = (branch_refs_truncated or parent_refs_truncated
                 or len(all_added) > MAX_DIFF_REFS
                 or len(all_removed) > MAX_DIFF_REFS)
    added = all_added[:MAX_DIFF_REFS]
    removed = all_removed[:MAX_DIFF_REFS]
    return {"ok": True, "branch_id": branch_id, "parent_id": parent_id,
            "label": node.get("label"),
            "children": list_children(branch_id, session_id),
            "message_count": {"branch": branch_messages, "parent": parent_messages,
                              "delta": message_delta},
            "message_delta": message_delta,
            "refs": {"added": added, "removed": removed,
                     "branch_count": len(branch_refs),
                     "parent_count": len(parent_refs)},
            "refs_added": added, "refs_removed": removed,
            "available": (branch_messages is not None or parent_messages is not None
                          or bool(branch_refs) or bool(parent_refs)),
            "truncated": truncated}
