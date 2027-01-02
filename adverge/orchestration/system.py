"""System orchestration (W7): fixed roles, fresh context, role handoffs.

``SystemRunner`` runs the five fixed roles in order. Each role gets its own
``InvocationScope`` and sees only the bounded handoff from the previous role —
never the previous role's transcript. A role without an existing artifact is a
failed System run; a failed role stops the sequence rather than silently
skipping it.

The runner takes a ``run_role`` callable. Adapters supply the repo's pipeline;
tests supply fakes. ``INTEGRAL`` is the measured fact the capability reads.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

#: The capability contract reads this. A script wrapper does not get to set it.
INTEGRAL = True

ROLES: tuple = ("orchestrator", "critic", "executor", "verifier", "archivist")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


@dataclass
class RoleResult:
    role: str
    status: str                 # completed / failed
    artifact: str = ""
    error: str = ""
    invocation: str = ""
    handoff: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"role": self.role, "status": self.status,
                "artifact": self.artifact, "error": self.error,
                "invocation": self.invocation, "handoff": self.handoff}


class SystemRunner:
    """Run fixed roles with a fresh scope and bounded handoff per role."""

    def __init__(self, *, task_id: str, task_dir: Path | str,
                 run_role: Callable[[str, Dict[str, Any], Any], Dict[str, Any]],
                 goal: str = "", window: Optional[int] = None,
                 roles: Sequence[str] = ROLES) -> None:
        self.task_id = str(task_id)
        self.task_dir = Path(task_dir)
        self.run_role = run_role
        self.goal = str(goal or "")
        self.window = window
        self.roles = tuple(roles)
        if self.roles != tuple(ROLES):
            raise ValueError("System roles are fixed: %s" % (ROLES,))

    def run(self) -> Dict[str, Any]:
        from adverge.runner.invocation import InvocationScope

        rows: List[RoleResult] = []
        handoff: Dict[str, Any] = {
            "goal": self.goal,
            "prior_role": "",
            "artifacts": [],
            "constraints": ["fixed roles", "fresh context per role",
                            "handoff is bounded, not a transcript"],
        }
        stopped_at = ""
        for index, role in enumerate(self.roles, 1):
            role_dir = self.task_dir / "system" / "roles" / ("%02d-%s" % (index, role))
            role_dir.mkdir(parents=True, exist_ok=True)
            scope = InvocationScope.begin(
                role_dir, task_id=self.task_id,
                invocation_id="%s.system.%s" % (self.task_id, role),
                harness="system", phase=role, window=self.window,
                goal=self.goal or role,
                constraints=("fixed role", "fresh context", "artifact required"),
                refs=tuple(str(item) for item in handoff.get("artifacts") or []))
            scope.observe(json.dumps(handoff, sort_keys=True, default=str)[:4000])
            result = RoleResult(role=role, status="failed",
                                invocation=scope.invocation_id)
            try:
                payload = self.run_role(role, handoff, scope)
                if not isinstance(payload, dict):
                    raise TypeError("run_role must return a dict")
                artifact = str(payload.get("artifact") or "")
                if not artifact:
                    raise ValueError("role produced no artifact")
                artifact_path = Path(artifact)
                if not artifact_path.is_absolute():
                    artifact_path = self.task_dir / artifact_path
                if not artifact_path.is_file():
                    raise FileNotFoundError("role artifact is missing: %s" % artifact)
                result.artifact = str(artifact_path)
                scope.effect("artifact", str(artifact_path))
                result.status = "completed"
                scope.handoff(status="completed",
                              pending=[self.roles[index] if index < len(self.roles) else "done"],
                              evidence=[{"artifact": result.artifact,
                                         "role": role}])
                completed = scope.complete(status="completed")
                result.handoff = str((scope.dir / "handoff.json"))
                handoff = {
                    "goal": self.goal,
                    "prior_role": role,
                    "artifacts": list(handoff.get("artifacts") or []) + [result.artifact],
                    "constraints": list(handoff.get("constraints") or []),
                    "knowledge": str(payload.get("knowledge") or "")[:600],
                    "effect": {"artifact": result.artifact,
                               "invocation_ok": bool(completed.get("ok"))},
                }
            except Exception as exc:  # noqa: BLE001 - one failed role stops System
                result.error = "%s: %s" % (type(exc).__name__, exc)
                result.status = "failed"
                scope.handoff(status="failed",
                              pending=["retry from this role's handoff"],
                              evidence=[{"error": result.error[:200]}])
                scope.complete(status="failed")
                stopped_at = role
                rows.append(result)
                _write_json(role_dir / "result.json", result.as_dict())
                break
            rows.append(result)
            _write_json(role_dir / "result.json", result.as_dict())

        completed_all = len(rows) == len(self.roles) and all(
            row.status == "completed" for row in rows)
        summary = {
            "task_id": self.task_id,
            "mode": "swarm_system",
            "roles": [row.as_dict() for row in rows],
            "role_order": list(self.roles),
            "completed": completed_all,
            "stopped_at": stopped_at,
            "artifacts": [row.artifact for row in rows if row.artifact],
            "status": "completed" if completed_all else "failed",
        }
        _write_json(self.task_dir / "system" / "summary.json", summary)
        _write_json(self.task_dir / "system" / "final_handoff.json", handoff)
        return summary
