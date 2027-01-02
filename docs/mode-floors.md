
# Mode floors, checked before a run

Three questions exist around a run. Two were already answered; this is the third.

    may this harness run now?      adverge/matrix/cells.py — cell + workflow membership
    did the run keep its quorum?   adverge/runner/engine.py::assert_effective_quorum
    can this workflow satisfy its mode?   adverge/matrix/floor.py   <- this

## Floors

    swarm_convergence 2 · swarm_relay 3 · swarm_sidekick 2 · swarm_solo 1 · swarm_verifier 2
    swarm_sequential 2 · swarm_phased 3 · swarm_tasktree 2

The phase-plan numbers are read from `engine.PLANS`, so there is one table and no second
copy to drift. `swarm_sequential` is a dedicated chain runner with no phase plan (PART 374);
its floor comes from the same `membership.policy.MODE_MIN_AGENTS` table that enforces it at
dispatch, not from a second number.
`explore_ac` is the exploration dispatcher's phase plan (floor 1); it is not a user-selectable
mode. Bare historical keys (`batch`, `rsi`) are not modes in this harness.

## Ask the question

    peerforge matrix floor --mode swarm_relay [--workflow default] [--json]
    peerforge doctor

```
ok   floor swarm_solo: 6 eligible, floor 1
ok   floor swarm_relay: 6 eligible, floor 3
```

A starved workflow prints the reason and exits 1:

```
FAIL floor swarm_relay: min_agents 3 exceeds the 2 eligible harness(es) in workflow 'default' (opencode, pi)
mode floors: 1 unsatisfiable
```

## Legacy mode cannot fail

A config with no cell ever configured resolves the whole roster, so every floor is satisfied
and `doctor` exits 0. That is what makes the check safe as a default rather than an opt-in:
an install that never touched the matrix cannot be broken by it.

## Library

```python
from adverge.matrix.floor import check, refusal, floor_for_mode

check(None, "swarm_relay")["ok"]        # False when the workflow is too small
refusal(None, "swarm_relay")            # the message an editor should refuse with, or None
floor_for_mode("swarm_relay")           # 3, from the phase plan
```

Specification: PART 365, INV-6059..6066, CHK-1546..1553.
