#!/usr/bin/env python3
# adverge/core/micro_correct.py — v9.6 PART 291 (INV-5095..5100)
"""
Micro-correction helper. Self-contained: manages task_context.json lessons.
INV-5095: tool error triggers local consult+update before retry/escalation.
INV-5096: task_context.json append-only for lessons; capped at 20 entries.
INV-5097: injected constraint block bounded (<=500 tokens equivalent, 2000 chars).
INV-5098: second consecutive failure escalates to Convergent Review (caller policy).
INV-5099: lessons bounded per entry (<=200 chars); oversize truncated.
INV-5100: deterministic: same error signature yields same lesson key.
"""
import json
import hashlib
from pathlib import Path
from typing import Dict, List

MAX_ENTRIES = 20
MAX_CHARS = 2000
MAX_ENTRY_CHARS = 200


def _lesson_key(error: str) -> str:
    return hashlib.sha256(error.encode("utf-8")).hexdigest()[:12]


def record_lesson(workspace: Path, error: str, lesson: str) -> Dict:
    """Append lesson for error signature. Returns {key, entries}."""
    workspace = Path(workspace)
    path = workspace / "task_context.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"lessons": []}
    except (json.JSONDecodeError, OSError):
        data = {"lessons": []}
    lessons = data.get("lessons", [])
    key = _lesson_key(error)
    entry = {"key": key, "error": error[:200], "lesson": lesson[:MAX_ENTRY_CHARS]}
    if all(e.get("key") != key for e in lessons):
        lessons.append(entry)
    lessons = lessons[-MAX_ENTRIES:]
    data["lessons"] = lessons
    path.write_text(json.dumps(data, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    return {"key": key, "entries": len(lessons)}


def constraint_block(workspace: Path) -> str:
    """Render bounded injected constraint text from stored lessons."""
    path = Path(workspace) / "task_context.json"
    if not path.is_file():
        return ""
    try:
        lessons = json.loads(path.read_text(encoding="utf-8")).get("lessons", [])
    except (json.JSONDecodeError, OSError):
        return ""
    lines = [f"- {e.get('lesson','')}" for e in lessons[-MAX_ENTRIES:]]
    text = "## Learned constraints (advisory, spec wins on conflict)\n" + "\n".join(lines)
    return text[:MAX_CHARS]


def should_escalate(consecutive_failures: int) -> bool:
    """Escalate to Convergent Review on second consecutive failure."""
    return consecutive_failures >= 2
