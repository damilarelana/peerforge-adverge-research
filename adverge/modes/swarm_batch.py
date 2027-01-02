"""Research · Batch (W5): independent questions through the deep-research loop.

This is a **capability**, not an AC mode. Each item is one research question,
run in its own task directory by the deep-research loop; the integral
:class:`adverge.orchestration.batch.BatchRunner` owns the per-item invocation
scope, retry/quarantine and the accepted-report aggregate.

The input is a batch question file (headings, bullets/numbered lines, or
blank-line separated questions), an explicit ``questions`` list in the
session config, or a single question. A question is accepted only when the
loop finishes ``completed`` and wrote its report; a halted or reportless item
is retried and then quarantined, never counted as answered.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from adverge.orchestration.batch import BatchItem, BatchRunner
from adverge.orchestration.runtime import ActivityRegistry, snapshot_from

logger = logging.getLogger(__name__)

DEFAULT_MAX_QUESTIONS = 32
MAX_QUESTIONS_CAP = 100
DEFAULT_QUESTION_MODE = "swarm_convergence"

_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*\S)\s*$")
_FENCE_RE = re.compile(r"^\s*```")


# ── Question input ────────────────────────────────────────────────────────

def _as_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    try:
        return str(value)
    except Exception:  # pragma: no cover - str() is total in CPython
        return ""


def _clamp_max(value: Any, default: int = DEFAULT_MAX_QUESTIONS) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(1, min(MAX_QUESTIONS_CAP, number))


def parse_questions(text: Any) -> List[str]:
    """Split a batch question document into independent questions.

    Preference order: markdown headings and bullet/numbered lines when the
    document uses them; otherwise blank-line separated paragraphs; otherwise
    the whole text as one question. Empty input yields no questions. The
    parser is total: malformed input never raises, it yields what it can read.
    """
    value = _as_text(text)
    if not value.strip():
        return []

    headings: List[str] = []
    bullets: List[str] = []
    paragraphs: List[str] = []
    current: List[str] = []
    in_fence = False
    for line in value.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            current.append(line)
            continue
        if not in_fence:
            heading = _HEADING_RE.match(line)
            if heading:
                if heading.group(2).strip():
                    headings.append(heading.group(2).strip())
                continue
            bullet = _BULLET_RE.match(line)
            if bullet:
                bullets.append(bullet.group(1).strip())
                continue
        if line.strip():
            current.append(line.rstrip())
        elif current:
            paragraphs.append("\n".join(current).strip())
            current = []
    if current:
        paragraphs.append("\n".join(current).strip())

    # A heading above a bullet list is the document title, not a question. Prefer
    # the bullets when the document uses them; otherwise headings are the items.
    questions = bullets or headings or paragraphs
    return [question for question in questions if question]


def questions_from(value: Any) -> Tuple[List[str], str]:
    """Read an explicit list or a question document; return ``(items, source)``.

    An explicit list is the caller's statement of the batch, so it is not
    re-parsed. A path is read as a question document. Everything else is text.
    """
    if isinstance(value, (list, tuple)):
        items = [_as_text(item).strip() for item in value]
        return [item for item in items if item], "list"
    if value is None:
        return [], "none"
    if isinstance(value, Path):
        return parse_questions(value.read_text(encoding="utf-8")), "file"
    text = _as_text(value)
    if not text.strip():
        return [], "none"
    if "\n" not in text:
        candidate = Path(text)
        try:
            if candidate.is_file():
                return parse_questions(
                    candidate.read_text(encoding="utf-8")), "file"
        except OSError:
            pass
    return parse_questions(text), "text"


def _select_mode(config: Dict[str, Any], session_config: Dict[str, Any]) -> str:
    """The AC mode each question runs under; never a capability id."""
    from adverge.modes.aliases import normalize_mode
    from adverge.modes.registry import SELECTABLE_MODES

    raw = (session_config.get("mode") or (config or {}).get("mode")
           or DEFAULT_QUESTION_MODE)
    mode = str(normalize_mode(raw))
    return mode if mode in SELECTABLE_MODES else DEFAULT_QUESTION_MODE


def _resolve_inputs(task_description: str, session_config: Dict[str, Any],
                    config: Dict[str, Any]) -> Tuple[List[str], str, bool]:
    supplied = session_config.get("questions")
    source = "session"
    if supplied is None:
        supplied = session_config.get("questions_file")
        source = "file" if supplied is not None else source
    if supplied is None:
        supplied = task_description
        source = "task"
    questions, detected = questions_from(supplied)
    if source == "session" and supplied is not None:
        detected = "session"
    mode_cfg = ((config or {}).get("modes") or {}).get("swarm_batch") or {}
    limit = _clamp_max(session_config.get("max_questions",
                                         mode_cfg.get("max_questions")))
    truncated = len(questions) > limit
    if truncated:
        logger.warning("[Research · Batch] %d questions exceed max_questions=%d; "
                       "truncating", len(questions), limit)
        questions = questions[:limit]
    return questions, detected or source, truncated


# ── Capability entry point ────────────────────────────────────────────────

def run_swarm_batch(task_id: str, task_description: str, config: dict,
                    session_config: Optional[dict] = None) -> dict:
    """Run each research question through the deep-research loop.

    Returns the BatchRunner summary as ``batch`` plus a per-question row and a
    ``final/batch_report.json`` aggregate. A missing question list is an
    explicit error; a partial batch is named, not rounded to success.
    """
    from adverge.retrieval.session import tasks_root

    config = config or {}
    session_config = dict(session_config or {})
    questions, source, truncated = _resolve_inputs(
        task_description, session_config, config)
    if not questions:
        return {
            "task_id": task_id,
            "status": "error",
            "mode": "swarm_batch",
            "error": "No research questions found in the batch input",
            "source": source,
        }

    mode = _select_mode(config, session_config)
    category = str(session_config.get("category") or "general")
    option_keys = ("source_types", "depth", "output_format", "run_mode",
                   "ac_scope", "stage_modes", "utility_modes", "assurance")
    options = {key: session_config[key] for key in option_keys
               if key in session_config}
    options["mode"] = mode
    root = Path(tasks_root())
    task_dir = root / str(task_id)
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "task.md").write_text(_as_text(task_description), encoding="utf-8")

    def run_one(item: BatchItem, attempt: int, scope) -> tuple:
        sub_id = "%s_q%03d" % (task_id, item.index)
        logger.info("[Research · Batch] question %d/%d → %s (attempt %d)",
                    item.index, len(questions), sub_id, attempt)
        try:
            from adverge.retrieval.pipeline_hook import pre_generate

            summary = pre_generate(sub_id, item.text, category, config,
                                   force=True, options=options) or {}
        except Exception as exc:  # noqa: BLE001 - one question must not stop the batch
            return False, "", "%s: %s" % (type(exc).__name__, exc)

        research = summary.get("research", summary)
        if not isinstance(research, dict):
            research = {"phase": "absent"}
        phase = str(research.get("phase") or "absent")
        report = ((research.get("report") or {}).get("path")
                  if isinstance(research.get("report"), dict) else "")
        report_path = Path(report) if report else (root / sub_id / "report.md")
        if phase == "completed" and report_path.is_file():
            return True, str(report_path), ""
        detail = "phase=%s" % phase
        if research.get("halted_reason"):
            detail += " reason=%s" % research["halted_reason"]
        return False, "", detail

    runtime = ActivityRegistry(
        task_id, workers=max(1, len(questions)),
        events_path=task_dir / "runtime" / "events.jsonl")
    summary = BatchRunner(
        task_id=task_id, task_dir=task_dir, mode="swarm_batch",
        run_one=run_one,
        max_attempts=int(session_config.get("retry_attempts",
                                            ((config.get("modes") or {})
                                             .get("swarm_batch") or {})
                                            .get("retry_attempts", 2)) or 2),
        goal=task_description,
        runtime=runtime).run(
        [BatchItem(index, question)
         for index, question in enumerate(questions, start=1)])

    rows: List[Dict[str, Any]] = []
    for row in summary["items"]:
        index = int(row["index"])
        # Each item is a child unit: it records what kind of work it is, so a
        # mixed batch is not silently treated as one kind.
        from adverge.orchestration.patterns import classify_work

        unit = classify_work(questions[index - 1])
        rows.append({
            "index": index,
            "task_id": "%s_q%03d" % (task_id, index),
            "question": questions[index - 1],
            "work_kind": unit["kind"],
            "pattern": unit["pattern"],
            "work_kind_confidence": unit["confidence"],
            "status": "completed" if row["status"] == "accepted" else row["status"],
            "attempts": row["attempts"],
            "report": row.get("artifact") or None,
        })

    completed = summary["accepted"]
    failed = summary["total"] - completed
    report_path = task_dir / "final" / "batch_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "task_id": task_id,
        "mode": "swarm_batch",
        "question_mode": mode,
        "source": source,
        "truncated": truncated,
        "max_questions": _clamp_max(session_config.get("max_questions",
                                                       ((config.get("modes") or {})
                                                        .get("swarm_batch") or {})
                                                       .get("max_questions"))),
        "question_count": len(rows),
        "completed": completed,
        "failed": failed,
        "partial": bool(summary.get("partial")),
        "batch": summary,
        "runtime": snapshot_from(runtime),
        "questions": rows,
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")

    status = ("completed" if completed == len(rows)
              else "completed_with_failures" if completed else "error")
    return {
        "task_id": task_id,
        "status": status,
        "mode": "swarm_batch",
        "runtime": snapshot_from(runtime),
        "question_mode": mode,
        "source": source,
        "truncated": truncated,
        "question_count": len(rows),
        "completed": completed,
        "failed": failed,
        "partial": bool(summary.get("partial")),
        "batch": summary,
        "batch_report": str(report_path),
        "questions": rows,
    }


#: Back-compat symbol shared with the other harnesses' adapters.
run_batch_ac = run_swarm_batch
