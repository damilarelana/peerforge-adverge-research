#!/usr/bin/env python3
# adverge/ledger/state_manager.py — v9.6 PART 291 (INV-5089..5094)
"""
Durable agent-state blobs. Self-contained: content-addressed JSON blobs under
adverge/blobs/state/, pointer records in adverge/ledger/state.jsonl.
INV-5089: serialize before blocking I/O and at end of each round.
INV-5090: raw payloads excluded; only SHA256 refs to changeset blobs stored.
INV-5091: blob writes atomic tmp+rename; ledger append-only.
INV-5092: resume loads exact pointer record; missing record returns None (fail-open resume).
INV-5093: state size bounded (≤16KB JSON excluding refs); oversize rejected.
INV-5094: no secrets persisted (recursive redaction of secret-keyed entries).
"""
import json
import time
import hashlib
import tempfile
import os
from pathlib import Path
from typing import Dict, Optional

BLOB_DIR = Path("adverge/blobs/state")
POINTER_LEDGER = Path("adverge/ledger/state.jsonl")
MAX_STATE_BYTES = 16 * 1024
SECRET_SUBSTRINGS = ("token", "secret", "passwd", "password", "api_key", "apikey",
                     "private_key", "credential", "session_key", "access_key")
# Bare "auth" is intentionally absent: it overmatches "author"/"authors".


def _is_secret_key(key: object) -> bool:
    lowered = str(key).lower()
    return any(s in lowered for s in SECRET_SUBSTRINGS)


def _strip_secrets(obj):
    """Recursively drop secret-keyed entries from dicts (lists traversed).

    Returns a redacted copy; the input is never mutated. Non-dict/list
    scalars pass through unchanged.
    """
    if isinstance(obj, dict):
        return {k: _strip_secrets(v) for k, v in obj.items() if not _is_secret_key(k)}
    if isinstance(obj, list):
        return [_strip_secrets(v) for v in obj]
    return obj


def serialize_state(agent_id: str, round_no: int, state: Dict,
                    blob_dir: Path = BLOB_DIR,
                    ledger: Path = POINTER_LEDGER) -> Dict:
    """Persist state blob + pointer. Returns {blob_hash, pointer}."""
    safe = _strip_secrets(dict(state or {}))
    safe = {"agent_id": agent_id, "round": round_no,
            "current_goal": safe.get("current_goal"),
            "active_skills": safe.get("active_skills", []),
            "artifact_refs": safe.get("artifact_refs", {}),
            "saved_at": time.time()}
    raw = json.dumps(safe, sort_keys=True, ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_STATE_BYTES:
        return {"ok": False, "reason": "state exceeds 16KB bound"}
    blob_hash = hashlib.sha256(raw).hexdigest()
    blob_dir = Path(blob_dir)
    blob_dir.mkdir(parents=True, exist_ok=True)
    target = blob_dir / f"{blob_hash}.json"
    if not target.exists():
        tmp_fd, tmp_path = tempfile.mkstemp(dir=str(blob_dir), prefix=".tmp-state-")
        try:
            with os.fdopen(tmp_fd, "wb") as handle:
                handle.write(raw)
            os.replace(tmp_path, target)
        finally:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except OSError:
                pass
    pointer = {"agent_id": agent_id, "round": round_no,
               "blob_hash": blob_hash, "saved_at": safe["saved_at"]}
    ledger = Path(ledger)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(pointer, sort_keys=True) + "\n")
    return {"ok": True, "blob_hash": blob_hash, "pointer": pointer}


def load_state(agent_id: str, round_no: int,
               blob_dir: Path = BLOB_DIR,
               ledger: Path = POINTER_LEDGER) -> Optional[Dict]:
    """Load latest pointer for (agent_id, round_no) then blob. None if absent."""
    ledger = Path(ledger)
    if not ledger.exists():
        return None
    latest = None
    with ledger.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("agent_id") == agent_id and record.get("round") == round_no:
                latest = record
    if not latest:
        return None
    blob = Path(blob_dir) / f"{latest['blob_hash']}.json"
    if not blob.is_file():
        return None
    try:
        return json.loads(blob.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
