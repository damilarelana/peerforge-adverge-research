"""Research · RSI (W6): improve retrieval/synthesis with measured trials.

Each trial runs the deep-research loop under a declared depth/prompt strategy.
The artifact is the report; the deterministic measurement is the report's
claims/citations/gaps record, never a model's self-assessment. The integral
``RSIRunner`` owns the per-trial scope, handoff and bounded knowledge summary.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from adverge.orchestration.rsi import RSIRunner, Trial, score_report

DEFAULT_TRIALS = (
    {"label": "standard", "depth": "standard"},
    {"label": "deep", "depth": "deep"},
)


def _artifact_from(summary: Mapping[str, Any], task_dir: Path) -> str:
    report = summary.get("report") if isinstance(summary, Mapping) else None
    path = report.get("path") if isinstance(report, dict) else ""
    candidate = Path(str(path)) if path else task_dir / "report.md"
    if not candidate.is_absolute():
        candidate = task_dir / candidate
    if not candidate.is_file():
        raise FileNotFoundError("research trial wrote no report: %s" % candidate)
    return str(candidate)


def run_swarm_rsi(task_id: str, task_description: str, config: Mapping[str, Any],
                  session_config: Optional[Mapping[str, Any]] = None,
                  *, pre_generate_fn: Optional[Callable[..., Dict[str, Any]]] = None,
                  **kwargs: Any) -> Dict[str, Any]:
    from adverge.retrieval.session import tasks_root

    config = dict(config or {})
    session = dict(session_config or {})
    root = Path(tasks_root())
    task_dir = root / str(task_id)
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "task.md").write_text(str(task_description), encoding="utf-8")
    cfg = ((config.get("modes") or {}).get("swarm_rsi") or {})
    strategies = session.get("rsi_trials") or cfg.get("trials") or DEFAULT_TRIALS
    max_trials = max(1, min(4, int(session.get("max_trials") or
                                   cfg.get("max_trials") or 2)))
    threshold = float(session.get("improvement_threshold") or
                      cfg.get("improvement_threshold") or 0.02)
    # Winner's-curse gate (AMS). Off by default; an operator opts in by asking
    # for at least two repeat measurements of the reference and of a candidate
    # that beat it on its single measurement. Each repeat is a full trial, so
    # this is deliberately explicit rather than a hidden default.
    revalidate_runs = int(session.get("revalidate_runs") or
                          cfg.get("revalidate_runs") or 0)
    strategies = list(strategies)[:max_trials]
    if pre_generate_fn is None:
        from adverge.retrieval.pipeline_hook import pre_generate
        pre_generate_fn = pre_generate

    def run_trial(trial: Trial, scope) -> Dict[str, Any]:
        strategy = strategies[trial.index - 1]
        options = dict(strategy) if isinstance(strategy, Mapping) else {
            "depth": str(strategy)}
        options.setdefault("mode", "swarm_convergence")
        sub_id = "%s_rsi_%s" % (task_id, trial.trial_id)
        summary = pre_generate_fn(
            sub_id, task_description,
            str(session.get("category") or "general"), config,
            force=True, options=options) or {}
        research = summary.get("research", summary)
        if not isinstance(research, dict):
            research = {"phase": "absent"}
        artifact = _artifact_from(research, root / sub_id)
        return {"artifact": artifact,
                "knowledge": "depth=%s phase=%s" % (
                    options.get("depth"), research.get("phase")),
                "research": research, "summary": summary,
                "options": options, "trial_index": trial.index}

    def revalidate(artifact: str, payload: Dict[str, Any]) -> list:
        """Re-measure the same strategy ``revalidate_runs`` times, from scratch."""
        options = dict(payload.get("options") or {})
        options.setdefault("mode", "swarm_convergence")
        scores = []
        for repeat in range(1, max(2, revalidate_runs) + 1):
            sub_id = "%s_rsi_reval_%02d_%02d" % (
                task_id, int(payload.get("trial_index") or 0), repeat)
            summary = pre_generate_fn(
                sub_id, task_description,
                str(session.get("category") or "general"), config,
                force=True, options=options) or {}
            research = summary.get("research", summary)
            if not isinstance(research, dict):
                research = {"phase": "absent"}
            report = _artifact_from(research, root / sub_id)
            scores.append(score_report(research, report))
        return scores

    trials = [Trial(index=index, description=task_description,
                    strategy=json.dumps(strategies[index - 1], sort_keys=True,
                                        default=str))
              for index in range(1, len(strategies) + 1)]
    summary = RSIRunner(
        task_id=task_id, task_dir=task_dir, mode="swarm_rsi",
        run_trial=run_trial,
        measure=lambda payload, trial: score_report(payload["research"],
                                                     payload["artifact"]),
        max_trials=max_trials, accept_at=threshold,
        revalidate=revalidate if revalidate_runs >= 2 else None,
        goal=task_description).run(trials)
    # Only an accepted trial may be published as the improvement. A trial whose
    # single favourable measurement did not survive re-evaluation is not an
    # answer, and neither is a rejected best-of. When nothing was accepted the
    # baseline (the first, pre-improvement report) is what the run actually has.
    accepted_rows = [row for row in summary["results"]
                     if row.get("status") == "accepted" and row.get("artifact")]
    baseline_rows = [row for row in summary["results"]
                     if row.get("status") == "baseline" and row.get("artifact")]
    published = (accepted_rows[-1] if accepted_rows
                 else (baseline_rows[0] if baseline_rows else None))
    final = task_dir / "final" / "stage_output.md"
    if published:
        final.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy(published["artifact"], final)
        except OSError:
            published = None
    result = {
        "task_id": task_id, "mode": "swarm_rsi",
        "status": "completed" if summary["status"] == "completed" else "failed",
        "outer_rounds": summary["trials"],
        "accepted": summary["improved"],
        "improvement": 0.0 if summary["baseline"] is None else
                       round((summary["best"] or 0.0) - summary["baseline"], 6),
        "rsi": summary,
        "final_output": str(final) if final.is_file() else "",
    }
    if published:
        result["best_artifact"] = published["artifact"]
        result["published_status"] = published["status"]
    return result


run = run_swarm_rsi
