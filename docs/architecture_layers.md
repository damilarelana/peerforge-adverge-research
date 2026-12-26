# Adverge Architecture Layers (PART 281)

Counterweight page: names the direction every dependency is expected to obey.
Regenerated from `adverge/architecture/layers.yaml` + the §281.2 cycle inventory;
`doctor --layers` fails on drift. INV-4886..INV-4887.

## Layer stack (L0 = most foundational; L_i may import L_j only where j < i)

- L0 lib: `adverge.lib`
- L1 primitives: `adverge.config`, `adverge.bus`, `adverge.invariants`
- L2 data_and_subsystems: `adverge.memory`, `adverge.knowledge`, `adverge.subsystems`,
  `adverge.integrity`, `adverge.trace`, `adverge.observability`,
  `adverge.pattern_observatory.sources`, `adverge.blind_spots`
- L3 phases: `adverge.phases`, `adverge.contracts`
- L4 modes: `adverge.modes`
- L5 orchestration: `adverge.orchestrator`, `adverge.orchestration`
- L6 entry: `adverge.pipeline`
- L7 sinks: `adverge.gui.backend`, `adverge.cli`

Same-layer imports allowed only within the same package. One transitional
allowlist entry: `adverge.orchestrator → adverge.pipeline` (PART 281 compat
shim, retires v9.4). Extra rules FORBID-1..5 (see layers.yaml).

## Five-question reasoning per cycle (PART 281 §281.0.5 summary)

| Cycle | Why exists | Who owns | Invertible? | Abstraction misplaced? | Should they know each other? |
|---|---|---|---|---|---|
| CD-01 orchestrator ↔ modes via run_pipeline (P0) | Modes must spawn sub-pipelines | Pipeline entry, not dispatcher | Yes (PipelineInvoker) | Yes — entry is L7... L6, dispatcher is L5 | No — modes should know an interface, not the dispatcher |
| CD-02 orchestrator ↔ phases via emit_event + load_global_config (P0) | Phases need config + events | Config and bus layers | Yes (extraction) | Yes — config and bus are L1, not orchestration | No — phases should know L1, not orchestration |
| CD-03 orchestrator ↔ gui.backend via run_pipeline (P1) | GUI routes call pipeline | Pipeline entry | Yes (same as CD-01) | Yes | No |
| CD-04 doctor ↔ invariant modules via register_check (P1) | Modules register checks | Invariants registry | Yes (extraction) | Yes | No — modules should register into a leaf, not into doctor |
| CD-05 modes ↔ subsystems.agent_failover (P2) | Failover signalling | Assert one-direction | Not needed | No — assert only | No |
| CD-06 pattern_observatory ↔ dynamic_tuner (P2) | Data-mediated | Assert one-direction | Not needed | No — assert only | No |
| CD-07 rsi ↔ pattern_observatory (P2) | Learning signals | Assert one-direction | Not needed | No — assert only | No |
| CD-08 knowledge.extractor ↔ group_experience (P2) | Extraction flow | Assert one-direction | Not needed | No — assert only | No |
| CD-09 wiki.proposer ↔ evo.operator (P2) | Proposal flow | Assert one-direction | Not needed | No — assert only | No |
| CD-10 blind_spots.check ↔ orchestrator (P2) | Check invocation | Assert one-direction | Not needed | No — assert only | No |
| CD-11 integrity.cross_round_hygiene ↔ bus.events (P2) | Event emission | Bus owns events | Not needed | No — assert only | No |
| CD-12 modes.swarm_convergence ↔ phases.convergent_review (P2) | Review trigger | Assert one-direction | Not needed | No — assert only | No |
| CD-13 rsi ↔ integrity.cdr (P2) | CDR refusal | Assert one-direction | Not needed | No — assert only | No |
| CD-14 cleanup ↔ integrity.cross_round_hygiene (P2) | Round manifest | Assert one-direction | Not needed | No — assert only | No |
| CD-15 doctor ↔ integrity.* (P2) | Doctor probes | Assert one-direction | Not needed | No — assert only | No |

Fixes: CD-01/CD-03 interface inversion via `PipelineInvoker`; CD-02/CD-04
extraction to L1 (`bus.events`, `config.loader`, `invariants.registry`);
CD-05..CD-15 assertion + invariants. Lazy imports are transitional shims
only, never the fix.
