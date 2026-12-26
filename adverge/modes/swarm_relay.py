#!/usr/bin/env python3
"""`swarm_relay` mode runner (PART 318 §318.4).

Plan: three fixed roles (generator, tester, fixer) generate and one VERIFY; no cross-critique, per the fixed-role contract
Floor: 3 agent(s). Delegates to `adverge.runner.engine.run_plan`; this
module holds no phase logic of its own, so the loss hook cannot be skipped by a
mode that forgets to call it.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from adverge.runner.engine import plan_for, run_plan

MODE = "swarm_relay"


def run(task_id: str, task_description: str,
        config: Optional[Mapping[str, Any]] = None,
        session_config: Optional[Mapping[str, Any]] = None,
        graph: Any = None, cost_tracker: Any = None) -> Dict[str, Any]:
    """Execute one task in this mode. `cost_tracker` is accepted for signature parity."""
    session = dict(session_config or {})
    session.setdefault("mode", MODE)
    return run_plan(task_id, task_description, config=config,
                    session_config=session, plan=plan_for(MODE), graph=graph,
                    cost_tracker=cost_tracker)


#: Documented symbol the v9.10 specification samples import. The dispatcher
#: calls :func:`run`; this alias keeps the spec's named-runner examples
#: executable instead of raising ImportError.
run_swarm_relay = run
