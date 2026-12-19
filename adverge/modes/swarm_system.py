"""Research · System (W7): five fixed roles over the research loop.

Each role receives the bounded handoff from the previous role, runs the
deep-research loop under a role-specific prompt, and writes its report. The
integral ``SystemRunner`` owns the fixed role order, fresh scopes and handoffs.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from adverge.orchestration.system import ROLES, SystemRunner


def _artifact_from(summary: Mapping[str, Any], task_dir: Path) -> str:
    report = summary.get("report") if isinstance(summary, Mapping) else None
    path = report.get("path") if isinstance(report, dict) else ""
    candidate = Path(str(path)) if path else task_dir / "report.md"
    if not candidate.is_absolute():
        candidate = task_dir / candidate
    if not candidate.is_file():
        raise FileNotFoundError("system role wrote no report: %s" % candidate)
    return str(candidate)


def run_swarm_system(task_id: str, task_description: str, config: Mapping[str, Any],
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
    if pre_generate_fn is None:
        from adverge.retrieval.pipeline_hook import pre_generate
        pre_generate_fn = pre_generate

    def run_role(role: str, handoff: Dict[str, Any], scope) -> Dict[str, Any]:
        sub_id = "%s_system_%s" % (task_id, role)
        prior = ", ".join(str(item) for item in (handoff.get("artifacts") or []))
        prompt = "%s\n\nSystem role: %s\nUpstream artifacts: %s" % (
            task_description, role, prior or "(none)")
        options = {"mode": "swarm_convergence",
                   "depth": session.get("depth", "standard")}
        summary = pre_generate_fn(
            sub_id, prompt, str(session.get("category") or "general"), config,
            force=True, options=options) or {}
        research = summary.get("research", summary)
        if not isinstance(research, dict):
            research = {"phase": "absent"}
        artifact = _artifact_from(research, root / sub_id)
        return {"artifact": artifact,
                "knowledge": "role=%s phase=%s" % (role, research.get("phase")),
                "research": research}

    summary = SystemRunner(task_id=task_id, task_dir=task_dir,
                           run_role=run_role, goal=task_description).run()
    final = task_dir / "final" / "stage_output.md"
    if summary["roles"]:
        final.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy(summary["roles"][-1]["artifact"], final)
        except OSError:
            pass
    return {"task_id": task_id, "mode": "swarm_system",
            "status": "completed" if summary["completed"] else "failed",
            "roles": list(ROLES), "system": summary,
            "final_output": str(final) if final.is_file() else ""}


run = run_swarm_system
