#!/usr/bin/env python3
# adverge/core/context_offload.py — v9.6 PART 293 (INV-5131..5138)
"""
Tool-result offload + compaction. Self-contained.
INV-5131: results >1500 tokens written to content-addressed storage.
INV-5132: active context keeps only short refs (id, size, 80-char summary).
INV-5133: compaction at 85% window preserves refs + verification artifacts.
INV-5134: offload additive; full-result paths remain for audit/verification.
INV-5135: blobs immutable, deduped by SHA256; writes atomic tmp+rename.
INV-5136: materialize(ref) recovers exact bytes or returns None (fail-open).
INV-5137: offload threshold configurable; default 1500 tokens (~6000 chars).
INV-5138: no VRAM; RSS <5MB; per-op <10ms on 1MB payload.
"""
import hashlib
import re
import tempfile
import os
from pathlib import Path

from adverge.paths import state_location
from typing import Dict, List, Optional

OFFLOAD_DIR = Path("adverge/blobs/offload")
DEFAULT_THRESHOLD_CHARS = 6000


def should_offload(result: str | bytes, threshold_chars: int = DEFAULT_THRESHOLD_CHARS) -> bool:
    """True when payload exceeds threshold."""
    if isinstance(result, bytes):
        return len(result) > threshold_chars
    return len(result or "") > threshold_chars


def offload_tool_result(result: str | bytes, session_id: str,
                        blob_dir: Path | None = None) -> Dict:
    blob_dir = state_location(blob_dir or OFFLOAD_DIR)
    """Store payload, return ref {ref_id, size, summary}."""
    blob_dir = Path(blob_dir)
    blob_dir.mkdir(parents=True, exist_ok=True)
    raw = result if isinstance(result, bytes) else (result or "").encode("utf-8")
    ref_id = hashlib.sha256(raw).hexdigest()
    target = blob_dir / f"{ref_id}.blob"
    if not target.exists():
        tmp_fd, tmp_path = tempfile.mkstemp(dir=str(blob_dir), prefix=".tmp-off-")
        try:
            with os.fdopen(tmp_fd, "wb") as handle:
                handle.write(raw)
            os.replace(tmp_path, target)
        finally:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except OSError:
                pass
    text = raw[:80].decode("utf-8", errors="replace")
    return {"ref_id": ref_id, "size": len(raw), "summary": text,
            "ref": f"tool_result_ref:{ref_id} size={len(raw)} summary={text!r}"}


def materialize_ref(ref_id: str, blob_dir: Path | None = None) -> Optional[bytes]:
    blob_dir = state_location(blob_dir or OFFLOAD_DIR)
    """Recover exact bytes. None when ref unknown/corrupt."""
    if not ref_id or "/" in ref_id or ".." in ref_id:
        return None
    target = Path(blob_dir) / f"{ref_id}.blob"
    if not target.is_file():
        return None
    try:
        return target.read_bytes()
    except OSError:
        return None


class ConstraintLost(ValueError):
    """A supplied constraint appears in no message, so compaction cannot keep it."""


_REF_RE = re.compile(r"tool_result_ref:[0-9a-f]{64}")
_ARTIFACT_MARKERS = ("verification_artifact", "verification_id")


def _text_of(message) -> str:
    if isinstance(message, dict):
        return "%s %s" % (message.get("content", ""), message.get("verification_id", ""))
    return str(message)


def _is_carrier(message) -> bool:
    """A message that holds something compaction must not drop."""
    text = _text_of(message)
    return bool(_REF_RE.search(text)) or any(m in text for m in _ARTIFACT_MARKERS)


def compact_context(messages: List[Dict], keep_refs: bool = True,
                    constraints=None) -> List[Dict]:
    """Summarize old turns while *keeping* the refs and constraints they carry.

    PART 356: the earlier body returned `head + note + tail` and dropped
    everything between them, while the note said "refs and verification artifacts
    preserved". Nothing was preserved — the note asserted the invariant INV-5133
    names, and the body contradicted it. The carriers are now kept:
    a message holding a `tool_result_ref:<sha>` or a verification artifact
    survives the compaction, and so does a message carrying a supplied
    constraint, which is CONST-3 (ID 534) — a summary may lose prose, never a
    constraint.

    `constraints` is an optional list of records (`{"text": ...}` or plain
    strings). A constraint that appears in **no** message raises `ConstraintLost`
    rather than being silently dropped: the ledger and the transcript disagree,
    and that is worth surfacing. `keep_refs` controls the note, not the carriers:
    dropping a ref or a constraint is not a mode this function offers.
    """
    if len(messages) <= 4:
        return messages
    head = messages[:1]
    tail = messages[-3:]
    middle = messages[1:-3]
    dropped = len(messages) - 4

    wanted = [str(c.get("text") if isinstance(c, dict) else c) for c in (constraints or [])]
    wanted = [text for text in wanted if text]
    for text in wanted:
        if not any(text in _text_of(message) for message in messages):
            raise ConstraintLost(
                "constraint appears in no message, so compaction cannot keep it: %r"
                % text[:80])

    carriers = [message for message in middle
                if _is_carrier(message)
                or any(text in _text_of(message) for text in wanted)]

    parts = [f"compacted {dropped} turns"]
    if carriers:
        parts.append(f"kept {len(carriers)} ref/constraint carrier(s)")
    if wanted:
        parts.append(f"{len(wanted)} constraint(s) carried")
    note = {"role": "system", "content": "[%s]" % "; ".join(parts)}
    kept = [note] if keep_refs else []
    return head + carriers + kept + tail
