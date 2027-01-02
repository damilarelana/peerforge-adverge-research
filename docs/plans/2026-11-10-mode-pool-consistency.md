# Mode pools in research — already there, with one inconsistency to close

The other repos needed a new page: they read `config["agents"]` per mode, so restricting
a mode meant restricting the pipeline. **Research does not have that problem**, and this
note records the measurement so nobody builds a second mechanism beside a working one.

## What already exists

    adverge/matrix/cells.py    one cell per harness (harness → LLM), resolved in four
                               layers: matrix, switch, workflow, runtime
    cells.members(workflow)    the roster filtered to a workflow — this *is* the pool
    cells.membership_map()     harness → LLM for a workflow
    adverge/membership/*       withdraw / restore / withdrawals, with reasons
    peerforge/agent_cli.py     the CLI face: state, withdraw, restore, withdrawals
    /api/v3/membership/*       the same operations over HTTP

So "map each AC mode to a pool of harnesses" is already expressible: a workflow's
membership is its pool, and the matrix refuses a harness that is not on the roster
(INV-601/602). Building a parallel `modes.<mode>.pool` here would create two answers to
one question — exactly the failure the other repos were fixed out of.

## The one real gap

The minimum is a **code constant**, not a setting:

    adverge/runner/engine.py    swarm_convergence 2 · swarm_relay 3 · swarm_sidekick 2
                                swarm_solo 1 · swarm_verifier 2 · batch 1

Nothing checks that a workflow's membership can satisfy the minimum of the mode that
runs it. An operator can withdraw harnesses until `swarm_relay` needs three critics from
a pool of two; the pipeline then fails at dispatch, after the work has started, instead
of refusing the edit.

The other repos refuse at save time with the reason (`min_agents 3 exceeds the 2 agents
in the pool`). Research should do the same: when a membership edit would leave a
workflow smaller than the highest `min_agents` among the modes it serves, refuse and
name both numbers.

## Shape of the fix (not implemented)

1. `engine.MODES` stays the source of the numbers — one table, not two.
2. A guard next to the membership write path: `len(members(workflow)) >= max(min_agents)`
   for the modes bound to that workflow, refused with the two numbers.
3. A doctor check for the same condition, so an existing install finds out before a run.
4. A test that a refused edit leaves the membership file untouched.

Status: design only. The measurement above (ROSTER of six, four-layer resolution,
membership CLI and routes, `PhasePlan.min_agents`) is the input, and it says the work
here is a consistency check — not a new surface.
