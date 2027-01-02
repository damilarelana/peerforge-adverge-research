#!/usr/bin/env python3
"""`swarm_sequential` mode runner (plan v1.5 §6.4).

One task, one tree, one harness per pass, committed between passes. No harness
repeats; the chain is bounded by the active pool.

This module is a thin delegator to :func:`adverge.runner.chain.run`, exactly as
`swarm_solo` delegates to `adverge.runner.engine.run_plan`: the chain holds no
phase logic of its own here, so the dispatcher, the tests and the status surfaces
all read the same implementation. It deliberately imports neither
`adverge.orchestrator` nor `adverge.pipeline.entry` (CHK-145/CHK-146).

The six dispatcher arguments are forwarded unchanged. `task_dir` and `repo_root`
are forwarded from `session_config` when the transport resolved them, so a CLI
run launched from a subdirectory records into the same `tasks_root()` the console
reads (T-SEQ-59).
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

MODE = "swarm_sequential"


def run(task_id: str, task_description: str,
        config: Optional[Mapping[str, Any]] = None,
        session_config: Optional[Mapping[str, Any]] = None,
        graph: Any = None, cost_tracker: Any = None) -> Dict[str, Any]:
    """Execute one sequential chain. `cost_tracker` is the shared chain tracker."""
    session = dict(session_config or {})
    session.setdefault("mode", MODE)
    # Resolve the chain module at call time, exactly like every other mode
    # module delegates: this keeps the mode importable on its own and lets a
    # caller (the dispatcher's tests) substitute the chain implementation.
    chain = importlib.import_module("adverge.runner.chain")
    repo_root = session.get("repo_root")
    task_dir = session.get("task_dir")
    return chain.run(
        task_id, task_description,
        config=config,
        session_config=session,
        graph=graph, cost_tracker=cost_tracker,
        repo_root=Path(repo_root) if repo_root else None,
        task_dir=Path(task_dir) if task_dir else None,
    )


#: Documented symbol the v9.10 specification samples import. The dispatcher
#: calls :func:`run`; this alias keeps the spec's named-runner examples
#: executable instead of raising ImportError.
run_swarm_sequential = run
