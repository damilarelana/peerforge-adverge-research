"""One mode-level handoff lifecycle for every AC mode (W4 continuation).

``handoff.py`` pins the sequential chain's contract and renders its prompt.
This module is the generic layer the other AC modes use: a run starts with a
goal, constraints and references; phases append bounded checkpoints; a failed
or partial run keeps the pending work and the artifact refs; a fresh run can
resume from that record instead of the prior transcript.

The record is deliberately small and redacted. It never contains a prompt or a
transcript, so a mode that reaches the end of its context window can hand over
to a fresh process without copying the conversation that filled the window.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

SCHEMA_VERSION = 1
FILE_NAME = "mode_handoff.json"

MAX_TEXT = 500
MAX_ITEMS = 20
MAX_PHASES = 50
MAX_BLOCK_BYTES = 6000

ACCEPTED_STATUSES = frozenset({"completed", "winner_selected", "no_change",
                               "accepted"})
PARTIAL_STATUSES = frozenset({"completed_with_failures", "partial"})
STOPPED_STATUSES = frozenset({"stopped", "halted", "paused", "no_effect"})

_EFFECT_KEYS = ("final_output", "winner_path", "output_path", "report_path",
                "batch_report", "evidence", "execugraph", "handoff", "receipt")

#: Outputs written by the shipped modes without being repeated in the result.
#: Only an existing file counts; a mode that claims completion but wrote nothing
#: is recorded as partial with ``effect_state: no_effect``.
_RELATIVE_EFFECTS = (
    "final/stage_output.md",
    "final/batch_report.json",
    "batch_report.json",
    "report.md",
    "final/report.md",
    "seq/handoff.json",
    "seq/seq.json",
)

_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{10,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*\S+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
               re.DOTALL),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: Any, *, cap: int = MAX_TEXT) -> str:
    """Redact credential shapes, collapse whitespace and bound one string."""
    text = "" if value is None else str(value)
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[redacted]", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max(1, int(cap))]


def _items(values: Optional[Iterable[Any]], *, cap: int = MAX_ITEMS,
           text_cap: int = MAX_TEXT) -> List[str]:
    rows: List[str] = []
    seen = set()
    for value in values or []:
        text = _clean(value, cap=text_cap)
        if text and text not in seen:
            seen.add(text)
            rows.append(text)
        if len(rows) >= cap:
            break
    return rows


def _merge(existing: Sequence[Any], values: Optional[Iterable[Any]],
           *, cap: int = MAX_ITEMS) -> List[str]:
    rows = list(existing or [])
    seen = set(rows)
    for value in values or []:
        text = _clean(value)
        if text and text not in seen:
            seen.add(text)
            rows.append(text)
        if len(rows) >= cap:
            break
    return rows[:cap]


def _write(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(dict(payload), indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def path_for(task_dir: Path | str) -> Path:
    return Path(task_dir) / FILE_NAME


def load(task_dir: Path | str) -> Optional[Dict[str, Any]]:
    """Read the handoff, or return ``None`` when there is none/unreadable."""
    path = path_for(task_dir)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    if int(payload.get("schema_version", 0) or 0) != SCHEMA_VERSION:
        return None
    return payload


def is_resumable(handoff: Optional[Mapping[str, Any]]) -> bool:
    """A completed handoff is not re-opened; a stopped/partial one is."""
    if not isinstance(handoff, Mapping):
        return False
    status = str(handoff.get("status") or "")
    if status in ACCEPTED_STATUSES:
        return False
    return bool(handoff.get("phase") or handoff.get("pending")
                or handoff.get("effects"))


def start(task_dir: Path | str, *, task_id: str, mode: str, goal: str,
          constraints: Optional[Iterable[Any]] = None,
          refs: Optional[Iterable[Any]] = None,
          previous: Optional[Mapping[str, Any]] = None,
          resumed: bool = False) -> Dict[str, Any]:
    """Write the start checkpoint for one mode attempt."""
    path = path_for(task_dir)
    prior = dict(previous) if isinstance(previous, Mapping) else load(task_dir)
    attempt = int(prior.get("attempt", 0) or 0) + 1 if prior else 1
    payload: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "task_id": str(task_id),
        "mode": str(mode),
        "status": "running",
        "phase": "start",
        "goal": _clean(goal),
        "constraints": _items(constraints or (
            "preserve existing working surfaces",
            "resume from this handoff, not the prior transcript",
        )),
        "refs": _items(refs),
        "attempt": attempt,
        "resumed": bool(resumed),
        "previous": ({
            "task_id": prior.get("task_id"),
            "mode": prior.get("mode"),
            "status": prior.get("status"),
            "phase": prior.get("phase"),
            "attempt": prior.get("attempt"),
        } if prior else None),
        "phases": [],
        "effects": [],
        "pending": [],
        "evidence": [],
        "error": "",
        "started_at": _now(),
        "updated_at": _now(),
        "completed": False,
    }
    _write(path, payload)
    return payload


def record_phase(task_dir: Path | str, *, phase: str, status: str,
                 effects: Optional[Iterable[Any]] = None,
                 pending: Optional[Iterable[Any]] = None,
                 evidence: Optional[Iterable[Any]] = None,
                 error: str = "") -> Optional[Dict[str, Any]]:
    """Append one bounded phase checkpoint; do nothing without a start record."""
    payload = load(task_dir)
    if payload is None:
        return None
    row = {
        "phase": _clean(phase, cap=120) or "phase",
        "status": _clean(status, cap=80) or "unknown",
        "effects": _items(effects),
        "pending": _items(pending),
        "evidence": _items(evidence),
        "error": _clean(error),
        "at": _now(),
    }
    phases = list(payload.get("phases") or [])
    phases.append(row)
    payload["phases"] = phases[-MAX_PHASES:]
    payload["phase"] = row["phase"]
    payload["effects"] = _merge(payload.get("effects") or [], effects)
    payload["pending"] = _merge(payload.get("pending") or [], pending)
    payload["evidence"] = _merge(payload.get("evidence") or [], evidence)
    if row["error"]:
        payload["error"] = row["error"]
    token = str(status).lower()
    if token in STOPPED_STATUSES:
        payload["status"] = "stopped"
    elif token in ("failed", "error"):
        payload["status"] = "failed"
    elif token in PARTIAL_STATUSES:
        payload["status"] = "partial"
    payload["updated_at"] = _now()
    _write(path_for(task_dir), payload)
    return payload


def _result_refs(result: Mapping[str, Any]) -> List[str]:
    refs: List[str] = []
    containers = [result]
    if isinstance(result.get("extra"), Mapping):
        containers.append(result["extra"])
    for container in containers:
        for key in _EFFECT_KEYS:
            value = container.get(key)
            if isinstance(value, str) and value.strip():
                refs.append(value)
            elif isinstance(value, Mapping):
                for inner in ("path", "final_output", "winner_path", "report_path"):
                    text = value.get(inner)
                    if isinstance(text, str) and text.strip():
                        refs.append(text)
        batch = container.get("batch")
        if isinstance(batch, Mapping):
            for value in batch.get("artifacts") or []:
                if isinstance(value, str) and value.strip():
                    refs.append(value)
    return refs


def _existing_effects(task_dir: Path | str) -> List[str]:
    """Artifact files the shipped modes wrote but did not repeat in the result."""
    root = Path(task_dir)
    refs: List[str] = []
    for relative in _RELATIVE_EFFECTS:
        path = root / relative
        try:
            if path.is_file():
                refs.append(str(path))
        except OSError:  # pragma: no cover - a path we cannot stat is not an effect
            continue
    return refs


def _result_pending(result: Mapping[str, Any]) -> List[str]:
    pending = result.get("pending")
    if isinstance(pending, (list, tuple)):
        return [str(item) for item in pending if str(item).strip()]
    if isinstance(pending, str) and pending.strip():
        return [pending]
    if str(result.get("status") or "").lower() not in ACCEPTED_STATUSES:
        return ["resume this mode from the handoff and finish the pending work"]
    return []


def finish(task_dir: Path | str, *, status: str,
           effects: Optional[Iterable[Any]] = None,
           pending: Optional[Iterable[Any]] = None,
           evidence: Optional[Iterable[Any]] = None,
           error: str = "") -> Optional[Dict[str, Any]]:
    """Set the final status on an existing handoff; never manufacture one."""
    payload = load(task_dir)
    if payload is None:
        return None
    token = str(status).lower()
    if token in ACCEPTED_STATUSES:
        final = "completed"
    elif token in PARTIAL_STATUSES:
        final = "partial"
    elif token in STOPPED_STATUSES:
        final = "stopped"
    else:
        final = "failed"
    payload["phase"] = "finished"
    payload["effects"] = _merge(payload.get("effects") or [], effects)
    if final == "completed" and not payload["effects"]:
        # The plan's completion rule: a claim is not an artifact. A mode status
        # of "completed" without any effect is a partial handoff, not proof.
        final = "partial"
        payload["effect_state"] = "no_effect"
        pending = list(pending or []) + [
            "produce or name a verifiable artifact before claiming completion"]
    else:
        payload["effect_state"] = "artifact" if payload["effects"] else "none"
    payload["status"] = final
    payload["completed"] = final == "completed"
    payload["pending"] = _merge(payload.get("pending") or [], pending)
    payload["evidence"] = _merge(payload.get("evidence") or [], evidence)
    if error:
        payload["error"] = _clean(error)
    payload["finished_at"] = _now()
    payload["updated_at"] = payload["finished_at"]
    _write(path_for(task_dir), payload)
    return payload


def finish_result(task_dir: Path | str, result: Mapping[str, Any]
                  ) -> Optional[Dict[str, Any]]:
    """Record one mode result, including its artifact refs and pending work."""
    result = result if isinstance(result, Mapping) else {}
    return finish(
        task_dir,
        status=str(result.get("status") or "failed"),
        effects=_result_refs(result) + _existing_effects(task_dir),
        pending=_result_pending(result),
        evidence=[str(result.get("error"))] if result.get("error") else [],
        error=str(result.get("error") or ""),
    )


def prompt_block(handoff: Optional[Mapping[str, Any]], *,
                 max_bytes: int = MAX_BLOCK_BYTES) -> str:
    """A bounded, redacted prompt prefix for a fresh run; never a transcript."""
    if not isinstance(handoff, Mapping):
        return ""
    lines = [
        "# Prior mode handoff",
        "Mode: %s" % _clean(handoff.get("mode"), cap=120),
        "Status: %s (attempt %s)" % (_clean(handoff.get("status"), cap=80),
                                     handoff.get("attempt", "?")),
        "Phase: %s" % _clean(handoff.get("phase"), cap=120),
        "Goal: %s" % _clean(handoff.get("goal")),
    ]
    for label, key in (("Constraints", "constraints"), ("References", "refs"),
                       ("Evidence", "evidence"), ("Effects", "effects"),
                       ("Pending", "pending")):
        rows = _items(handoff.get(key) or [])
        if rows:
            lines.append("%s: %s" % (label, "; ".join(rows)))
    if handoff.get("error"):
        lines.append("Last error: %s" % _clean(handoff.get("error")))
    lines.append("Continue from the pending work and inspect the named artifacts. "
                 "Do not assume the prior transcript; it is deliberately absent.")
    text = "\n".join(lines).strip() + "\n"
    # PART 486: scrub payload/credentials and keep both ends of the block. The
    # old byte cut kept only the head, so Pending (the actionable part) and the
    # last error were the first things lost.
    truncated = False
    try:
        from adverge.runner import context_plan

        text, _facts = context_plan.bound_text(
            text, max_chars=int(max_bytes), head_share=0.55, tail_share=0.35,
            label="mode handoff")
        truncated = bool(_facts.get("truncated"))
    except Exception:  # noqa: BLE001 - a bound must never stop a resume
        encoded = text.encode("utf-8")
        if len(encoded) > max_bytes:
            text = encoded[:max_bytes].decode("utf-8", "ignore")
            truncated = True
    if truncated:
        text += "\n… handoff truncated; read %s for the bounded record.\n" % FILE_NAME
    return text


def resume_task_description(handoff: Optional[Mapping[str, Any]],
                            task_description: str,
                            *, max_bytes: int = MAX_BLOCK_BYTES) -> str:
    """Prefix a resumed run's task with the compact handoff, not the transcript."""
    block = prompt_block(handoff, max_bytes=max_bytes)
    if not block:
        return task_description
    return "%s\n%s" % (block, task_description or "")


def prepare(task_dir: Path | str, *, task_id: str, mode: str,
            task_description: str, goal: Optional[str] = None,
            constraints: Optional[Iterable[Any]] = None,
            refs: Optional[Iterable[Any]] = None,
            resume: bool = False) -> Tuple[Dict[str, Any], str]:
    """Load, optionally resume, then start the current attempt.

    ``resume=False`` still records the previous attempt's summary but does not
    inject it into the prompt. ``resume=True`` injects only when the previous
    record is resumable, so a completed run is never replayed.
    """
    prior = load(task_dir)
    resumed = bool(resume and is_resumable(prior))
    # The goal is the operator's task, not the bounded handoff prefix that may be
    # prepended to it (PART 486).
    original_task = task_description
    if resumed:
        task_description = resume_task_description(prior, task_description)
    handoff = start(task_dir, task_id=task_id, mode=mode,
                    goal=goal or original_task,
                    constraints=constraints, refs=refs,
                    previous=prior, resumed=resumed)
    return handoff, task_description
