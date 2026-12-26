# Harness learnings: sub-agents, background jobs, and their status surfaces

Source review, 2026-12-04. Two reference harnesses were read from shallow
clones, not from their READMEs:

- `dsh` — https://github.com/deepseek-ai/deepseek-harness (TypeScript, pnpm
  workspace; read: `docs/agent-lifecycle.md`, `packages/jobs/jobs/src/*`,
  `packages/jobs/jobs-local/src/index.ts`, `packages/jobs/tool-jobs/src/index.ts`,
  `packages/session/session-log-deepseek/tests/subagent-headers.spec.ts`,
  `packages/client/ui-workspace/src/client/rows/Rows.tsx`,
  `packages/client/ui-jobs/src/client/JobsSection.tsx`).
- `omp` — https://github.com/can1357/oh-my-pi (Rust + TypeScript; read:
  `docs/tools/task.md`, `docs/task-agent-discovery.md`,
  `packages/coding-agent/src/registry/agent-registry.ts`,
  `packages/coding-agent/src/registry/agent-lifecycle.ts`,
  `packages/coding-agent/src/async/job-manager.ts`,
  `packages/coding-agent/src/ui/tools/task.tsx`,
  `packages/coding-agent/src/job-widgets/types.ts`).

The question for this programme: our five products now spawn phased phase-agents,
pattern step-agents, batch items, chain steps, repair loops and pilot benchmark
runs. What do these two harnesses already solve that we currently handle ad hoc?

## 1. What dsh does (the coordination substrate)

**Jobs are a first-class seam with an explicit contract** (`packages/jobs/jobs/src/index.ts`).
`ctx.jobs.start(spec)` takes job identity, owner, output sources and a synchronous
starter; it returns a registry-issued `<kind>-<short-uuid>`. The abstract registry
documents the semantics every implementation must honour:

- registrations **outlive** producer and controller fibers; owner/service
  disposal cancels live work and awaits compliant producers; a throwing teardown
  force-fails only the record and announces `cause: 'teardown'`;
- **owned-job access is fenced by the owner's session id** (ids are predictable,
  so authorization — not secrecy — is the boundary);
- **settlement is first-wins**: one terminal record, released waiters, then one
  round of contained event delivery, even against a late producer outcome;
- a settled record **stays listed until its owner disposes** or a caller removes
  it after collecting the terminal state;
- `start` refuses work when no controller serves the spec's owner — a producer
  cannot start work the owner cannot collect or stop;
- **one bounded output ring per job**, with the model's consuming cursor and
  observers' absolute offsets reading the same bytes without disturbing each
  other; retention is capped live and trimmed on settlement; a reader below the
  retained window gets a **lossy read, never an error**;
- machine-routable errors: `JOB_CONTROLLER_UNAVAILABLE`, `JOB_NOT_FOUND`,
  `JOB_FOREIGN_SESSION`, `JOB_OWNER_NOT_LIVE`, `JOB_LIMIT_REACHED`
  (`packages/jobs/jobs/src/error.ts`);
- **session activity kinds**: the job package declaration-merges `job: true` into
  `SessionActivityKindMap`, so the workspace archive/status surfaces know a
  session has live work without importing the job registry.

**The UI is a projection of that model** (`Rows.tsx`, `JobsSection.tsx`): a
session row draws compact statuses from `running`, `runningSubagentCount`,
`pendingInteraction`, `completed`, `failed`; the count is pluralised and localised
(`status.subagentsRunning.one/other`), and the panel has a jobs section that lists
each background job with a kill action. The surface is quiet: a count, a word, and
a details view on demand — exactly the "13 sub-agents / 1 background job" pattern
in the DSH web GUI.

**Agent turns keep replay and live status separate** (`docs/agent-lifecycle.md`):
durable facts go to `session/event`; live queue/status/steering go to `agent/*`.
Steps, turns, inbox splice/claim and retry-within-the-open-step are explicit
phases. Subagent sessions are marked in provider headers
(`x-deepseek-harness-session-type: subagent` plus a parent id) — provenance
travels with the transcript, not only in a side table.

## 2. What omp does (the spawn lifecycle)

The `task` tool (`docs/tools/task.md`) is the richest sub-agent contract we found:

- **batch spawn per call**: `{context, tasks[]}`; one subagent per item, with a
  per-item `agent`, optional per-call `model` (operator allowlist), `effort`,
  `solutionSpace` and `outputSchema`/`schemaMode` (permissive/strict with retry
  exhaustion rules); runtime additionally accepts the flat stale-transcript shape;
- **execution mode per item**: `blocking: true` items run inline while the rest
  become background jobs; the whole call runs synchronously when async is off or
  every item is blocking;
- **async jobs**: one `type: "task"` job per spawn, id = agent id, `queued` until
  the session-scoped semaphore permit is held, then `running`; jobs report
  progress through a shared snapshot;
- **agent registry** (`agent-registry.ts`): process-global, stable ids, statuses
  `running | idle | parked | aborted`, `main | sub | advisor` kinds, run lifecycle
  milestones (responseAt/acceptedAt/terminalAt) and history summaries that outlive
  the live session;
- **idle → parked → revived lifecycle** (`agent-lifecycle.ts`): a TTL parks a
  finished subagent (disposes the live session, keeps the ref + session file +
  tombstone), `ensureLive` revives it; park/revive operations coalesce per id and
  are bound to the exact ref so stale async work cannot clobber a newer same-id
  ref;
- **bounded concurrency** through one session-scoped `Semaphore`, resized in place
  from live settings; agent outputs are addressable (`agent://<id>`, nested
  `<id>.<child>`, JSON paths, `history://<id>`), retained per agent, and cleaned
  with a grace window;
- **job manager** (`async/job-manager.ts`): delivery retries with exponential
  backoff + jitter, dead-lettering, stale-result suppression, retention windows,
  and **consumed-result eviction** ("background jobs hang around after they
  complete") — a small, honest lifecycle for results themselves;
- **UI**: the task card shows a head count of agents and a run tally, one agent
  node per spawn (pending → live from progress snapshots → settled with nested
  children), job widgets read text sources by absolute offset with a `tools`
  source, and the `/agents` hub lists the registry. TUI-centric, but the data
  model is the reusable part.

## 3. Gap matrix for our five products

| capability | dsh / omp mechanism | our current state | gap |
|---|---|---|---|
| sub-agent inventory | omp registry (`running/idle/parked/aborted`, kinds, milestones); dsh `runningSubagentCount` | per-call `InvocationScope` dirs and `events.jsonl`; no live inventory | no single list of what is running, where, and in what state |
| background-job contract | dsh `JobRegistry` seam (owned, fenced, evented, bounded ring, first-wins, teardown) | phases/patterns use inline threads; pilots use shell jobs; mode_handoff/events only | no lifecycle/ownership/settlement contract; no bounded output ring or lossy reads |
| status surface | dsh compact count + details popover; omp task card counts/tallies | run panels show mode/stage status, no live sub-agent/job counts | no subtle live "N sub-agents · M jobs" surface |
| session activity model | dsh declaration-merged `SessionActivityKindMap`; archive admission asks jobs | control-plane/trust + mode contract know modes, not live activity | GUI cannot ask "is this run still doing work?" |
| concurrency | omp semaphore per session, resized live | `workers` per runner; thread pool in patterns | no shared bound across phase/pattern/batch in one run |
| retry/error classes | dsh `JOB_*` codes; omp delivery retries/dead-letter | per-adapter retry (`REVALIDATION_MARGIN_SE`, retry targets), ad-hoc `ChatError` handling | no shared failure taxonomy/route for live units |
| artifact addressing | omp `agent://`, `history://`, nested ids, JSON paths | task dirs + `response.md`, report JSON paths | ad-hoc, not addressable/consistent |
| parking/revival | omp idle-TTL parking + coalesced revive | none (runs are short-lived) | not needed for our short runs; do not copy |
| provenance headers | dsh subagent session markers in provider headers | our call ledger/records carry roles | we record roles but not a stable activity id per unit |

## 4. What we will adopt (scoped, anti-FOMO)

A shared runtime surface (`adverge/orchestration/runtime.py`) in all five trees:

1. **Activity model** — one record per live unit: `id` (`kind-shortid`), `kind`
   (`subagent | job | phase`), `owner` (run/task id), `label`, `state`
   (`queued | running | stopping | completed | killed | failed`), timings,
   bounded `progress` line, and a bounded output ring with absolute offsets and
   lossy reads. `snapshot(owner)` returns fresh projections, never live state.
2. **Owner fencing + settlement** — every operation is owner-scoped; settlement
   is first-wins (one terminal record, waiter release, event delivery once);
   `teardown(owner)` cancels live work and awaits producers; a throwing producer
   force-fails only the record with `orphaned: true`.
3. **Failure taxonomy** — `E_RUNTIME_*` codes (`LIMIT_REACHED`, `NOT_FOUND`,
   `OWNER_GONE`, `FOREIGN_OWNER`, `CONTROLLER_UNAVAILABLE`) routed by the runner
   and the GUI, mirroring `JOB_ERROR_CODES`.
4. **Bounded concurrency** — one semaphore per run shared by phase/pattern/batch
   spawns; permits resize in place; waiters are ordered ("bounded rolling pool"
   rather than unbounded threads).
5. **Progress stream** — `on_update(snapshot)` callback + an SSE-ish JSON
   endpoint payload `{counts: {subagents, jobs}, units: [{id, kind, label, state,
   progress, elapsed_s}]}` for the GUI; the model-facing product result carries
   the same snapshot under `runtime`.
6. **Product surfaces** — each run panel gains a quiet status strip (e.g.
   `🌱 3 sub-agents · 1 background job`) with a hover/focus popover listing each
   unit (label, state, elapsed, progress) and a kill action for jobs. Placement:
   right side of the run header, same visual weight as the existing mode badge.
7. **Provenance** — every invocation record gains `runtime_id` and `parent_id`,
   so a recorded call can be traced to the live unit that produced it.

### Deliberately not copied

- dsh's Cordis service/plugin DI and multi-process workers; omp's thread-pool RPC
  bridge, worktree isolation backends, parking/revival TTLs (our runs are short),
  i18n status labels, provider header markers, and the full async-result delivery
  pipeline. Each solves a problem we do not have yet.

## 5. Staged implementation

| step | content | gate |
|---|---|---|
| 1 | shared `runtime.py` + tests (activity model, ring/offsets, fencing, settlement, taxonomy, semaphore) | unit tests in all five |
| 2 | wire phase/pattern/batch runners to register units + `runtime` snapshot in results | adapter tests per repo |
| 3 | GUI status strip + popover in each product's run panel; API payload | JS tests per product |
| 4 | spec Parts (research PART 490, coding PART 426), POC maps, docs; suites; debs | all gates green |
