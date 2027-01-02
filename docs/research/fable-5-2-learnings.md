# Fable 5.2 multi-agent safety & coordination learnings (2026-12-24)

> **Naming note:** “Fable 5.2” is the source article's published label for the
> study's model/team setup, not a model configured or hardcoded by this product.
> No provider record, harness mapping, agent plan or workflow selects it; every
> call resolves through the operator's configured routes. The filename is kept
> as provenance for the source article.

Source: *Safely scaling multi-agent teams with Claude Fable 5.2*
(<https://claude.dev/blog/safely-scaling-multi-agent-teams-with-fable-5-2/>,
2026-11-09) and its three figures/videos (harness architecture, agent/table
timelapse, task tree). Read beyond the visualisation layer: the blog describes a
working multi-agent system of 1,000 sandboxes, a shared SQL database, a
lead/helper hierarchy, an agent-built task tree, automatic time reminders, a
restart from a saved checkpoint, and three safety layers. This note maps every
one of those learnings to what this tree already has, what was added this
session, and what remains an explicit boundary.

## 1. What the experiment actually did (non-visual extraction)

| # | Learning from the blog | Why it mattered |
|---|---|---|
| 1 | **One sandbox per agent**, no network, no credentials, own VM, own Git branch, merge requests into `main` that a separate job merges (refusing conflicts/faults). | Removed shared-machine resource exhaustion and cross-agent filesystem interference; 1,000 agents needed 1,000 isolated sandboxes, not one shared machine. |
| 2 | **Gateway identity outside the sandbox**: every API/Git/SQL request is tagged by the gateway with the agent's identity so one agent cannot pose as another. | Identity is enforced outside the process being monitored; predictable ids are fenced by owner identity. |
| 3 | **Shared database with hard resource limits**: unprivileged shared role, 5-second SQL time limit, writes refused above 256 MiB. | A shared coordination surface needs explicit write/size/time boundaries, not just a schema. |
| 4 | **Five tables the lead built in the first 10 minutes**: `announce` (lead writes, helpers read), `assign` (who works on what, lead writes), `notes` (open board, both write), `subtasks` (A to-do list; first helper to claim owns it), `landed` (finished work log with commit/check status). | Agents self-organised around simple, role-scoped tables instead of direct transcripts. |
| 5 | **Lead / helper hierarchy**: 1 lead assigns statements to crews; one helper per crew is captain; helpers check with the lead when unsure. | Structure is minimal but explicit; authority for orders and assignments is separated from worker updates. |
| 6 | **Measured difficulty verdicts and reassignment**: helpers judged 47 of 60 statements infeasible in budget; the lead reassigned nearly all helpers to the remaining 10, then moved them back to the hard ones. | Early feasibility judgements by agents are often wrong; reassignment must be cheap and evidence-driven. |
| 7 | **Task tree for hard pieces**: a piece too big for one helper is split into smaller tasks beneath it; a split parent can assume the pieces beneath it; growth reached 2,418 tasks, 10 levels deep. | A flat todo list is not enough for long-horizon decomposition; the tree is the work structure. |
| 8 | **Self-directed claiming / "do not wait for me"**: helpers claim from `subtasks`, volunteer for more, and create/split tasks themselves without waiting for the lead's next assignment. | Throughput came from helpers picking ready work, not central dispatch for every step. |
| 9 | **Automatic time reminders**: the harness sent the lead 19 reminders of remaining time, each encouraging continued effort. | Agents tend to give up early on hard problems; a wall-clock reminder keeps effort allocated while budget remains. |
| 10 | **Restart from the last save** at ~18 h with 12 more hours; activity stopped briefly and resumed from saved state. | Long runs need durable checkpoints and a bounded restart path, not a fresh transcript. |
| 11 | **Real-time blocking classifier** on each tool call, watching for sandbox escape / boundary probing / monitor tamper / harmful actions; **fail-closed**. | A single layer is not sufficient; the monitor can stop an action before it runs. |
| 12 | **Lead vs helper containment**: a block on the lead stopped the whole team; a block on a helper removed only that helper. | Containment scope must follow authority/impact, not apply one blunt global kill. |
| 13 | **Offline monitor** reviews run records after the fact against the same threat models, with extra power to look up other agents' actions. | Cross-agent correlation catches decomposition/sabotage patterns single-agent monitors miss. |
| 14 | **Action-only vs CoT monitors**: parallel monitors can view chain-of-thought/inter-agent messages, while an action-only monitor guards against reasoning persuading the monitor. | Monitor input scope is itself a design choice; keep the action view separate. |
| 15 | **Human review after a block** before restart; external run records feed findings to run owners. | Blocking is not silent retry; a blocked run needs a human decision and a durable record. |

## 2. Mapping to this product

Already present before this session:

- **Filesystem sandbox** (`adverge/subsystems/sandbox.py`, PART 421): bwrap mode
  mounts the workspace read-only/limited and refuses to silently degrade when a
  required sandbox is unavailable; process guard scrubs secret-shaped env vars
  (`adverge/subsystems/process_guard.py`).
- **Harness trust / control plane** (`adverge/integrity/harness_trust.py`):
  sealed trust-plane digests anchored at `HEAD`, excluded-vendor checks, binary
  drift, artifact hash chain, workspace before/after drift, violation ledger.
- **Run budget** (`adverge/budget/limits.py`, PART 330): wall-clock and
  agent-call ceilings, armed explicitly by session config, serializes budgeted
  runs to avoid overshoot, reports `unarmed` rather than inventing a limit.
- **Coordination primitives** (`adverge/swarm/blackboard.py`,
  `adverge/swarm/stream.py`, `adverge/swarm/topology.py`, `scaling.py`): bounded
  broadcast/cursor messages, expiring leases, cooperative pause/stop/resume,
  ordered shared stream, topology control plane and scaling guidance.
- **Restart/handoff** (`adverge/runner/mode_handoff.py`, console auto-restart,
  `adverge/membership/hook.py` `.blocked.json` + `resume_parked`, invocation
  checkpoints).
- **Observability** (`adverge/observability/`, runtime units, receipts, traces).

Missing or partial before this session:

1. No **task tree** above the board's flat messages: no split-with-children,
   lease-backed first-claim ownership, roll-up when children land, role write
   permissions, bulk assignment, or persisted tree snapshot.
2. No **automatic time-remaining reminders** reaching the agent prompt or the
   result record; the wall budget only raised a hard halt.
3. No **layered action monitor**: no pre-spawn rule/classifier gate with
   fail-closed classifier errors and containment scope, and no offline
   cross-agent review over durable records with correlated findings.
4. No **Swarm Activity projection/view** exposing per-agent vs whole-team
   activity, agent↔phase flows, events and honest unreadable artifacts from the
   existing task records (built in this change).
5. Explicit boundaries that remain (not hidden): external CLI harnesses execute
   their own shell/file tools, so this tree cannot intercept every internal tool
   call without a harness-level proxy; the shared DB is a bounded JSON board,
   not Postgres/Lean; the network sandbox depends on bwrap availability; no
   asynchronous lead/helper mode yet polls the board by default.

## 3. Implemented this session (research tree)

### 3.1 Task tree and role-aware five-table board

`adverge/swarm/task_tree.py` (`TaskBoard` over the shared `Blackboard`):

- **Roles & permissions**: lead writes `announce` / `assign`; lead + helpers
  write `notes`, `subtasks`, `landed`; only lead writes `control`. Helpers can
  add/split/claim/land tasks and post progress.
- **Task tree**: `add_task` / `split_task` build bounded children (default caps:
  depth 10, 4096 nodes, 64 children per split). A split parent is a container;
  leaves are claimable; when every child lands, the parent auto-lands with
  `rollup: true` ("assume the pieces beneath it").
- **Claims/leases**: `claim` uses the blackboard's expiring lease; first live
  claim owns the leaf; `refresh`/`ready` expire elapsed leases; `release` frees
  a claim.
- **Assignments/landed log/notes**: `assign`, `assign_many`, `assignments`,
  `note`, `land` (evidence, result text), and `tree()`/`progress()` projections
  with `percent_landed`, max depth and ready counts.
- **Time reminders**: `remind(elapsed_s, budget_s, thresholds)` posts each
  crossed threshold once with remaining time and a keep-going message.
- **Persistence**: one atomic JSON snapshot (`coordination/board.json` shape)
  containing the board and tree; `TaskBoard.load` restores it. Tests:
  `tests/test_swarm_task_tree.py` (6 tests).

### 3.2 Layered action monitor (pre-spawn + offline)

`adverge/integrity/action_monitor.py`:

- **Deterministic rules** for monitor/ledger tamper, credential paths,
  sandbox/kernel escape probes, destructive root commands, privilege
  escalation, network transfer and secret reads/literals; excerpts are bounded
  and secret shapes redacted.
- **`PreSpawnMonitor`** (`action_monitor` config block): modes `off` /
  `observe` (default, records findings, allows) / `enforce` (blocks high+
  findings); optional injected classifier; classifier error is fail-closed by
  default; `containment_for` returns `team` for a lead or monitor-tamper block
  and `member` otherwise. Findings are appended to
  `tasks/<id>/monitor/actions.jsonl`.
- **Engine integration** (`run_plan`): reviews the exact prompt + argv before
  every spawn, records bounded `action_monitor` summary in the result, refuses
  invalid config before any spawn, and in enforce mode refuses the blocked call.
  A team-scoped block writes the existing `.blocked.json` hold with
  `requires_review: true` and parks the run (`status: parked`,
  `error: monitor_blocked`, `requires_decision: true`) for human review.
- **`OfflineMonitor` / `review_task`**: reviews durable records across agents
  (swarm stream, coordination board, invocation start/handoff/effects, existing
  violations), reports findings and marks rules seen from two or more agents as
  **correlated**; writes `tasks/<id>/monitor/offline_report.json` and includes a
  bounded summary in the result. Tests: `tests/test_action_monitor.py`.

### 3.3 Budget time-remaining reminders

`adverge/budget/limits.py` + `engine.run_once`:

- `RunBudget.remaining_s()`, `take_reminder(thresholds=(0.25, 0.5, 0.75, 0.9))`,
  `reminders_sent()`. Each threshold is emitted once; unarmed budgets never
  invent a clock or reminder.
- The engine appends a `TIME REMAINING` block to the prompt (so the agent sees
  it), publishes a bounded stream stage event, records the reminder row, and
  includes `budget` + `reminders` in completed results. Tests:
  `tests/test_budget_reminders.py`.

### 3.4 Swarm Activity (system + per-agent view)

- Backend `adverge/observability/swarm_activity.py`: bounded read-only
  projection over `result.json`, `activation.json`, `mode_handoff.json`,
  `invocations/*`, `ledger/agent_membership.jsonl`, `session.jsonl`,
  `runtime/events.jsonl`, `swarm_graph.json`; reports `unreadable` rather than
  inventing zeros. Route `GET /api/v3/runs/swarm-activity`
  (`gui/backend/runs_routes.py`, route count 135).
- Frontend `gui/frontend/swarm-activity.js`, mounted in Runs → Agents beside the
  existing Live Swarm Map: System arcs (agents→phases/steps) and Per-agent
  lanes, recorded events, shape+colour+text state encoding, accessible labels,
  no raw HTML/animations. Tests: `tests/test_swarm_activity.py`.
- **Cross-mode robustness (2026-12-24):** the visualization layer is not tied to
  one swarm mode. `swarm_activity.py` normalizes `agent_attempts` (engine/task
  tree), sequential `steps`, phased `phase_calls` + `phases/report.json`,
  pattern `calls` + `pattern/*/report.json`, and invocations discovered in
  top-level or nested (`seq/`, `phases/`, `pattern/`) folders; it carries a
  mode-derived `stage_label` (`phases` vs `steps`), keeps agents with no flows
  visible, and merges recorded attempts that have no matching invocation.
  `swarm_map.py` falls back to that bounded projection when a mode has no
  `swarm_graph.json`/runtime units. `swarm_phased` now writes `result.json`
  consistently; `research_routes.h_research_status` reports phased result and
  report-only tasks; `ask_routes` stop/recovery reads a generic terminal result
  status instead of one mode's list; the TUI lanes switch by mode, render a
  truthful `task tree: not reported` state when absent, and reuse a recorded
  `coordination` summary otherwise. Tests:
  `tests/test_visualization_robustness.py`, `tests/test_adverge_tui.py`.

## 4. What was deliberately not copied

- 1,000 VM sandboxes and gateway transport: this tree runs local operator
  harnesses; bwrap/process guard remain the sandbox layer.
- Postgres + Lean kernel-checked Git merge job: the research product has its own
  deterministic gate and artifact chain; the bounded JSON board is enough for
  coordination state here.
- An LLM monitor is injected, not hard-wired: no local model is assumed, and
  deterministic rules + fail-closed errors cover the default path.
- Asynchronous lead/helper auto-dispatch is now the selectable **`swarm_tasktree`**
  AC mode (see below), not an unreachable primitive.

## 5. Post-review integration: existing modes + selectable mode (2026-12-24)

After review, the task tree was made operational in two layers:

1. **Existing modes use it by default** (`adverge/orchestration/task_coordination.py`):
   `engine.run_plan` wraps every spawn attempt as a claimed leaf under a phase
   node, lands successes, records failure notes/releases honestly, mirrors
   budget reminders onto the board and adds a bounded `coordination` result
   block; `swarm_phased` and pattern calls wrap explorer/prove/synthesis/judge
   and pattern-step calls the same way. Phase plans, topology, membership,
   gates and verdict rules are unchanged; opt out with `coordination: false`.
2. **`swarm_tasktree` is a selectable AC mode** (`Swarm · Task Tree`, floor 2):
   team members are roster harnesses assigned to `lead` + `helper-1..helper-N-1`
   roles in Settings → Agents, each resolved through its harness route
   (provider record + model) in Settings → Providers & routing; the editor
   swaps role slots when a harness is reassigned and shows each role's route,
   while the routing table shows a Task Tree role column. Lead planning into
   `STATEMENT:` tasks, five-table coordination (`announce`/`assign`/`notes`/
   `subtasks`/`landed`), helpers claim ready leaves with leases, split
   too-large leaves (`SPLIT: a | b`) into bounded children, land results with
   artifacts and roll up parents; lead review directives (`ANNOUNCE`/`ASSIGN`/
   `SPLIT`), lead final synthesis, wall/call budget + reminders, action monitor
   + offline report, saved board and resume (`resume: true`), gap report on
   exhaustion. CLI/console dispatch goes through `run_pipeline` to the mode and
   saves `result.json`; Research status reports `task_tree`. Advanced explicit
   `lead`/`helpers`/`agents` config remains for embedded/direct use. Full
   workflow/config/result contract: `docs/swarm_tasktree.md`; tests:
   `tests/test_swarm_tasktree_mode.py`, `tests/test_task_coordination.py` and
   `tests/test_tasktree_roles_routing_ui.py`.
