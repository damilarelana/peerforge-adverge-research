"""Research · Phased (AMS): explore apart, prove together, judge independently.

The integral layer is :class:`adverge.orchestration.phases.PhaseRunner`; this
module supplies the agent for one phase and keeps the mode's result shape.

A phase agent is **one direct completion** over the same provider route the
synthesis panel and the judge use: the AMS prover's agents are model calls with a
task, not whole research pipelines, and the first powered comparison (§43)
measured the research-pass composition as exhausting every run because the
"proof" under review was an extractive report the judge correctly rejected. The
research-pass composition is still reachable explicitly (``agent_kind:
"research_pass"`` or an injected ``pre_generate_fn``) so the measured §43
behaviour stays reproducible.

Cost is ``explorers + team*rounds + 1 + 1`` completions per attempt; a rejected
attempt repeats that with the ruled-out directions. The mode is opt-in; the
everyday default is unchanged.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from adverge.orchestration.runtime import ActivityRegistry, snapshot_from
from adverge.orchestration.patterns import (
    PatternRunner,
    classify_work,
    pattern as resolve_pattern,
)
from adverge.orchestration.phases import (
    DEFAULT_EXPLORERS,
    DEFAULT_MAX_RETRIES,
    DEFAULT_ROUNDS,
    DEFAULT_TEAM,
    DEFAULT_WORKERS,
    PhaseRunner,
)
from adverge.swarm import topology as swarm_topology

#: The AC mode one phase agent runs under. Frozen to solo so a phased attempt
#: costs what the phase plan says rather than multiplying hidden sub-modes.
DEFAULT_AGENT_MODE = "swarm_solo"

#: What one phase agent is. ``completion`` is the measured-corrected default
#: (one model call); ``research_pass`` is the composition §43 measured as
#: exhausting, kept explicit and reproducible rather than deleted.
DEFAULT_AGENT_KIND = "completion"


def _mode_config(config: Mapping[str, Any]) -> Dict[str, Any]:
    return dict(((config or {}).get("modes") or {}).get("swarm_phased") or {})


def _save_result(task_dir: Path, result: Mapping[str, Any]) -> None:
    """Persist the run record beside the mode's own artifacts.

    Every AC mode writes ``result.json`` so runs status, Swarm Activity, the
    Live Swarm Map fallback and the TUI lanes read the same record when the
    operator changes swarm mode. Failure to write is bookkeeping only; the
    mode's returned result stays authoritative.
    """
    try:
        task_dir.mkdir(parents=True, exist_ok=True)
        path = task_dir / "result.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(dict(result), indent=2, sort_keys=True,
                                  default=str) + "\n", encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def _int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _report_text(summary: Mapping[str, Any], root: Path) -> tuple:
    """The report path and its text for one phase agent, or an empty pair."""
    research = summary.get("research", summary) if isinstance(summary, Mapping) else {}
    if not isinstance(research, dict):
        research = {}
    path = ""
    report = research.get("report")
    if isinstance(report, dict):
        path = str(report.get("path") or "")
    candidate = Path(path) if path else root / "report.md"
    if not candidate.is_absolute():
        candidate = root / candidate
    text = ""
    if candidate.is_file():
        try:
            text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
    return (str(candidate) if candidate.is_file() else ""), text


def run_swarm_phased(task_id: str, task_description: str, config: Mapping[str, Any],
                     session_config: Optional[Mapping[str, Any]] = None,
                     graph: Any = None, cost_tracker: Any = None,
                     *, pre_generate_fn: Optional[Callable[..., Dict[str, Any]]] = None,
                     judge_fn: Optional[Callable[..., Dict[str, Any]]] = None,
                     **kwargs: Any) -> Dict[str, Any]:
    """Dispatch through the product entry.

    The dispatcher calls ``handler(task_id, description, config, session_config,
    graph, cost_tracker)`` and this adapter did not accept that arity, so the
    mode was unreachable through ``run_pipeline`` until the pilot harness called
    it and got a TypeError. ``graph``/``cost_tracker`` are accepted for parity and
    deliberately unused: the phase agents are separate research passes that own
    their own records.
    """
    from adverge.retrieval.session import tasks_root

    config = dict(config or {})
    session = dict(session_config or {})
    mode_cfg = _mode_config(config)
    root = Path(tasks_root())
    task_dir = root / str(task_id)
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "task.md").write_text(str(task_description), encoding="utf-8")
    from adverge.orchestration.task_coordination import TaskTreeRun

    coordination = TaskTreeRun.for_run(
        config=config, session=session, task_id=str(task_id), task_dir=task_dir,
        goal=str(task_description or ""),
        lead=str(session.get("coordination_lead") or mode_cfg.get("lead")
                 or "phased-lead"),
        default_enabled=True)

    def coordinated(agent: str, phase: str, label: str, fn):
        node = coordination.claim_leaf(agent, phase=phase, label=label)
        try:
            result = fn()
        except Exception as exc:
            coordination.land_leaf(agent, node, ok=False,
                                   evidence="%s: %s" % (type(exc).__name__, exc))
            raise
        text = ""
        if isinstance(result, Mapping):
            text = str(result.get("text") or result.get("artifact") or "")
        ok = bool(text.strip())
        coordination.land_leaf(agent, node, ok=ok,
                               evidence=str(result.get("artifact") or "agent text")
                               if isinstance(result, Mapping) else "agent result",
                               result=text[:200])
        return result
    injected_pass = pre_generate_fn is not None
    if pre_generate_fn is None:
        from adverge.retrieval.pipeline_hook import pre_generate
        pre_generate_fn = pre_generate

    category = str(session.get("category") or "general")
    agent_kind = str(session.get("phased_agent_kind")
                     or mode_cfg.get("agent_kind")
                     or ("research_pass" if injected_pass
                         else DEFAULT_AGENT_KIND))
    # Work-kind detection: recorded always; it selects the structure only when
    # the operator asked for `pattern: auto` (the default pattern is `general`).
    work = classify_work(
        task_description,
        hints={"work_kind": session.get("work_kind"),
               "task_kind": session.get("task_kind")
                            or (session.get("task_plan") or {}).get("task_kind")
                            or config.get("task_kind")})
    requested_pattern = str(session.get("pattern")
                            or mode_cfg.get("pattern") or "general")
    auto_pattern = bool(session.get("auto_pattern",
                                    mode_cfg.get("auto_pattern", False)))
    if requested_pattern == "auto" or auto_pattern:
        chosen_pattern = str(work["pattern"])
    else:
        chosen_pattern = str(resolve_pattern(requested_pattern).id)
    agent_mode = str(session.get("phased_agent_mode")
                     or mode_cfg.get("agent_mode") or DEFAULT_AGENT_MODE)
    explorers = _int(session.get("phased_explorers",
                                 mode_cfg.get("explorers")), DEFAULT_EXPLORERS)
    team = _int(session.get("phased_team", mode_cfg.get("team")), DEFAULT_TEAM)
    rounds = _int(session.get("phased_rounds", mode_cfg.get("rounds")), DEFAULT_ROUNDS)
    retries = _int(session.get("phased_max_retries",
                               mode_cfg.get("max_retries")), DEFAULT_MAX_RETRIES)
    workers = _int(session.get("phased_workers",
                               mode_cfg.get("workers")), DEFAULT_WORKERS)
    try:
        topology = swarm_topology.from_config(
            session, config, "swarm_phased",
            default=swarm_topology.TOPOLOGY_MESH)
    except swarm_topology.TopologyError as exc:
        failed = {"task_id": task_id, "mode": "swarm_phased",
                  "status": "failed", "error": "topology_invalid",
                  "detail": str(exc)}
        _save_result(task_dir, failed)
        return failed
    team_labels = ["member-%02d" % index for index in range(1, team + 1)]
    topology_payload = topology.to_dict()
    topology_payload["resolved"] = {
        "applied": chosen_pattern == "general",
        "graph": swarm_topology.topology_graph(
            team_labels, topology.for_phase("critique")),
    }
    forward = {key: session[key] for key in
               ("source_types", "depth", "output_format", "run_mode",
                "utility_modes", "assurance") if key in session}

    def complete(prompt: str, system: str = "") -> str:
        """One direct completion over the synthesis provider route, fail closed."""
        from adverge.inference import chat
        from adverge.retrieval import synthesize

        record, _provider_id, model = synthesize.route_for(config)
        if not isinstance(record, Mapping):
            raise RuntimeError("no provider route is configured for the phase agent")
        reply = chat.complete(record, prompt, model=str(model or ""),
                              system=system,
                              api_key=synthesize.synthesis_key_for(record),
                              # A reasoning model spends the budget before it
                              # emits text; the first re-measurement lost the
                              # composite task to finish_reason=length at 2048.
                              max_tokens=8192, temperature=0.1, timeout=240.0)
        text = str((reply or {}).get("text") or "")
        if not text.strip():
            raise RuntimeError("the phase agent returned no text")
        return text

    def run_agent(role: str, prompt: str, meta: Mapping[str, Any], scope) -> Dict[str, Any]:
        phase_name = str(meta.get("phase") or meta.get("step") or "phase")
        def _call() -> Dict[str, Any]:
            sub_id = "%s_phased_%02d_%s_%s" % (
                task_id, int(meta.get("attempt") or 1), meta.get("phase"), role)
            if agent_kind == "research_pass":
                options = dict(forward)
                options["mode"] = agent_mode
                summary = pre_generate_fn(sub_id, prompt, category, config,
                                          force=True, options=options) or {}
                artifact, text = _report_text(summary, root / sub_id)
                return {"artifact": artifact, "text": text,
                        "knowledge": "%s/%s" % (meta.get("phase"), role)}
            return {"text": complete(
                        prompt,
                        system="You are one agent in a phased problem-solving "
                               "structure. Answer the prompt directly and completely; "
                               "keep your response self-contained."),
                    "knowledge": "%s/%s" % (meta.get("phase"), role)}
        return coordinated(role, phase_name, "%s/%s" % (phase_name, role), _call)

    def judge_agent(role: str, prompt: str, meta: Mapping[str, Any], scope) -> Dict[str, Any]:
        """The independent verdict: one direct completion, fail closed."""
        phase_name = str(meta.get("phase") or meta.get("step") or "judge")
        def _call() -> Dict[str, Any]:
            return {"text": complete(
                prompt,
                system="You are an independent judge. Reply with exactly one VERDICT "
                       "line and the exact gap; do not restate the instruction.")}
        return coordinated(role, phase_name, "%s/%s" % (phase_name, role), _call)

    def check_agent(role: str, prompt: str, meta: Mapping[str, Any], scope) -> Dict[str, Any]:
        if judge_fn is None:
            return judge_agent(role, prompt, meta, scope)
        phase_name = str(meta.get("phase") or meta.get("step") or "check")
        return coordinated(role, phase_name, "%s/%s" % (phase_name, role),
                           lambda: judge_fn(role, prompt, meta, scope))

    runtime = ActivityRegistry(
        task_id, workers=workers,
        events_path=task_dir / "runtime" / "events.jsonl")

    if chosen_pattern != "general":
        # A task-specific pattern from the catalogue. The general structure keeps
        # the PhaseRunner path the measurements were taken on.
        pattern_inputs = {key: task_description
                          for key, _label in resolve_pattern(chosen_pattern).inputs}
        pattern_summary = PatternRunner(
            task_id=task_id, task_dir=task_dir, run_agent=run_agent,
            check=check_agent, pattern_id=chosen_pattern,
            runtime=runtime,
            inputs=pattern_inputs, work_kind=str(work["kind"]),
            workers=workers, goal=task_description,
            split_synthesis=bool(session.get("split_synthesis")
                                   or mode_cfg.get("split_synthesis", False))).run()
        result = {
            "task_id": task_id,
            "mode": "swarm_phased",
            "status": ("completed" if pattern_summary["status"] == "completed"
                       else pattern_summary["status"]),
            "verdict": ("ACCEPT" if pattern_summary["status"] == "completed"
                        else "REJECT"),
            "attempts": len(pattern_summary["attempts"]),
            "runtime": snapshot_from(runtime),
            "agent_mode": agent_mode,
            "agent_kind": agent_kind,
            "pattern": pattern_summary["pattern"],
            "pattern_name": pattern_summary["pattern_name"],
            "work_kind": pattern_summary["work_kind"],
            "work_kind_confidence": work["confidence"],
            "work_kind_evidence": work["evidence"],
            "work_kind_low_confidence": work["low_confidence"],
            "structure": pattern_summary["pattern_name"],
            "diversity": None,
            "phased": pattern_summary,
            "pattern_report": pattern_summary.get("report_path"),
            "final_output": pattern_summary["final_output"],
            "topology": topology_payload,
            "coordination": coordination.summary(),
        }
        if pattern_summary["status"] != "completed":
            result["reason"] = "; ".join(pattern_summary.get("unresolved") or [])                 or "pattern check not accepted"
        _save_result(task_dir, result)
        return result

    summary = PhaseRunner(
        task_id=task_id, task_dir=task_dir, run_agent=run_agent,
        judge=check_agent,
        runtime=runtime,
        explorers=explorers, team_size=team, rounds=rounds,
        max_retries=retries, workers=workers,
        goal=task_description,
        topology=topology.for_phase("critique")).run(task_description)
    result: Dict[str, Any] = {
        "task_id": task_id,
        "mode": "swarm_phased",
        "status": summary["status"],
        "verdict": summary["verdict"],
        "attempts": summary["attempts"],
        "runtime": snapshot_from(runtime),
        "agent_mode": agent_mode,
        "agent_kind": agent_kind,
        "pattern": chosen_pattern,
        "work_kind": work["kind"],
        "work_kind_confidence": work["confidence"],
        "work_kind_evidence": work["evidence"],
        "work_kind_low_confidence": work["low_confidence"],
        "structure": summary["structure"],
        "diversity": next(
            (row["diversity"] for row in reversed(summary["attempt_rows"])
             if isinstance(row.get("diversity"), dict)), None),
        "phased": summary,
        "final_output": summary["final_output"],
        "topology": topology_payload,
        "coordination": coordination.summary(),
    }
    if summary["status"] != "completed":
        result["reason"] = summary.get("reason") or "not accepted"
    _save_result(task_dir, result)
    return result


run = run_swarm_phased
