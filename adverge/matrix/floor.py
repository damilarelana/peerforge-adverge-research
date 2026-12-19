"""Can this workflow's membership satisfy the floor of the mode that will run it?

The matrix already answers *may this harness be used right now*, and the runner enforces
a quorum when a run starts (`assert_effective_quorum`). What was missing is the question
in between: an operator can withdraw harnesses until `swarm_relay` wants three critics from
a membership of two, and the failure arrives at dispatch, after work has started, instead
of at the edit.

This module is that check, callable from a doctor probe, a route guard or the CLI. It
reads the numbers from `engine.PLANS` rather than restating them: one table, not two.
"""
from __future__ import annotations

from typing import Any, List, Mapping, Optional

from adverge.matrix.cells import DEFAULT_WORKFLOW, MatrixState
from adverge.runner.engine import PLANS


def floor_for_mode(mode: str) -> int:
    """The mode's minimum, from the phase plan that actually enforces it.

    Every accepted spelling normalises before lookup, so `full_ac`, `FULL_AC`
    and `swarm-convergence` all answer from the `swarm_convergence` plan. A
    dedicated runner with no phase plan (`swarm_sequential`, PART 374) answers
    from the same floor table `membership.policy` enforces at dispatch.
    """
    from adverge.modes.aliases import normalize_mode

    canonical = str(normalize_mode(mode))
    plan = PLANS.get(canonical)
    if plan is not None:
        return int(plan.min_agents)
    # A dedicated runner has no phase plan but does have a floor: the mode's
    # minimum is the same number `membership.policy` enforces at dispatch.
    from adverge.modes.registry import PORTED_MODES
    from adverge.membership.policy import MODE_MIN_AGENTS

    if canonical in PORTED_MODES and canonical in MODE_MIN_AGENTS:
        return int(MODE_MIN_AGENTS[canonical])
    raise KeyError("unknown mode: %s (known: %s)"
                   % (canonical, ", ".join(sorted(PLANS))))


def check(
    config: Optional[Mapping[str, Any]],
    mode: str,
    workflow: str = DEFAULT_WORKFLOW,
    runtime: Optional[Mapping[str, Mapping[str, Any]]] = None,
    state: Optional[MatrixState] = None,
) -> dict:
    """Eligible members for `workflow` against `mode`'s floor.

    Legacy mode (no cell ever configured) resolves the whole roster, which is the
    behaviour an unconfigured install has always had — so this check cannot fail an
    install that never touched the matrix.
    """
    floor = floor_for_mode(mode)
    from adverge.modes.aliases import normalize_mode

    canonical = str(normalize_mode(mode))
    state = state if state is not None else MatrixState.from_config(config)
    rows = state.effective(workflow, runtime=runtime)
    eligible: List[str] = [row.harness for row in rows if getattr(row, "eligible", False)]
    ok = len(eligible) >= floor
    out = {
        "ok": ok,
        "mode": canonical,
        "workflow": str(workflow),
        "floor": floor,
        "eligible": len(eligible),
        "harnesses": eligible,
        "matrix_mode": state.mode(),
    }
    if not ok:
        out["reason"] = ("min_agents %d exceeds the %d eligible harness(es) in workflow "
                         "'%s' (%s)" % (floor, len(eligible), workflow,
                                        ", ".join(eligible) or "none"))
    return out


def refusal(config: Optional[Mapping[str, Any]], mode: str,
            workflow: str = DEFAULT_WORKFLOW) -> Optional[str]:
    """The message an editor should refuse with, or None when the edit is safe."""
    result = check(config, mode, workflow)
    return None if result["ok"] else result["reason"]
