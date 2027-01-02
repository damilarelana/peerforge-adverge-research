# Mode naming

One canonical machine id per mode; every other spelling is an ingress form.
`adverge/modes/aliases.py` is the shared contract (byte-identical across the
five harnesses) and `adverge/modes/registry.py` states which of those modes
*this* harness ports.

## Ported here

| Canonical id | Long label | Short | Floor |
| --- | --- | --- | --- |
| `swarm_convergence` | Swarm · Convergence | Convergence | 2 |
| `swarm_relay` | Swarm · Relay | Relay | 3 |
| `swarm_sidekick` | Swarm · Sidekick | Sidekick | 2 |
| `swarm_solo` | Swarm · Solo | Solo | 1 |
| `swarm_verifier` | Swarm · Verifier | Verifier | 2 |
| `swarm_sequential` | Swarm · Sequential | Sequential | 2 |
| `swarm_phased` | Swarm · Phased | Phased | 3 |
| `swarm_tasktree` | Swarm · Task Tree | Task Tree | 2 |

`swarm_phased` is the opt-in Agent Management Science structure (PART 488): an
independent exploration phase, a coupled team with a blind first round, an
independent judge and a bounded retry from an archived search state. It is the
one mode added for that structure; it is not the default and it changes no other
mode's plan. It runs through `adverge/orchestration/phases.py` from the `run`
handler of `adverge/modes/swarm_phased.py`, and its floor is 3 because a
structure with fewer phases is not the structure. **Measured status:** after the phase
agents became direct completions (and a reasoning-token budget defect was fixed),
the 3-task × 3-run comparison measured parity with the default (both modes all
graded-correct, comparable wall time; `docs/swarm_phased.md`, OPEN_GAPS §44). It
stays opt-in and not the default; no superiority claim.

`swarm_tasktree` is the lead/helper task-tree mode: one lead plans
statements, helpers claim ready leaves from the five shared tables, split work
that is too large, land results with evidence and roll up completed subtrees;
the lead reviews/reassigns and writes the final synthesis. It is a dedicated
runner (`adverge/modes/swarm_tasktree.py`) with a floor of 2 (lead + at least
one helper); `task-tree`/`task_tree`/`tasktree` normalise to it. Operator detail
is [`swarm_tasktree.md`](swarm_tasktree.md).

`swarm_sequential` is the same-task chained-handoff mode (PART 374): one task,
one tree, one harness per pass, committed between passes, no harness repeats and
the chain is bounded by the workflow's active pool. It is **not** a phase plan:
it has no `PLANS` entry and `plan_for` is not its dispatcher. It runs through
`adverge/runner/chain.py` from the `run` handler of
`adverge/modes/swarm_sequential.py`, is entered from the research CLI/console
with an ordered `--sequence`, and its floor is 2 because a one-step chain is
`swarm_solo`. Which repos port it is in each repo's `registry.PORTED_MODES`; the
research harness ports it in v1, the other four answer `MODE_NOT_PORTED` until
their runners land.

Defined by the v9.10 spec but **not ported** here: `swarm_reviewer`,
`swarm_batch`, `swarm_rsi`, `swarm_system`. They resolve to a canonical id and
then produce an explicit `MODE_NOT_PORTED` refusal with the supported list. An
unknown spelling produces `UNKNOWN_MODE`. Neither ever runs as convergence.

The selector is `SELECTABLE_MODES`, the eight AC ids (including `swarm_phased`
and `swarm_tasktree`). `swarm_batch`, `swarm_rsi`
and `swarm_system` are **integral capabilities, not AC modes** (PART 403): they
are served as capability rows with a measured `available`/`integral` state and
reached through `adverge run --capability` where a runner exists (none does
here yet). `swarm_reviewer` remains unported and is not a capability.

`explore_ac` is **not a mode**. It is the exploration dispatcher's phase plan
(the `explorer` role, one round) and is documented as such in
`adverge/runner/engine.py:PLANS`; it is not returned by the mode API and cannot
be selected by a user.

## Three accepted spellings

| Form | Example | Used where |
| --- | --- | --- |
| machine id | `swarm_sidekick` | config, receipts, task data, APIs — the only form written |
| compact token | `swarm-sidekick` | prose, CLI |
| display label | `Swarm · Sidekick` | GUI text — never a value |

Separators (space, tab, `-`, `.`, `/`) fold to `_` and case is ignored, so
`swarm sidekick`, `SWARM_SIDEKICK` and `swarm.sidekick` all normalise. The
historical `*_ac` ids (`no_ac`, `full_ac`, `main_sidekick_ac`, `llm_verifier_ac`,
`reviewer_ac`, `batch_ac`, `rsi_ac`, `system_ac`) and the bare forms (`noac`,
`solo`, `relay`, `convergence`, `sidekick`, `verifier`, `reviewer`, `batch`,
`rsi`, `system`, `main_sidekick`, `llm_verifier`) are accepted on read and are
never written.

## Where normalisation happens

Every ingress calls `normalize_mode` (or a function built on it) before a table
lookup:

| Ingress | Call site |
| --- | --- |
| pipeline dispatch | `adverge/pipeline/entry.py` (`run_pipeline`, `_dispatch`) |
| config read | `adverge/config/loader.py` (`mode`, `modes` keys) |
| phase-plan lookup | `adverge/runner/engine.py:plan_for` |
| matrix floor | `adverge/matrix/floor.py:floor_for_mode` |
| membership floor | `adverge/membership/policy.py` |
| CLI `--mode` | `adverge/retrieval/cli.py` (`_mode_arg`) |
| submitted task record | `adverge/retrieval/cli.py:_submit_task` |
| console ask | `gui/backend/ask_routes.py` |
| status/hub context | `gui/backend/research_routes.py` |
| dispatcher registry | `adverge/orchestrator.py` |

The HTTP contract is `/api/v3/research/modes`, which returns
`registry.modes_payload()` rows for the ported modes:
`{id, label, short, contract, reserved, ported, opt_in}` plus the engine facts
`min_agents`, `critique`, `revise`, `max_rounds`, `roles`, `default`. The
composer renders the long label and puts the canonical id in `value`; a machine
id is never the user-visible option text.

## Why the refusal is explicit

An old config, a stale bookmark or a typo must not be silently upgraded to the
default mode: the run would then claim a level of scrutiny it never performed.
`plan_for` raises `UnknownMode` (a `KeyError` carrying `code`, `mode` and
`supported`) and the HTTP/CLI entry points answer with the same message and the
supported list.
