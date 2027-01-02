# adverge/retrieval/progress.py
"""The research pipeline spine and its terminal event log (PART 385).

The console could say which phase a run was in, but not what the run had already
*finished* or what it was doing inside that phase. This module derives one
ordered spine from the artifacts a run actually writes, and one event list from
the records it actually produced. It performs no retrieval, spawns no process
and reads no clock: every timestamp it prints was written by the component that
observed the event, and a field that was not recorded is `None`, never a zero.

The spine is eight stages. `prompt`, `literature_review` and
`prompt_optimization` are the operator's three; the other five are the steps the
engine already performs between them:

    prompt -> literature review -> adversarial refutation -> evidence
    assessment -> prompt optimization -> synthesis -> verification -> report

`ResearchSession.set_stage` records the stage the loop is in, so a live run
does not have to be guessed from its phase. A session written before this Part
has no `stage`; `derive` falls back to the phase and marks an artifact it cannot
find as `unrecorded` instead of claiming the step completed.

Status vocabulary, and the colour the console paints:

    inactive   grey     the run has not reached this stage
    running    amber    the loop is in this stage now (blinking in the UI)
    complete   green    the stage's artifact or successor exists
    stopped    amber    the run halted here by operator/budget/time
    failed     coral    the stage could not produce a result
    unrecorded grey     a completed run has no artifact for this stage
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA_VERSION = 1

#: The ordered spine. `label` is the console's word; `description` is what the
#: stage answers, shown when the operator selects it.
STAGES: Tuple[Dict[str, str], ...] = (
    {
        "id": "prompt",
        "label": "Prompt",
        "description": "Understand the question, ask only the clarifications "
                       "whose answers change the run, and record the plan.",
    },
    {
        "id": "literature_review",
        "label": "Literature review",
        "description": "Issue the planned queries, follow citation edges, and "
                       "acquire the full text of what survived.",
    },
    {
        "id": "refutation",
        "label": "Adversarial refutation",
        "description": "Search deliberately for contrary evidence so the "
                       "report cannot silently accept the first answer.",
    },
    {
        "id": "evidence_assessment",
        "label": "Evidence assessment",
        "description": "Score passages, rank sources by authority and profile, "
                       "and read citation contexts where a provider is enabled.",
    },
    {
        "id": "prompt_optimization",
        "label": "Prompt optimization",
        "description": "Review the scope, population and depth against what the "
                       "literature actually returned before writing.",
    },
    {
        "id": "synthesis",
        "label": "Synthesis",
        "description": "Bind each report sentence to an exact source span; no "
                       "sentence without a source survives.",
    },
    {
        "id": "verification",
        "label": "Verification",
        "description": "Check retractions, grounded and contradicted claims, "
                       "and write the verification artifact.",
    },
    {
        "id": "report",
        "label": "Report",
        "description": "Write the report, the claim table and the export the "
                       "operator reads.",
    },
)

STAGE_IDS = tuple(stage["id"] for stage in STAGES)
_STAGE_INDEX = {stage_id: i for i, stage_id in enumerate(STAGE_IDS)}
_LABELS = {stage["id"]: stage["label"] for stage in STAGES}
_DESCRIPTIONS = {stage["id"]: stage["description"] for stage in STAGES}

#: Phases before this Part did not record a `stage`. These are the phase names
#: the loop has always written, mapped onto the stage the phase is inside.
_PHASE_STAGE = {
    "planning": "prompt",
    "searching": "literature_review",
    "acquiring": "literature_review",
    "assessing": "evidence_assessment",
    "binding": "synthesis",
    "reporting": "verification",
}

_LIVE_PHASES = tuple(_PHASE_STAGE)
_TERMINAL_PHASES = ("completed", "failed", "halted", "error", "cancelled")

#: Halt reasons that are an operator or budget decision, not a defective stage.
_STOP_REASONS = frozenset({"operator_stop", "budget", "timeout", "auto_kill"})
_FAIL_REASONS = frozenset({"no_viable_path", "blind_spot", "locked",
                           "corrupt_session", "internal_error"})

_STATUS_COLOR = {
    "inactive": "muted",
    "running": "warn",
    "complete": "ok",
    "stopped": "warn",
    "failed": "alert",
    "unrecorded": "muted",
}

EVENT_LIMIT = 160
TRACE_LIMIT = 6000
_MESSAGE_LIMIT = 240
_DETAIL_LIMIT = 280
_TERM_STOP = frozenset("""
a an and are as at be been being but by can could did do does for from had has
have how if in into is it its may might more most not of on or our over such
than that the their them then there these they this those to was we were what
when where which while who why will with would your
""".split())

#: Verdicts that are a failed call. `empty` is a successful call that found
#: nothing, so it is a warning in the log and not an error in the metric strip.
_ERROR_VERDICTS = frozenset({"error", "blocked", "rate_limited", "too_large",
                             "key_unset", "endpoint_unset", "budget_exhausted",
                             "policy_blocked", "unsupported", "disabled",
                             "no_results"})


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _read_jsonl(path: Path, limit: int = TRACE_LIMIT) -> List[Dict[str, Any]]:
    """The last `limit` parsed lines of a JSONL file. A bad line is skipped."""
    try:
        with path.open("rb") as handle:
            handle.seek(0, 2)
            size = handle.tell()
            # A trace line is small; a 4 MiB tail holds far more than the cap.
            start = max(0, size - 4 * 1024 * 1024)
            handle.seek(start)
            data = handle.read()
    except OSError:
        return []
    rows: List[Dict[str, Any]] = []
    for raw in data.splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            value = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            continue
        if isinstance(value, dict):
            rows.append(value)
    return rows[-limit:]


def _text(value: Any, limit: int = _DETAIL_LIMIT) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _int(value: Any, default: Optional[int] = None) -> Optional[int]:
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and number not in (float("inf"), float("-inf")) else None


def _record_list(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    records = state.get("records")
    if isinstance(records, list):
        return [row for row in records if isinstance(row, dict)]
    return []


def _rounds(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    from adverge.retrieval.session import resolve_round_records

    rows: List[Dict[str, Any]] = []
    for sub in state.get("sub_questions") or []:
        if not isinstance(sub, dict):
            continue
        for row in sub.get("rounds") or []:
            if isinstance(row, dict):
                resolved = dict(row)
                resolved["records"] = resolve_round_records(state, row)
                rows.append(resolved)
    rows.sort(key=lambda row: _int(row.get("round"), 0) or 0)
    return rows


def _full_text(records: List[Dict[str, Any]]) -> int:
    count = 0
    for record in records:
        if record.get("sections") or record.get("text"):
            count += 1
    return count


def _artifacts(task_dir: Path) -> Dict[str, Any]:
    report = _read_json(task_dir / "report.json")
    verification = _read_json(task_dir / "verification_result.json")
    optimization = _read_json(task_dir / "prompt_optimization.json")
    graph = _read_json(task_dir / "citation_graph.json")
    return {
        "report": report if isinstance(report, dict) else None,
        "verification": verification if isinstance(verification, dict) else None,
        "optimization": optimization if isinstance(optimization, dict) else None,
        "graph": graph if isinstance(graph, dict) else None,
        "report_md": (task_dir / "report.md").is_file(),
        "claims": (task_dir / "claims.json").is_file(),
    }


def _optimization(state: Dict[str, Any], artifacts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    value = state.get("prompt_optimization")
    if isinstance(value, dict):
        return value
    return artifacts.get("optimization")


def _fact(label: str, value: Any) -> Dict[str, str]:
    return {"label": label,
            "value": "\u2014" if value is None or value == "" else str(value)}


def _stage_facts(stage_id: str, state: Dict[str, Any],
                 artifacts: Dict[str, Any], records: List[Dict[str, Any]],
                 rounds: List[Dict[str, Any]],
                 trace: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    plan = state.get("plan") if isinstance(state.get("plan"), dict) else {}
    answers = plan.get("answers") if isinstance(plan.get("answers"), dict) else {}
    if stage_id == "prompt":
        questions = plan.get("questions") if isinstance(plan.get("questions"), list) else []
        route = state.get("query_understanding") if isinstance(
            state.get("query_understanding"), dict) else {}
        brief = route.get("prompt_brief") if isinstance(
            route.get("prompt_brief"), dict) else {}
        return [
            _fact("plan version", state.get("plan_version") or plan.get("version")),
            _fact("clarifying questions", len(questions) if plan else None),
            _fact("defaults used", "yes" if plan.get("defaults_used") else (
                "no" if plan else None)),
            _fact("scope", answers.get("scope")),
            # Prompt understanding is a stage fact, not a hidden decision: the
            # operator sees the domain, the intent and the coverage before the
            # first search, and can tell a wrong route from an empty corpus.
            _fact("domain", route.get("domain")),
            _fact("intent", route.get("intent") or brief.get("intent")),
            _fact("coverage", route.get("coverage")),
            _fact("search brief", brief.get("search_query")),
        ]
    if stage_id == "literature_review":
        adapters = sorted({str(row.get("adapter") or "") for row in trace} - {""})
        search_rounds = [row for row in rounds if _int(row.get("round")) != 3]
        return [
            _fact("search rounds", len(search_rounds) or None),
            _fact("unique records", len(records) or None),
            _fact("full text", _full_text(records) or None),
            _fact("adapters", len(adapters) or None),
            _fact("source types", ", ".join(state.get("source_types") or []) or None),
        ]
    if stage_id == "refutation":
        contrary = 0
        for row in rounds:
            if _int(row.get("round")) == 3 and row.get("contradicts"):
                contrary += 1
        return [
            _fact("round 3", "recorded" if any(_int(r.get("round")) == 3 for r in rounds) else None),
            _fact("contrary rounds", contrary if rounds else None),
            _fact("verdict", state.get("refutation")),
        ]
    if stage_id == "evidence_assessment":
        graph = artifacts.get("graph") or {}
        papers = graph.get("papers") if isinstance(graph.get("papers"), dict) else {}
        checked = sum(1 for entry in papers.values()
                      if isinstance(entry, dict) and entry.get("status") == "ok"
                      and entry.get("citing_status") == "ok")
        return [
            _fact("ranked ids", len(state.get("ranked_ids") or []) or None),
            _fact("citation contexts", checked if papers else None),
            _fact("passage scoring", "recorded" if state.get("passage_scoring") else None),
        ]
    if stage_id == "prompt_optimization":
        opt = _optimization(state, artifacts) or {}
        return [
            _fact("status", opt.get("status")),
            _fact("focus terms", len(opt.get("focus_terms") or []) if opt else None),
            _fact("full-text sources", (opt.get("source_counts") or {}).get("full_text")),
            _fact("recommended depth", opt.get("recommended_depth")),
        ]
    if stage_id == "synthesis":
        report = artifacts.get("report") or {}
        counts = report.get("counts") if isinstance(report.get("counts"), dict) else {}
        return [
            _fact("claims", counts.get("claims") or state.get("report_counts", {}).get("claims")),
            _fact("sources cited", counts.get("sources_cited")),
            _fact("conflicts", len(state.get("conflicts") or []) or None),
        ]
    if stage_id == "verification":
        verify = artifacts.get("verification") or {}
        counts = verify.get("counts") if isinstance(verify.get("counts"), dict) else {}
        return [
            _fact("grounded", counts.get("grounded")),
            _fact("contradicted", counts.get("contradicted")),
            _fact("unverified", counts.get("unverified")),
        ]
    if stage_id == "report":
        report = artifacts.get("report") or {}
        counts = report.get("counts") if isinstance(report.get("counts"), dict) else {}
        path = task_dir_hint(state)
        size = None
        if path is not None and (path / "report.md").is_file():
            try:
                size = (path / "report.md").stat().st_size
            except OSError:
                size = None
        return [
            _fact("format", report.get("output_format") or state.get("output_format")),
            _fact("claims", counts.get("claims")),
            _fact("gaps", len(report.get("gaps") or []) if report else None),
            _fact("report bytes", size),
        ]
    return []


def task_dir_hint(state: Dict[str, Any]) -> Optional[Path]:
    """The directory named by a session, when it exists. Never guessed."""
    raw = state.get("task_dir") if isinstance(state, dict) else None
    if raw:
        return Path(str(raw))
    return None


def _trace(task_dir: Optional[Path], limit: int = TRACE_LIMIT) -> List[Dict[str, Any]]:
    if task_dir is None:
        return []
    return _read_jsonl(task_dir / "retrieval_trace.jsonl", limit)


def _current_stage(state: Dict[str, Any], artifacts: Dict[str, Any]) -> str:
    recorded = str(state.get("stage") or "")
    if recorded in _STAGE_INDEX:
        return recorded
    phase = str(state.get("phase") or "")
    if phase in _PHASE_STAGE:
        return _PHASE_STAGE[phase]
    reason = str(state.get("halted_reason") or "")
    if reason in ("blind_spot", "corrupt_session", "locked"):
        return "prompt"
    if reason in ("no_viable_path", "source_types_unavailable"):
        return "literature_review"
    if artifacts.get("report") or artifacts.get("report_md"):
        return "report"
    if artifacts.get("verification"):
        return "verification"
    if _optimization(state, artifacts):
        return "prompt_optimization"
    if artifacts.get("claims"):
        return "synthesis"
    if state.get("records"):
        return "evidence_assessment"
    return "literature_review" if state.get("question") else "prompt"


def _completed_flags(state: Dict[str, Any], artifacts: Dict[str, Any],
                     records: List[Dict[str, Any]],
                     rounds: List[Dict[str, Any]]) -> Dict[str, bool]:
    plan = state.get("plan") if isinstance(state.get("plan"), dict) else {}
    phase = str(state.get("phase") or "")
    beyond_planning = phase not in ("", "absent", "planning")
    beyond_literature = phase in ("binding", "reporting", "completed")
    refutation = str(state.get("refutation") or "not_run")
    return {
        "prompt": bool(plan.get("approved") or plan.get("questions") or beyond_planning),
        "literature_review": bool(rounds or records or beyond_literature),
        "refutation": refutation in ("done", "done_no_contrary"),
        "evidence_assessment": bool(
            artifacts.get("optimization") or artifacts.get("report") or
            artifacts.get("graph") or beyond_literature),
        "prompt_optimization": bool(_optimization(state, artifacts)),
        "synthesis": bool(artifacts.get("report") or artifacts.get("claims") or
                          phase == "completed"),
        "verification": bool(artifacts.get("verification")),
        "report": bool(artifacts.get("report") or artifacts.get("report_md")),
    }


def _stage_status(stage_id: str, position: int, current: str,
                  phase: str, flags: Dict[str, bool],
                  halted_reason: Optional[str]) -> str:
    current_pos = _STAGE_INDEX.get(current, 0)
    if phase in ("", "absent"):
        return "inactive"
    if phase == "completed":
        if flags.get(stage_id):
            return "complete"
        if stage_id == "prompt_optimization":
            return "unrecorded"
        # A completed run necessarily performed every stage before report; the
        # only honest exception is an artifact this build never wrote.
        return "complete" if position < _STAGE_INDEX["report"] else "unrecorded"
    if phase in _TERMINAL_PHASES:
        if position < current_pos:
            return "complete"
        if position > current_pos:
            return "inactive"
        if halted_reason in _STOP_REASONS:
            return "stopped"
        return "failed"
    if position < current_pos:
        return "complete"
    if position > current_pos:
        return "inactive"
    # The loop says it is here. An artifact that exists means the step finished
    # and the stage pointer has not advanced yet (the write is atomic; the
    # pointer follows).
    if flags.get(stage_id) and stage_id in ("prompt_optimization", "synthesis",
                                            "verification", "report"):
        return "complete"
    return "running"


def _detail_for(stage_id: str, state: Dict[str, Any], artifacts: Dict[str, Any],
                records: List[Dict[str, Any]], rounds: List[Dict[str, Any]]) -> str:
    if stage_id == "prompt":
        plan = state.get("plan") if isinstance(state.get("plan"), dict) else {}
        if not plan:
            return ""
        if plan.get("approved"):
            return "Plan approved; %d question(s) answered." % len(
                plan.get("questions") or [])
        return "Plan prepared; waiting for approval."
    if stage_id == "literature_review":
        search_rounds = [row for row in rounds if _int(row.get("round")) != 3]
        if not search_rounds:
            return ""
        queries = sum(len(row.get("queries") or []) for row in search_rounds)
        found = sum(len(row.get("records") or []) for row in search_rounds)
        return "%d search round(s) complete: %d queries, %d record(s)." % (
            len(search_rounds), queries, found)
    if stage_id == "refutation":
        verdict = str(state.get("refutation") or "not_run")
        return {
            "done": "Contrary evidence recorded.",
            "done_no_contrary": "Round 3 completed with no contrary record.",
            "not_run": "Round 3 has not run.",
            "running": "Round 3 is in progress.",
        }.get(verdict, verdict.replace("_", " "))
    if stage_id == "evidence_assessment":
        graph = artifacts.get("graph") or {}
        papers = graph.get("papers") if isinstance(graph.get("papers"), dict) else {}
        if papers:
            checked = sum(1 for row in papers.values()
                          if isinstance(row, dict) and row.get("status") == "ok"
                          and row.get("citing_status") == "ok")
            return "Citation contexts read for %d of %d source(s)." % (
                checked, len(papers))
        return "Ranked %d record(s)." % len(records) if records else ""
    if stage_id == "prompt_optimization":
        opt = _optimization(state, artifacts) or {}
        if not opt:
            return ""
        counts = opt.get("source_counts") or {}
        return "%d focus term(s); %d full-text source(s); recommended depth %s." % (
            len(opt.get("focus_terms") or []),
            _int(counts.get("full_text"), 0) or 0,
            opt.get("recommended_depth") or "standard")
    if stage_id == "synthesis":
        report = artifacts.get("report") or {}
        counts = report.get("counts") if isinstance(report.get("counts"), dict) else {}
        return "%d claim(s), %d cited source(s)." % (
            _int(counts.get("claims"), 0) or 0,
            _int(counts.get("sources_cited"), 0) or 0) if report else ""
    if stage_id == "verification":
        verify = artifacts.get("verification") or {}
        counts = verify.get("counts") if isinstance(verify.get("counts"), dict) else {}
        if not counts:
            return ""
        return "%d grounded, %d contradicted, %d unverified." % (
            _int(counts.get("grounded"), 0) or 0,
            _int(counts.get("contradicted"), 0) or 0,
            _int(counts.get("unverified"), 0) or 0)
    if stage_id == "report":
        if not (artifacts.get("report") or artifacts.get("report_md")):
            return ""
        report = artifacts.get("report") or {}
        counts = report.get("counts") if isinstance(report.get("counts"), dict) else {}
        return "%d claim(s); %d gap(s) named." % (
            _int(counts.get("claims"), 0) or 0,
            len(report.get("gaps") or []))
    return ""


def _trace_event(row: Dict[str, Any]) -> Dict[str, Any]:
    round_num = _int(row.get("round"), 0) or 0
    adapter = _text(row.get("adapter") or "retrieval", 60)
    verdict = _text(row.get("verdict") or "unknown", 40)
    if adapter == "steer":
        stage = "prompt_optimization"
    elif round_num == 3:
        stage = "refutation"
    else:
        stage = "literature_review"
    level = "ok" if verdict == "ok" else (
        "error" if verdict in _ERROR_VERDICTS else "warn")
    latency = _num(row.get("latency_ms"))
    cache = "cached" if row.get("cached") else "live"
    byte_count = _int(row.get("bytes"))
    detail = "round %d" % round_num
    if latency is not None:
        detail += " \u00b7 %d ms" % int(round(latency))
    detail += " \u00b7 " + cache
    if byte_count is not None:
        detail += " \u00b7 %d B" % byte_count
    return {
        "at": _num(row.get("ts")),
        "stage": stage,
        "level": level,
        "source": "trace",
        "message": "%s \u00b7 %s" % (adapter, verdict),
        "detail": _text(detail),
    }


def _plan_events(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    plan = state.get("plan") if isinstance(state.get("plan"), dict) else {}
    if not plan:
        return []
    rows: List[Dict[str, Any]] = []
    created = _num(plan.get("created_at"))
    questions = plan.get("questions") if isinstance(plan.get("questions"), list) else []
    rows.append({
        "at": created, "stage": "prompt", "level": "ok", "source": "plan",
        "message": "Plan prepared",
        "detail": _text("%d clarifying question(s); defaults printed." % len(questions)),
    })
    approved = _num(plan.get("approved_at"))
    if plan.get("approved") or approved is not None:
        rows.append({
            "at": approved, "stage": "prompt", "level": "ok", "source": "plan",
            "message": "Plan approved",
            "detail": _text("version %s" % (plan.get("version") or "?")),
        })
    route = state.get("query_understanding")
    if isinstance(route, dict) and route.get("domain"):
        sources = ", ".join(str(t) for t in (route.get("source_types") or []))
        rows.append({
            "at": created, "stage": "prompt",
            "level": "warn" if route.get("ambiguous") else "ok",
            "source": "query_understanding",
            "message": "Prompt understood: %s \u00b7 %s" % (
                route.get("domain"), route.get("intent") or "explanation"),
            "detail": _text("%s coverage; sources: %s%s" % (
                route.get("coverage") or "focused", sources or "\u2014",
                "; medical sources withheld" if route.get("medical_floor") is False
                and any(t in ("academic", "web") for t in (route.get("source_types") or []))
                else "")),
        })
    return rows


def _round_events(rounds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for row in rounds:
        number = _int(row.get("round"), 0) or 0
        stage = "refutation" if number == 3 else "literature_review"
        stamps = [_num(record.get("retrieved_at"))
                  for record in (row.get("records") or [])
                  if isinstance(record, dict)]
        stamps = [stamp for stamp in stamps if stamp is not None]
        rows.append({
            "at": max(stamps) if stamps else None,
            "stage": stage,
            "level": "warn" if row.get("contradicts") else "ok",
            "source": "session",
            "message": "Round %d complete" % number,
            "detail": _text("%d quer%s; %d record(s)%s" % (
                len(row.get("queries") or []),
                "y" if len(row.get("queries") or []) == 1 else "ies",
                len(row.get("records") or []),
                "; contrary evidence" if row.get("contradicts") else "")),
        })
    return rows


def _artifact_events(state: Dict[str, Any], artifacts: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    graph = artifacts.get("graph") or {}
    if graph:
        papers = graph.get("papers") if isinstance(graph.get("papers"), dict) else {}
        checked = sum(1 for entry in papers.values()
                      if isinstance(entry, dict) and entry.get("status") == "ok"
                      and entry.get("citing_status") == "ok")
        reason = ""
        if not checked:
            reasons = sorted({str(entry.get("reason") or "unavailable")
                              for entry in papers.values() if isinstance(entry, dict)})
            reason = " \u00b7 " + (", ".join(reasons)[:120] if reasons else "no citable source")
        rows.append({
            "at": _num(graph.get("generated_at")),
            "stage": "evidence_assessment",
            "level": "ok" if checked else "warn",
            "source": "citation_graph",
            "message": "Citation contexts",
            "detail": _text("%d of %d source(s) read%s" % (checked, len(papers), reason)),
        })
    opt = _optimization(state, artifacts) or {}
    if opt:
        counts = opt.get("source_counts") or {}
        rows.append({
            "at": _num(opt.get("generated_at")),
            "stage": "prompt_optimization",
            "level": "ok" if opt.get("status") == "completed" else "warn",
            "source": "prompt_optimizer",
            "message": "Scope review",
            "detail": _text("%s; %d focus term(s); depth %s" % (
                opt.get("status") or "unknown",
                len(opt.get("focus_terms") or []),
                opt.get("recommended_depth") or "standard")),
        })
        full_text = _int(counts.get("full_text"))
        if full_text is not None:
            rows[-1]["detail"] = _text(rows[-1]["detail"] +
                                       "; %d full-text source(s)" % full_text)
    report = artifacts.get("report") or {}
    if report:
        counts = report.get("counts") if isinstance(report.get("counts"), dict) else {}
        rows.append({
            "at": _num(report.get("generated_at")),
            "stage": "report",
            "level": "ok",
            "source": "report",
            "message": "Report written",
            "detail": _text("%d claim(s); %d cited source(s); %d gap(s)" % (
                _int(counts.get("claims"), 0) or 0,
                _int(counts.get("sources_cited"), 0) or 0,
                len(report.get("gaps") or []))),
        })
    verify = artifacts.get("verification") or {}
    if verify:
        counts = verify.get("counts") if isinstance(verify.get("counts"), dict) else {}
        rows.append({
            "at": _num(verify.get("generated_at")),
            "stage": "verification",
            "level": "ok" if not (_int(counts.get("contradicted"), 0) or 0) else "warn",
            "source": "verification",
            "message": "Verification complete",
            "detail": _text("%d grounded; %d contradicted; %d unverified" % (
                _int(counts.get("grounded"), 0) or 0,
                _int(counts.get("contradicted"), 0) or 0,
                _int(counts.get("unverified"), 0) or 0)),
        })
    return rows


def _lifecycle_events(state: Dict[str, Any],
                      artifacts: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    started = _num(state.get("started_at"))
    if started is not None:
        rows.append({
            "at": started, "stage": "prompt", "level": "ok", "source": "session",
            "message": "Run started",
            "detail": _text("question %s" % (state.get("question") or "")[:160]),
        })
    phase = str(state.get("phase") or "")
    if phase in _TERMINAL_PHASES:
        reason = state.get("halted_reason") or state.get("error") or ""
        rows.append({
            "at": _num(state.get("updated_at")),
            "stage": _current_stage(state, artifacts),
            "level": "ok" if phase == "completed" else (
                "warn" if reason in _STOP_REASONS else "error"),
            "source": "session",
            "message": "Run %s" % phase,
            "detail": _text(reason.replace("_", " ") if reason else ""),
        })
    return rows


def _event_order(row: Dict[str, Any]) -> Tuple[int, float]:
    at = _num(row.get("at"))
    return (0, at) if at is not None else (1, 0.0)


def _metrics(trace: List[Dict[str, Any]], state: Dict[str, Any],
             records: List[Dict[str, Any]]) -> Dict[str, Any]:
    latencies = [_num(row.get("latency_ms")) for row in trace]
    latencies = [value for value in latencies if value is not None]
    rounds = [_int(row.get("round"), 0) or 0 for row in trace]
    return {
        "requests": len(trace),
        "cache_hits": sum(1 for row in trace if row.get("cached") is True),
        "errors": sum(1 for row in trace
                      if str(row.get("verdict") or "") in _ERROR_VERDICTS),
        "avg_latency_ms": (int(round(sum(latencies) / len(latencies)))
                           if latencies else None),
        "rounds": max(rounds) if rounds else len(_rounds(state)) or None,
        "records": len(records) or None,
        "sources": len({str(row.get("retrieved_by") or "")
                        for row in records if row.get("retrieved_by")}) or None,
    }


def _events(state: Dict[str, Any], artifacts: Dict[str, Any],
            rounds: List[Dict[str, Any]],
            trace: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    rows.extend(_trace_event(row) for row in trace)
    rows.extend(_plan_events(state))
    rows.extend(_round_events(rounds))
    rows.extend(_artifact_events(state, artifacts))
    rows.extend(_lifecycle_events(state, artifacts))
    rows.sort(key=_event_order)
    return rows[-EVENT_LIMIT:]


def derive(task_dir: Path | str | None, state: Dict[str, Any] | None) -> Dict[str, Any]:
    """The pipeline object the status route returns.

    `task_dir` may be None; the function then reads only the session fields.
    No exception escapes: a console that cannot read an artifact shows the
    stages it can and leaves the rest `unrecorded`, which is the same rule every
    other route follows.
    """
    state = state if isinstance(state, dict) else {}
    path = Path(task_dir) if task_dir is not None else task_dir_hint(state)
    artifacts = _artifacts(path) if path is not None else {
        "report": None, "verification": None, "optimization": None,
        "graph": None, "report_md": False, "claims": False}
    records = _record_list(state)
    rounds = _rounds(state)
    trace = _trace(path)
    phase = str(state.get("phase") or "absent")
    current = _current_stage(state, artifacts)
    flags = _completed_flags(state, artifacts, records, rounds)
    halted_reason = state.get("halted_reason")
    stages: List[Dict[str, Any]] = []
    for position, spec in enumerate(STAGES):
        stage_id = spec["id"]
        status = _stage_status(stage_id, position, current, phase, flags,
                               halted_reason)
        facts = _stage_facts(stage_id, state, artifacts, records, rounds, trace)
        stages.append({
            "id": stage_id,
            "label": spec["label"],
            "description": spec["description"],
            "status": status,
            "tone": _STATUS_COLOR.get(status, "muted"),
            "detail": _detail_for(stage_id, state, artifacts, records, rounds),
            "facts": facts,
        })
    started = state.get("started_at")
    updated = state.get("updated_at")
    try:
        started_f = float(started) if started is not None else None
    except (TypeError, ValueError):
        started_f = None
    try:
        updated_f = float(updated) if updated is not None else None
    except (TypeError, ValueError):
        updated_f = None
    live = phase in _LIVE_PHASES
    if started_f is not None:
        end = updated_f if updated_f is not None else started_f
        elapsed = max(0.0, end - started_f)
    else:
        elapsed = None
    return {
        "schema_version": SCHEMA_VERSION,
        "phase": phase,
        "current": current if phase in _LIVE_PHASES or phase in _TERMINAL_PHASES else "",
        "started_at": started_f,
        "updated_at": updated_f,
        "running": live,
        "elapsed_seconds": round(elapsed, 1) if elapsed is not None else None,
        "stages": stages,
        "events": _events(state, artifacts, rounds, trace),
        "metrics": _metrics(trace, state, records),
    }


def empty() -> Dict[str, Any]:
    """The pipeline for a console with no session: eight grey stages, no events."""
    return {
        "schema_version": SCHEMA_VERSION,
        "phase": "absent",
        "current": "",
        "stages": [{
            "id": spec["id"], "label": spec["label"],
            "description": spec["description"], "status": "inactive",
            "tone": "muted", "detail": "",
            "facts": [_fact("status", "no run")],
        } for spec in STAGES],
        "events": [],
        "metrics": {"requests": None, "cache_hits": None, "errors": None,
                    "avg_latency_ms": None, "rounds": None, "records": None,
                    "sources": None},
    }
