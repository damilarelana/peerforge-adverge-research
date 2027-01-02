# Swarm · Task Tree — lead/helper coordination through shared tables

`swarm_tasktree` is a selectable AC mode (`Swarm · Task Tree`, short `Task Tree`)
that implements the task-tree workflow from the 1,000-agent team-scaling
study: one **lead** breaks a goal into statements, **helpers** claim ready
leaves from a shared five-table board, may split a piece that is too large into
smaller children, land finished work with evidence, and the lead announces,
reassigns helpers and writes the final synthesis.

The team members are **harness members from the operator's roster**, configured
through the same AC agent plan and harness routes as every other mode:

- **Settings → Agents** (`/settings#agents`): select the Task Tree pool
  (`min_agents` = team size, lead + helpers) and assign each selected harness to
  `lead`, `helper-1`, `helper-2`, …; choosing a harness already in another slot
  swaps the two slots so every selected harness fills exactly one role.
- **Settings → Providers & routing**: each harness has a provider record + model
  route. The Task Tree column in the harness-routes table shows which harnesses
  currently serve `lead`/`helper-N`; the Agents page shows each role's route
  beside its select and links to Providers & routing.

The same task tree is also used by the existing orchestration runners (see
[Task-tree coordination for existing modes](#task-tree-coordination-for-existing-modes)),
so one coordination primitive improves both the new mode and existing workflows.

## The workflow

1. **Resolve the team.** The saved mode plan (`modes.swarm_tasktree`) supplies
   `pool`, `min_agents` (team size) and `roles` (`lead` + `helper-1..helper-N-1`).
   The runner filters to schedulable harnesses (matrix + `agents.yaml`), requires
   at least one lead and one helper, and resolves each harness's provider record
   and model before any work starts. A missing route refuses with
   `tasktree_route_unavailable` naming the harness and pointing at
   Settings → Providers & routing.
2. **Setup.** The lead announces the goal and helper roster on the board. If the
   operator supplies `statements`, those are the initial statements; otherwise
   the lead is asked for one `STATEMENT:` line per statement (bounded by
   `max_statements`; an unparseable reply records `plan_source: fallback` rather
   than inventing a structure).
3. **Tree.** The root goal is split into the statement tasks. The lead writes
   initial `assign` rows (round-robin across helpers) into the assignment table.
4. **Work loop.** Each iteration takes the first ready leaf (shallowest then
   creation order). The lead's current assignment chooses the helper if it names
   a helper for that leaf; otherwise helpers rotate fairly. The helper claims the
   leaf with an expiring lease (`TaskBoard.claim`), receives the goal, its task,
   open leaves, lead orders and landed evidence, and replies with either:
   - `RESULT: ...` — the work result is written to
     `tasks/<id>/task_tree/results/<task-id>.md`, recorded in `landed` and
     auto-rolled up when every child of a parent has landed;
   - `SPLIT: child one | child two` — the leaf becomes a container with bounded
     children (defaults: depth 10, 4096 nodes, 64 children); the children are
     scheduled next and the parent rolls up when all children land;
   - `NOTE: ...` lines — progress/notes written to the open notes table.
5. **Lead review.** Every `lead_review_every` helper calls (default 4) the lead
   gets a compact board summary and may reply with directives:
   - `ANNOUNCE: <order>`
   - `ASSIGN: helper=<name> task=<task_id>`
   - `SPLIT: task=<task_id> children=<a | b>`
   These are applied to the board and recorded; a helper named by `ASSIGN` picks
   up that leaf next.
6. **Synthesis.** When every task has landed, the lead writes the final answer
   from the landed work to `final/verified_result.md`. If synthesis is disabled,
   the lead call fails, or the budget is exhausted after the last leaf landed,
   the deterministic assembly of landed results is written instead and the
   reason is recorded. If work remains open, the run is `exhausted` and writes
   `final/gap_report.md` listing unfinished and landed tasks.

## The five tables

All coordination uses `adverge.swarm.task_tree.TaskBoard`:

| table | who writes | contents |
| --- | --- | --- |
| `announce` | lead (and automatic harness reminders) | orders to everyone; `TIME REMAINING` reminders |
| `assign` | lead | helper → target task; updated by initial assignment, rotation and lead review |
| `notes` | lead + helpers | difficulty verdicts, split notices, landed notices, failure notes |
| `subtasks` | lead + helpers | task add/split/claim/release; first live lease owner wins |
| `landed` | helpers/lead | finished work with artifact evidence and rollup markers |

## Configuration

### Primary: roster harnesses, roles and routes (UI / config)

The mode plan lives under `modes.swarm_tasktree` and is edited in **Settings →
Agents** (the same atomic writer/receipts as every other AC mode):

```json
{
  "modes": {
    "swarm_tasktree": {
      "pool": ["opencode", "pi", "hermes"],
      "min_agents": 3,
      "roles": {"lead": "pi", "helper-1": "opencode", "helper-2": "hermes"},
      "lead_review_every": 4,
      "max_calls": 32,
      "max_wall_seconds": 3600,
      "max_statements": 60,
      "max_depth": 10,
      "max_nodes": 4096,
      "max_children": 64,
      "lease_seconds": 300,
      "max_task_attempts": 2,
      "synthesis": true,
      "resume": false
    }
  }
}
```

Role contract:

- `selected` is the first `min_agents` runnable harnesses from `pool` in roster
  order. `min_agents` is the **team size** (lead + helpers) and must be at least
  2 for this mode.
- `roles` has one `lead` and `helper-1..helper-(N-1)` slot for `N` selected
  harnesses; every selected harness fills exactly one role. The resolver fills
  missing slots deterministically and warns on stale/duplicate saved roles;
  `POST /api/v3/agent-plan` refuses unknown roles, duplicate harnesses,
  out-of-range helper slots, an agent outside the selected set, or a team of
  fewer than two.
- Each role's harness resolves through its route: `harness_mappings.json`
  (provider record + model) first, then the matrix cell's provider record /
  configured route in `agents.yaml`. A route may not be skipped silently: an
  unrouted harness refuses the run before the board is created. No key value is
  ever read into a page, prompt, result or route row.
- Optional per-role text: `lead_instructions`, `helper_instructions`,
  `lead_system`, `helper_system`; any `agents.yaml` persona/instructions for the
  harness are merged in. Per-role temperature/token limits are fixed defaults
  (0.1 for lead, 0.1 for helpers, 8192 max tokens); use custom agents below for
  per-agent overrides.
- `max_calls` is a hard call ceiling (lead plan, helper calls, lead reviews and
  synthesis all count); `max_wall_seconds` is optional. Both use `RunBudget`.
  Crossing wall thresholds (25/50/75/90%) appends `TIME REMAINING` to the prompt
  and posts the reminder on the board.
- **Resume from checkpoint:** the board is saved atomically under
  `tasks/<id>/coordination/board.json`; `resume: true` (or session
  `resume_from_handoff` / CLI restart of an unfinished board) loads it and
  continues the remaining ready leaves without repeating lead planning. The CLI
  also sets `resume_from_handoff` automatically when a board exists and the saved
  result is not terminal.
- **Safety:** the same `action_monitor` block as the other modes runs around
  every completion call (`PreSpawnMonitor`: observe default / enforce; classifier
  errors fail closed). A team-scoped block (lead role or monitor tamper) writes
  `.blocked.json` with `requires_review: true` and parks the run
  (`status: parked`, `error: monitor_blocked`); a helper block fails that attempt
  only. `OfflineMonitor` reviews the run's records and is included in the
  result's `action_monitor.offline` summary.
- **Stop:** an operator stop file (`research_stop.json`) ends the scheduling loop
  as `exhausted` with `reason: operator_stop` and writes a gap report.
- **Console/CLI:** `peerforge research run --mode swarm_tasktree` (and the
  console Ask/Run path) dispatches through `run_pipeline` to
  `adverge.modes.swarm_tasktree`, never through the deep-research loop as a
  second engine; the result is saved as `tasks/<id>/result.json` and the Research
  status route reports `mode`, `task_tree`, roles, helpers and final output.
  `--agents a,b` is an accepted per-run team subset (resolved by the agent plan).

### Advanced: explicit custom agents (direct calls/tests)

If `agents` or `lead`/`helpers` are explicitly set under
`modes.swarm_tasktree` (or a run session override), they take precedence over
the roster plan. This is the embedded/direct-call form, kept for compatibility
and tests; names are free-form safe identifiers and each entry may set
`instructions`, `system`, `model`, `provider_id`, `temperature`, `max_tokens`
and `timeout`:

```yaml
modes:
  swarm_tasktree:
    lead: {name: captain, instructions: "Break the goal into checkable statements."}
    helpers:
      - {name: helper-1, instructions: "Work the leaf; split it if too large."}
      - {name: helper-2}
```

or a unified `agents` list with `role: lead|helper` (use either
`lead`/`helpers` or `agents`, not both). With no `provider_id`/`model` and no
harness field, custom agents fall back to the synthesis route as before.
`complete_fn` injection (or session `_tasktree_complete_fn`) is available to
tests and embedded callers; production uses `chat.complete` over each harness's
resolved provider route (custom agents use their explicit provider/model or the
synthesis route).

## Result shape

The mode result carries `mode: "swarm_tasktree"`, `status`
(`completed`/`exhausted`/`failed`/`parked`), `verdict` (`ACCEPT` only when the
task tree completed), `lead`, `helpers`, `roles`, `agents`, `routes`,
`agent_source` (`mode_plan` or custom), `agent_plan`, `agent_attempts`,
`statements`, `plan_source`, `resumed`, `calls_count`, bounded `calls`,
`budget`, `reminders`, `task_tree` (path, root, progress, assignments, board
summary, bounded tree), a compact `coordination` summary, `action_monitor`
summary, `final_output` and `board_path`. The result is also written to
`tasks/<id>/result.json`; the full board and every landed result file stay on
disk. `agent_attempts` record the call phase (`plan`, `statement`,
`lead_review`, `synthesis`) and call kind, so the mode-neutral Swarm Activity
and Live Swarm Map projections render the tree run even when it writes no
`invocations/` folder; switching the saved swarm mode does not change how those
visualizations read existing results.

## Task-tree coordination for existing modes

`adverge/orchestration/task_coordination.py` (`TaskTreeRun`) wires the same
`TaskBoard` into existing runners without changing their phase plans, topology
or gates. It is **default-on** with an explicit opt-out:

```yaml
coordination: false                    # or {task_tree: false}
```

or per run `session_config["coordination"] = false` / `{"adapter": "task_tree"}`.

- `engine.run_plan` (convergence, relay, sidekick, solo, verifier and the
  other PhasePlan modes) creates `coordination/board.json`, wraps every spawn
  attempt as a claimed leaf under a phase node (`generate`, `critique`,
  `revise`, ...), lands successful attempts, records failure notes/releases
  honestly (never fabricates a landed leaf), mirrors budget reminders onto the
  board, and adds a bounded `coordination` block to the result. Topology,
  membership, integrity gates and verdict rules are unchanged.
- `swarm_phased` wraps every explorer/prove/synthesis/judge and pattern-step
  agent call the same way, including injected research-pass/judge callables;
  its result carries `coordination` alongside `phased`/`pattern_report`.
- Complete runs roll phase/statement parents up at close; failed or budget-halted
  runs report incomplete progress and remain inspectable.

The asynchronous lead/helper scheduler is enabled by selecting
`swarm_tasktree`; existing modes keep their own dispatch order and only gain the
task-tree ownership/landed record and recovery notes. See
[`research/fable-5-2-learnings.md`](research/fable-5-2-learnings.md) for the
source learning mapping.

## Boundaries

- Calls are dispatched sequentially by one driver process; parallel helper
  completion is not claimed.
- The mode coordinates model completions through the shared board; it does not
  provide shell/file tools to agents or a Postgres/Lean runtime.
- The action monitor reviews the prompt/model action sent by this tree; external
  CLI harness internal tool calls remain governed by the existing sandbox/process
  guard/workspace layers.
- The roster plan uses the harness route's provider record/model for direct
  completions; provider-specific CLI arguments or `${PEERFORGE_*}` environment
  variables are not passed to direct calls (the operator's providers/models are
  still the route of record). Use the CLI-harness modes for shell-agent spawns.
