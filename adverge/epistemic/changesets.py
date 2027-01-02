#!/usr/bin/env python3
# adverge/epistemic/changesets.py — v9.6 PART 288 (INV-5031..5040)
"""
Changeset Substrate — additive delta storage alongside existing draft files.
Self-contained. FREEZE-1: storage layer only; never modifies GENERATE/CRITIQUE/REVISE.
INV-5031: every draft is recorded as a changeset in ledger/changesets.jsonl.
INV-5032: blobs are content-addressed and deduped automatically.
INV-5033: changeset is derived from draft + parent; never authoritative over draft file.
"""
import hashlib, json, time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BLOB_ROOT = Path("adverge/blobs")
CHANGESET_LEDGER = Path("adverge/ledger/changesets.jsonl")

def _sha256_of_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def _put_blob(content: bytes) -> str:
    """Content-addressed blob store. Returns hex sha256."""
    digest = _sha256_of_bytes(content)
    target = BLOB_ROOT / digest[:2] / digest[2:4] / digest
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(content)
        tmp.replace(target)
    return digest

def _get_blob(digest: str) -> Optional[bytes]:
    target = BLOB_ROOT / digest[:2] / digest[2:4] / digest
    return target.read_bytes() if target.exists() else None

def record_changeset(
    task_id: str,
    agent_id: str,
    round_num: int,
    stage: str,
    draft_path: Path,
    parent_changeset_id: Optional[str] = None,
) -> str:
    """
    Record a changeset for a draft. Returns changeset_id.
    INV-5031: append-only ledger. INV-5032: blobs deduped.
    """
    content = draft_path.read_bytes()
    draft_blob = _put_blob(content)
    # delta vs parent: if parent exists, compute line-level diff and store hunks as blobs
    deltas: List[Dict] = []
    if parent_changeset_id:
        parent_content = _materialize_content(parent_changeset_id)
        if parent_content is not None and parent_content != content:
            # store the diff as a single hunk-blob for simplicity + dedup
            import difflib
            diff_lines = list(difflib.unified_diff(
                parent_content.decode("utf-8", errors="replace").splitlines(keepends=True),
                content.decode("utf-8", errors="replace").splitlines(keepends=True),
                fromfile="parent", tofile="draft", lineterm="\n",
            ))
            hunk_blob = _put_blob("".join(diff_lines).encode("utf-8"))
            deltas.append({"type": "unified_diff", "blob": hunk_blob})
    changeset_id = _sha256_of_bytes(
        f"{task_id}|{agent_id}|{round_num}|{stage}|{draft_blob}|{parent_changeset_id or ''}".encode()
    )[:16]
    record = {
        "changeset_id": changeset_id,
        "task_id": task_id,
        "agent_id": agent_id,
        "round_num": round_num,
        "stage": stage,
        "draft_blob": draft_blob,
        "draft_path": str(draft_path),
        "parent_changeset_id": parent_changeset_id,
        "deltas": deltas,
        "timestamp": time.time(),
    }
    CHANGESET_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with CHANGESET_LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, sort_keys=True) + "\n")
    return changeset_id

def _materialize_content(changeset_id: str) -> Optional[bytes]:
    """Reconstruct the full content of a changeset by walking its parent chain."""
    if not CHANGESET_LEDGER.exists():
        return None
    parent_of: Dict[str, str] = {}
    draft_of: Dict[str, str] = {}
    deltas_of: Dict[str, List[Dict]] = {}
    with CHANGESET_LEDGER.open() as f:
        for line in f:
            try: rec = json.loads(line)
            except json.JSONDecodeError: continue
            cid = rec["changeset_id"]
            parent_of[cid] = rec.get("parent_changeset_id")
            draft_of[cid] = rec.get("draft_blob")
            deltas_of[cid] = rec.get("deltas", [])
    if changeset_id not in draft_of:
        return None
    # simplest materialization: return the direct draft blob (we stored full content)
    return _get_blob(draft_of[changeset_id])

def changeset_overlap_score(cid_a: str, cid_b: str) -> float:
    """
    INV-5034: exact overlap if two changesets share any delta blob.
    Returns 1.0 for exact match, 0.0 for no shared deltas.
    """
    if not CHANGESET_LEDGER.exists():
        return 0.0
    deltas_a: List[str] = []
    deltas_b: List[str] = []
    with CHANGESET_LEDGER.open() as f:
        for line in f:
            try: rec = json.loads(line)
            except json.JSONDecodeError: continue
            if rec["changeset_id"] == cid_a:
                deltas_a = [d["blob"] for d in rec.get("deltas", [])]
            if rec["changeset_id"] == cid_b:
                deltas_b = [d["blob"] for d in rec.get("deltas", [])]
    if not deltas_a or not deltas_b:
        return 0.0
    shared = set(deltas_a) & set(deltas_b)
    return 1.0 if shared else 0.0
