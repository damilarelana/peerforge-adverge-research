# everystate vs the five PeerForge repos — formal-verification gap analysis

> **Historical (reviewed 2026-12-08).** Kept as evidence of the pass; this is
> not a live queue. Current state: `docs/OPEN_GAPS.md` and
> `docs/handoffs/HANDOFF.md`.

Source reviewed: <https://github.com/mattzcarey/everystate> (Rust TLA+ model
checker, MIT), cloned at commit `HEAD` on 2026-11-21. This is an analysis
record, not a claim that everystate is integrated.

## What everystate does

- Reads ordinary **TLA+** modules and TLC `.cfg` files and performs
  **explicit-state model checking** of every reachable state.
- Checks **safety invariants**, **liveness/temporal properties**, fairness,
  symmetry, `VIEW`/`ALIAS`, and deadlocks; reports a **counterexample trace**
  in TLC format with exit status 12.
- **Random simulation** (`-simulate`) with seeded, reproducible runs for models
  too large to enumerate.
- **Trace conformance** (`everystate conform`): checks a log of a real system
  against the TLA+ spec.
- **PlusCal translator** (`everystate pcal`) with byte-for-byte parity to the
  Java translator for the covered corpus.
- TLC-compatible CLI/JSON, `-workers N` parallel search, native binary and
  WebAssembly; TLC conformance: 122/122 of the upstream Examples with runtime
  <=5 s match exactly on result and state counts; 383/414 of TLC's own
  `test-model` suite match (known differences listed upstream).
- Limits: everything is in memory (a few million states practical), no
  disk-backed state store, no TLAPS proof checking (proofs parsed and skipped),
  Java module overrides/labels/subexpression selectors unsupported, WASM is
  slower and single-threaded.

## What each repo verifies today

| repo | current verification | what is checked | not checked |
|---|---|---|---|
| research | `adverge/assurance`: artifact provenance, receipts, generator contract, statement fidelity, hidden assumptions, dependency/toolchain manifests, isolated re-check, pipeline gate | that a formal artifact/receipt is present, bound to the artifact, axiom-clean, statement-faithful and reproducible | the **workflow/orchestration protocol itself**: queueing, cancellation, retries, agent hand-off, budget gates, state-machine deadlocks/liveness |
| coding | `adverge/proof/proof_adapter.py` plus `phases/verify.py`: Lean/Coq/Isabelle/Agda prover subprocess, disallowed axioms, receipts, statement fidelity, proof states | that a theorem/artifact claim is proved, unverified, failed, timed out or spawn-error, with a receipt | concurrent **task queue / worktree / mode orchestration** safety and liveness; no TLA+ model, no trace conformance |
| supervisor | workflow/evidence features, but no formal verifier | evidence and status bookkeeping | scheduler/admission fairness, agent hand-off invariants, no model checking or traces |
| job-search | no formal verifier | artifact/report generation | application-pipeline state invariants, retries/idempotence, no model checking |
| study-prep | no formal verifier | question-bank validation/quality gates | study-loop/assessment state invariants, no model checking |

## Gap matrix (everystate capability vs the five repos)

| capability | research | coding | supervisor | job | study |
|---|---|---|---|---|---|
| TLA+ spec parsing / TLC config | absent | absent | absent | absent | absent |
| exhaustive safety invariant checking with a counterexample | absent (artifacts only) | absent (theorems only) | absent | absent | absent |
| liveness / fairness / deadlock checking | absent | absent | absent | absent | absent |
| random simulation for large models | absent | absent | absent | absent | absent |
| real-trace conformance against a spec | absent | absent | absent | absent | absent |
| PlusCal translation | absent | absent | absent | absent | absent |
| theorem/proof artifact verification | present (receipts/provenance/recheck) | present (Lean/Coq/Isabelle/Agda adapter) | absent | absent | absent |

The two layers are complementary: the PeerForge assurance stack answers "is
this *artifact/proof* trustworthy and reproducible?", everystate answers "does
this *protocol/state machine* preserve its invariants on every reachable
interleaving?". Neither replaces the other.

## Where everystate would close a real gap

1. **research orchestration** — model the adversarial research loop as a TLA+
   state machine (queue → retrieve → critique → revise → converge → cancel) and
   check invariants such as "no final report is emitted without a verified
   claim set", "a cancelled run never schedules another model call", and
   "budget is monotonic". Use `conform` on `retrieval_trace.jsonl`/session logs.
2. **coding worktree/queue** — model the task queue + worktree commit/merge
   path (solo/relay/convergence/sequential) and check "two winners cannot both
   fast-forward", "a failed verification cannot mark a worktree winner", and
   deadlock freedom under cancellation.
3. **supervisor admission** — model agent admission/queue fairness and
   evidence hand-off; check liveness under retries.
4. **job/study** — lower priority; the state machines are simpler, but a TLA+
   model of the application/study loop would make retry/idempotence explicit.

## Integration shape (if adopted)

- Treat everystate as an **optional external CLI** pinned by version/checksum;
  never a required dependency of a run, exactly like a prover binary.
- Add a `formal_model` config block (`enabled: false` by default) and a gate
  that records the spec path, everystate version, seed, state counts and the
  counterexample when a model fails — the same receipt discipline the
  assurance stack already uses.
- Store specs under `formal/` with their `.cfg`; run in CI and on demand.
- Do not use it for theorem proving (TLAPS is explicitly unsupported) and do
  not rely on it for multi-million-state models (in-memory limit).
- Security: Rust binary or npm package, pin hash, no network at check time.

## What we are NOT doing today

No repository ships a TLA+ spec, an explicit-state model checker, a trace
conformance check or a PlusCal translator. The research/coding assurance
surfaces verify proof **artifacts**, not concurrent **protocols**. This record
names that gap; adopting everystate is a future Part with its own schema,
default-off flag, tests and operator documentation.
