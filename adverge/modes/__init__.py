"""Mode runners: one thin module per mode, one shared engine (PART 318 §318.4).

Each module exists so `adverge.orchestrator._build_modes_registry` finds a `run`
callable at the documented import path. The behaviour lives in
`adverge.runner.engine`, so a mode module states only its phase plan and its
floor — the two things that actually differ between modes.
"""

from typing import Dict, List

from adverge.runner.engine import PLANS, PhasePlan, plan_for, run_plan  # noqa: F401

__all__ = ["PLANS", "PhasePlan", "available", "describe", "plan_for", "run_plan"]

#: Modes that ship a module in this package. `explore_ac` has a phase plan in
#: the engine but no dedicated module here: its caller lives in
#: `adverge.orchestration`, which this tree does not yet materialise.
RUNNERS: tuple = ("swarm_convergence", "swarm_relay", "swarm_sequential", "swarm_sidekick",
                  "swarm_verifier", "swarm_solo", "swarm_phased", "swarm_tasktree")


#: Modes with a dedicated runner instead of an `engine.PLANS` phase plan.
#: `swarm_sequential` is the chain loop (PART 374); a `PLANS` row would make
#: `run_plan` execute it as a phase plan, which is not what the mode is. It is
#: still *ported*: `available()` lists it, `describe()` answers for it, and
#: `engine.plan_for()` refuses it with `MODE_DEDICATED_RUNNER` (naming this
#: table's runner) rather than the `UNKNOWN_MODE` a ported id must never get.
DEDICATED_RUNNERS = {
    # The AMS phased structure is a dedicated runner, not a phase plan: it
    # composes whole research passes (explore / prove / judge) rather than
    # running phases inside one pass.
    "swarm_phased": {
        "runner": "adverge.modes.swarm_phased",
        "min_agents": 3,
        "critique": False,
        "revise": False,
        "verify": True,
        "max_rounds": 1,
    },
    "swarm_sequential": {
        "runner": "adverge.runner.chain",
        "min_agents": 2,
        "critique": False,
        "revise": False,
        "verify": True,
        "max_rounds": 1,
    },
    # lead/helper task-tree swarm: shared five-table coordination,
    # claim leases, split/land/roll-up and lead synthesis. Direct completions,
    # so it is a dedicated runner rather than one PhasePlan.
    "swarm_tasktree": {
        "runner": "adverge.modes.swarm_tasktree",
        "min_agents": 2,
        "critique": False,
        "revise": False,
        "verify": False,
        "max_rounds": 1,
    },
}


def available() -> List[str]:
    """Modes a caller can dispatch to right now, in a stable order.

    A mode is dispatchable when it has a module in this package: the phase-plan
    modes are all in `RUNNERS`, and the dedicated chain runner is in
    `RUNNERS` without a `PLANS` entry.
    """
    return [name for name in RUNNERS if name in PLANS or name in DEDICATED_RUNNERS]


def describe(mode: str) -> Dict[str, object]:
    """The plan for one mode, as data. An unknown mode is refused by `plan_for`.

    A dedicated runner has no phase plan; its facts come from the mode floor and
    the runner module, and `declared` is false because `PLANS` does not carry it.
    """
    from adverge.modes.aliases import normalize_mode

    canonical = str(normalize_mode(mode))
    dedicated = DEDICATED_RUNNERS.get(canonical)
    if dedicated is not None:
        return {
            "mode": canonical,
            "declared": False,
            "plan": None,
            "runner": dedicated["runner"],
            "dedicated_runner": True,
            "min_agents": dedicated["min_agents"],
            "critique": dedicated["critique"],
            "revise": dedicated["revise"],
            "verify": dedicated["verify"],
            "max_rounds": dedicated["max_rounds"],
            "select": None,
        }
    plan = plan_for(canonical)
    return {
        "mode": canonical,
        "declared": canonical in PLANS,
        "plan": plan.name,
        "dedicated_runner": False,
        "min_agents": plan.min_agents,
        "critique": plan.critique,
        "revise": plan.revise,
        "verify": plan.verify,
        "max_rounds": plan.max_rounds,
        "select": plan.select,
    }
