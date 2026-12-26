# Swarm communication topologies

Topology is a control-plane axis sitting beside the AC mode id. A mode says
which phases run (GENERATE / CRITIQUE / REVISE / VERIFY); topology says who
reads whom, how the work is scheduled, and what replaces a central round
barrier.

The shared module is `adverge/swarm/topology.py` (byte-identical in every
harness) and the shared run stream is `adverge/swarm/stream.py`.

## Topologies

| Topology | Challenge pairs | Meaning |
|---|---|---|
| `complete` | every ordered pair (N×(N-1)) | Historical all-pairs barrier; compatible default. |
| `mesh` | undirected graph, full by default or bounded by `mesh_degree`; both directions per edge | Peer-to-peer exchange; with a degree bound it is sparse, not all-pairs. |
| `federated` | **combines complete and mesh in one graph**: subgroups; inside each subgroup `mesh` (full or bounded by `mesh_degree`); between subgroups `complete` (every ordered pair across subgroups) | Integrated superset: no hub or coordinator. With no `mesh_degree` it equals the full all-pairs graph; with a degree bound only intra-subgroup critique is bounded while every cross-subgroup challenge is kept. Aliases: `hybrid`, `tiered`, `federation`, `federated_mesh`, `complete_mesh`, `mesh_complete`. |
| `parallel_paths` | **two independent branches over duplicated members**: every present member is duplicated with its current state intact into branch A (`path_a`, default `complete`) and branch B (`path_b`, default `mesh`); no cross-branch critique during the branch; after both branches finish, the original member reconciles its own draft once using both branches' objections and revised outputs (**same-member reconciliation revision**; no cross-agent merge engine, final output stays one member's verbatim draft) | Branch → duplicated full roster per branch → same-member reconciliation, inside the existing `swarm_convergence` pipeline. `topology.resolved.graph` records `merge: "same_member_reconciliation_revision"`, `duplicated_members: true`, and each branch's full member list + edge count. Explicit `subgroups` are only for a federated branch; they no longer split the roster. Aliases: `dual`, `dual_path`, `split`, `parallel_path`, `parallel_solution_paths`. |
| `ring` | one neighbour per member, directed cycle (`ring_direction` `forward`/`reverse`) | Each member critiques exactly one neighbour so state moves one lap per round. |
| `star` | hub ↔ every leaf (`hub` names the hub; first member by default) | Leaves read only the hub; the hub reads every draft. |
| `debate` | every ordered pair with the DEBATE protocol prompt | Blind openings, adversarial challenges that name the crux, rebuttal, blind deterministic gate. |

`mesh_degree` is a target for a regular graph: the module connects symmetric
±k neighbours (plus the antipodal neighbour when the degree is odd and the
member count is even). When no degree is given the mesh is complete. In
`federated`, `mesh_degree` applies only to the intra-subgroup mesh; every
cross-subgroup pair stays complete regardless of the bound.

The deterministic gate remains final for every topology: a topology changes
who reads whose draft, never whether an invalid or unsourced artefact can win.

## Abstraction hierarchy: orchestration → topology → interaction protocol

The four layers are distinct; each lower layer is a dependency of the one
above it, never a replacement for it.

```
AC mode / orchestration (super-system)
  └─ PhasePlan: phases, rounds, convergence check, selection, gates
       └─ calls topology (configuration axis) : who reads whom
            └─ yields pairs / visibility for each phase
                 └─ interaction protocol (per-edge prompt + gate contract)
                      └─ prompts, typed objections, revisions, stream events
```

| Layer | What it owns | Where | Relation |
|---|---|---|---|
| **Orchestration** (super-system) | The AC mode and its `PhasePlan`: which phases run (INGESTION, GENERATE, CRITIQUE, REVISE, VERIFY, CONVERGENCE, FINAL_OUTPUT), rounds, convergence check, selection, deterministic gate, receipts. | `adverge/modes/*`, `adverge/runner/engine.py` (`plan_for`, `PhasePlan`) | Depends on topology to obtain critique/revise pairs; does not implement pair rules itself. The AC mode id is selectable in the UI/UX mode control (and `modes.<id>` config); no mode was removed or renamed. |
| **Topology** (communication-graph axis; configuration, not a mode) | `critique_pairs`, `visible_peers`, `critics_for`, subgroup partition, `resolve_concurrency`, per-phase `schedule`, `topology_graph`. | `adverge/swarm/topology.py` (byte-identical in every harness) | Sub-system called by orchestration. Orthogonal to phase logic; can be set per session, per mode block, or per phase via `schedule`. |
| **Interaction protocol** (message contract inside one edge/phase) | Typed objection contract (`OBJECTION:` / `CHECKED:`), debate suffix (`phase_prompt_suffix`: crux, rebuttal, blind judge), blind-first, verification/convergence gates. | `adverge/swarm/topology.py` (`phase_prompt_suffix`), engine prompt builders, verification/convergence modules | Depends on topology-derived pairs; protocol text shapes prompts; the deterministic gate is always final and cannot be waived by a protocol. |
| **Primitives** | Ordered event stream with bounded cap. | `adverge/swarm/stream.py` (`tasks/<task_id>/swarm_stream.json`) | Records every layer's events; read-only observability. |

Diagram (Mermaid `flowchart`):
[`docs/diagrams/swarm-topology-protocol-orchestration.mmd`](diagrams/swarm-topology-protocol-orchestration.mmd).

AC modes and how they depend on topology:

| AC mode | Orchestration (phases) | Topology use | Interaction protocol |
|---|---|---|---|
| `swarm_convergence` (default; selectable in UI/UX) | Full pipeline: INGESTION → GENERATE → CRITIQUE → REVISE → VERIFY → CONVERGENCE → FINAL_OUTPUT; full rounds, objection handling, revision-fidelity and convergence checks. | Default topology `mesh` (all-pairs, parallel, streamed revisions — the centralised barrier is gone); `complete`, `federated`, `ring`, `star`, `debate` selectable per run or per phase. | Typed objections + convergence check; `debate` adds crux/rebuttal/blind-judge text. |
| `swarm_phased` | Explore → refine → verify phases. | Peer-note visibility follows the selected topology (ring/star/sparse mesh/`federated` limit which team notes a member reads). | Phase instructions + judge/gate; `topology.resolved.applied` records use. |
| `swarm_verifier` | Independent candidates → judge selection (`select="best_of"`, no critique, no revise, one round). | No critique topology (`topology.applied: false`); records `selection_shape: "star_hub_selection"` as descriptive metadata. | Judge selection + deterministic gate. |
| `swarm_tasktree` | Lead/helper five-table task tree: roster harnesses assigned to lead/helper role slots, each routed to its provider/model; lead plans/assigns/reviews, helpers claim ready leaves, split/land and roll up; lead synthesizes. | Orthogonal to topology (it is a work-coordination mode, not a visibility graph). | Task-board protocol (`ANNOUNCE`/`ASSIGN`/`SPLIT`/`NOTE`/`RESULT`) over shared tables; see [`swarm_tasktree.md`](swarm_tasktree.md). |
| `swarm_solo`, `swarm_relay`, `swarm_sidekick`, `swarm_sequential` | Their own plans; topology is available where they have critique phases. | Same module; no extra mode ids. | Standard objection contract where applicable. |

Two ways to use both `complete` and `mesh` in one pipeline:

* **Branch and reconcile — `parallel_paths`:** the whole present roster is
  duplicated with each member's current state intact into two simultaneous
  branches. Branch A runs `path_a` (default `complete`) over all members;
  branch B runs `path_b` (default `mesh`) over all members; there is no
  cross-branch critique during the branch. Both branches critique and revise
  their own copies. The original member then reconciles its own draft once
  using both branches' objections and revised outputs (**same-member
  reconciliation revision**): the final artifact is still that member's
  verbatim draft, never a cross-agent synthesis. The workflow's
  verification/convergence step then continues over the reconciled drafts.
  `topology.resolved.graph.paths` reports each branch's full member list,
  topology name and edge count; the graph marks `duplicated_members: true` and
  `merge: "same_member_reconciliation_revision"`. Explicit `subgroups` belong
  only to a federated branch and no longer split the roster.
* **Integrated superset — `federated`:** one graph per pass: `mesh` inside each
  sub-group and `complete` across sub-groups; no hub or coordinator. With no
  `mesh_degree` it equals the full all-pairs graph; with a bound only the
  intra-subgroup mesh is bounded while every cross-subgroup challenge is kept.

Both are opt-in topology choices on `swarm_convergence` (default remains `mesh`).

## Where the operator opts in

Topology is available only on surfaces that launch the multi-member AC engine;
the invalid id is refused before any dispatch or directory is created. Fixed
synthesis panels and single-writer/single-critic legacy loops do not expose a
topology control.

| Surface | Control |
|---|---|
| Web UI | Supervisor run panel, coding Work composer, and study Maintain/Question bank expose a **Swarm topology** select (config default plus `complete`, `mesh`, `federated`, `parallel_paths`, `ring`, `star`, `debate`). The selection travels in the run request and is stored in the task/request record. Research Ask/Run and job-search runbar do not expose it because those paths are a fixed synthesis panel and a legacy two-role recruiter loop respectively. |
| Native GUI | Study's native ingestion form has a Swarm topology combobox. Job-search's native shell does not expose a topology control. |
| TUI | Supervisor's TUI accepts `/topology <name>` (palette: Cycle swarm topology); coding's composer focuses a TOPOLOGY field (Tab; arrows cycle). Research and job-search TUIs do not expose a topology picker. Other TUIs that do not compose AC runs use the config default. |
| CLI | `--topology <name>` on the AC-engine run commands (`adverge run`, `peerforge run`, supervisor `execute_prompt.py`/`start-*.sh`). Research `research run` and job-search `run_recruiter.py`/`start.sh` legacy paths do not expose it. |
| Config | `modes.<mode>.topology` (or global `swarm_topology` / `topology`) in `adverge/config.json`, validated by the shared module (session > mode block > global > default). |

The topology is orthogonal to the AC mode id: no mode was removed, renamed or
replaced, and `swarm_convergence` still runs its full pipeline.

Research's deep-research convergence synthesis panel is a fixed 3-call panel,
not the multi-agent engine. It always runs draft-1 and draft-2 independently
and lets the chair reconcile both drafts in the third call; it does not consume
a topology option. The full topology graph applies to the AC engine path
(`run_plan`/`run_pipeline`). Job-search's legacy recruiter loop is a two-role
writer/critic protocol and likewise has no topology graph; topology controls
apply only to the shared AC engine path.

## Default and existing-mode use

Topology is a configuration axis on the existing modes: no mode, phase, stage
or workflow was removed or replaced. `swarm_convergence` still runs its full
pipeline (INGESTION → GENERATE → CRITIQUE → REVISE → VERIFY → CONVERGENCE
CHECK → FINAL OUTPUT) with its existing rounds, deterministic gate, objection
handling, revision-fidelity check and convergence check.

Its default topology value is `mesh`. With no `mesh_degree`, full mesh has the
same all-pairs critique-pair set as `complete`; `complete` remains available
as an explicit compatibility choice (synchronous round barrier). Mesh
additionally runs exchanges in parallel and, in the research engine, releases
a member's revision as soon as its required critics finish (`streaming: false`
restores the barrier). Any run may set `topology: "complete"` to keep the
historical barrier, or `topology: "federated"` to combine complete and mesh in
one graph (mesh sub-groups + complete cross-sub-group challenges). The AC mode
itself remains selectable in the UI/UX mode selector and `modes.swarm_convergence`
config.

In the research harness `swarm_phased` also honours `topology` for peer-note
visibility during team rounds (ring/star/sparse mesh limit which team notes a
member reads; `resolved.applied` says whether the topology was used).
`swarm_verifier` is behaviourally unchanged (no critique, no revision, one
round, best_of selection); it only records `selection_shape:
"star_hub_selection"` and `topology.applied: false` as descriptive metadata.

### Star topology vs `swarm_verifier`

These are not the same operation:

* **`star` topology** is a critique/revision communication graph: the hub
  critiques every leaf and every leaf critiques the hub; leaves revise from the
  hub's objections and the hub revises from leaf objections across rounds.
* **`swarm_verifier`** is a candidate-selection protocol: candidates are
  independent (no cross-critique, one generation, no revision), the
  deterministic gate screens each candidate, and one verifier hub reads the
  survivors and picks a winner. It is a star-shaped *selection* shape, not a
  star-shaped collaboration round.

Both shapes coexist: `swarm_convergence` with `topology: star` runs hub↔leaf
cross-critique and revision, while `swarm_verifier` runs candidate selection
without cross-critique. Neither replaces the other. No new duplicate AC mode
ids were added: topology is configuration on the existing modes, so the frozen
canonical mode contract stays intact.

## Concurrency and local models

`concurrency` is `auto` (default), `parallel`, or `serialized`.

* `auto` runs remote (online API) members in parallel and serializes when any
  member declares a local GPU lease (`gpu_lease: local|heavy`).
* `parallel_cap` bounds worker threads for one run (default 8).
* `local_policy: "skip"` omits local members from cross-critique pairs
  entirely on a mixed pool; default `"serialize"` runs them only serially.
* `cross_critique: false` disables the critique phase for a run.

In the research engine an armed run budget (`max_agent_calls`,
`max_wall_seconds`, `max_cost_usd`) also serializes phases, because parallel
in-flight spawns would overshoot a hard ceiling before the first check saw the
spend.

With `streaming: true` (default), parallel concurrency and a non-global
topology (`mesh`, `federated`, `parallel_paths`, `ring`, `star`), the research
engine releases each member's revision as soon as the critics that read that
member's draft have reported, instead of waiting for the whole critique pass.
`streaming: false` disables the shared stream and keeps the phase barrier.

## Scheduling and protocol

`schedule` maps a phase to a topology override (a lightweight meta-harness):

```json
{
  "topology": "mesh",
  "schedule": [
    {"phase": "generate", "topology": "mesh"},
    {"phase": "critique", "topology": "debate"}
  ]
}
```

`phase_prompt_suffix(topology, phase)` returns the debate-only protocol text:
crux naming on critique, rebuttal on revise, and blind judging on judge.
Non-debate topologies receive no extra prompt text.

## Swarm scaling and meta-harness learnings (2026-12-22)

Sources: Toby Ord, *Swarm Scaling* (2026); the AI Futures Model (2026);
Ord, *The Dynamics of Intelligence Explosions* (arXiv:2608.14426).

* **Scaling law.** ``N`` agents behave like one agent working ``N ** λ``
  longer; the wasted compute is ``N ** (1 - λ)``. Ord's measured range is
  ``λ = 0.48 .. 0.68`` (Terminal-Bench 0.48, SEC-Bench Pro 0.57, BrowseComp
  0.68). For a mid-tier 35 index to match a frontier 65 index (ratio 1.857),
  the conservative ``λ = 0.48`` needs ``N >= 4`` agents.
* **Priority order.** Per-agent thinking tokens (duration scaling) are more
  token-efficient than increasing swarm size. Exhaust useful per-agent
  thinking tokens before adding agents; swarms mainly buy speed at a compute
  penalty. The AI Futures Model and the RSI paper use the same ``λ`` parameter
  for parallel research labour/generation time; those are forecasting models,
  not product runtime knobs.
* **Shared helper.** `adverge/swarm/scaling.py` (byte-identical in every
  harness) records the formulas, `minimum_agents`, `target_swarm_size`,
  `scaling_report`, and `scaling_guidance`; nothing there spends tokens or
  dispatches agents.
* **Three independent axes.** Topology (who reads whom), interaction protocol
  (debate/critique/consensus), and orchestration (PhasePlan/control plane) stay
  separate. Debate is an interaction protocol that can run over mesh, star, or
  ring; it is not a graph by itself. The existing `schedule` gives phase-level
  topology switching; `federated` and `parallel_paths` are composition
  patterns.
* **Shared stream / blackboard.** `SwarmStream` is the ordered run channel;
  `read_since(after_seq, limit=...)` gives each member a bounded cursor over
  unseen events. `adverge/swarm/blackboard.py` adds the shared coordination
  primitive from the notes: contracted `announce` / `assign` / `notes` /
  `subtasks` / `landed` / `control` messages, per-agent cursors, expiring
  leases, cooperative pause/stop/resume state, and atomic JSON persistence.
  It does not execute agents. **Decision (2026-12-22): PhasePlan engines do
  not poll the blackboard by default**; PhasePlan owns ordering/rounds/budgets/
  stop paths and existing run-control/session stop paths remain authoritative.
  Polling belongs to a separate opt-in blackboard execution adapter if a
  concrete AC mode needs asynchronous assignment/lease-driven work.
* **Meta-harness / Swarm-as-Agent facade is already the Adverge scaffold.** It
  wraps off-the-shelf harnesses (pi, omp, hermes, ante, opencode, dsh,
  prime-agent), owns agent registry/routing, budgets, ledger, verification and
  handoff, and composes sub-agent workflows through AC modes, phases and
  sequential chains. What is not claimed is an additional asynchronous
  execution mode in which a shared board independently drives mid-run
  pause/stop/lease arbitration: engines remain PhasePlan-scheduled, with
  research streaming per-member revision release. No separate named
  compactor/firewall agent is added; bounded context, neutralisation and trust
  gates perform that role.

## Configuration

A topology may be declared per session or in configuration, with session
precedence:

```json
{
  "modes": {
    "swarm_convergence": {
      "topology": {
        "name": "ring",
        "ring_direction": "forward",
        "concurrency": "auto"
      }
    }
  }
}
```

Composite (complete + mesh) example — two mesh sub-groups of members with a
bounded intra-subgroup degree, while every cross-subgroup pair stays complete:

```json
{
  "modes": {
    "swarm_convergence": {
      "topology": {
        "name": "federated",
        "subgroup_count": 2,
        "mesh_degree": 2,
        "concurrency": "auto"
      }
    }
  }
}
```

`federated` subgroup precedence: explicit `subgroups` (list of member-id
lists; any member omitted from the lists is appended as a trailing group) >
`subgroup_size` > `subgroup_count` > balanced contiguous groups of about
`ceil(sqrt(n))`. Invalid `subgroup_count` (`< 1`), `subgroup_size` (`< 1`) or
empty `subgroups` raise `TopologyError` and are refused before any spawn.
`topology.resolved.graph.subgroups` records the resolved partition.

Two independent branches example — every present member is duplicated with its
current state intact into branch A (`complete`) and branch B (`mesh`, bounded by
`mesh_degree`); after both branches finish, the original member reconciles its
own draft using both branches' objections and revised outputs:

```json
{
  "modes": {
    "swarm_convergence": {
      "topology": {
        "name": "parallel_paths",
        "path_a": "complete",
        "path_b": "mesh",
        "mesh_degree": 2
      }
    }
  }
}
```

`parallel_paths` does not split the roster: both branches carry every present
member. `path_a`/`path_b` accept any topology except `parallel_paths` itself
(nesting raises `TopologyError`); `subgroups` are refused unless a branch uses
`federated`. `topology.resolved.graph.paths` records both full rosters, their
topology names, per-branch edge counts, `duplicated_members: true`, and
`merge: same_member_reconciliation_revision`.

An invalid topology is refused before any spawn (`topology_invalid`), never
silently coerced to `complete`.

## Shared stream

Every run opens one `SwarmStream` persisted to
`tasks/<task_id>/swarm_stream.json`. It records ordered events (`topology`,
`draft`, `critique`, `revise`, `verify`, `stage`) with sequence number, actor,
target and round, and summarises counts in the result's `stream` field. The
stream is thread-safe and bounded (drop-oldest with a dropped counter).

The result also carries `topology` with the resolved concurrency, local members
and the measured challenge graph (`nodes`, `pairs`, `edge_count`, `density`,
`out_degree`, `in_degree`, `connected`).

## Per-harness implementation status

* `peerforge-adverge-research`: engine phases (`generate`, `critique`,
  `revise`) run in parallel when the topology allows; critique and revision
  visibility follow the topology pairs; result carries both `topology` and
  `stream`.
* `supervisor-prep`, `job-search`, `exam-prep/study-prep`: their shared
  `adverge` `swarm_convergence` engine runners build critique pairs from the
  topology module, apply the resolved worker bound, append the debate suffix
  to critiques, and publish topology/draft/critique/revise events to the
  shared stream. Job-search's legacy `src/recruiter.py` two-role loop and
  research's fixed synthesis panel are not multi-member AC engines and do not
  expose topology controls.
* `peerforge-adverge-coding`: `adverge/phases/model_critique.py` filters each
  critic's visible peers by topology, runs critics in parallel when allowed,
  and `adverge/modes/_common.py` records topology and stream summary on the
  stage result.

`federated` is implemented in the shared topology module (`critique_pairs`,
`federated_groups`, `visible_peers`, `critics_for`, `topology_graph`), so every
harness that consumes the module gets it without engine-specific branches.
`parallel_paths` is intentionally not just a pair set: every engine implements
the two independent full-roster branches and the same-member reconciliation
revision (third pass; no cross-agent merge engine). In research, the branches
run independently (concurrently when workers allow), then each member reconciles
from both branches; non-parallel mesh/ring/star streaming still releases each
member's revision as its required critics finish.

No benchmark claim is made here: the topologies are implemented and covered by
contract/integration tests; measured swarm-vs-solo performance remains a
separate experiment.
