# PeerForge Adverge — Enforcement Contract

> One page. States exactly what the runtime enforces and what it does not.
> `doctor --enforcement-contract` fails if the actual gate list drifts from this page.

## Runtime-enforced (blocking)

- `INGESTION` precedes any phase (ExecuGraph node order).
- `GENERATE → CRITIQUE → REVISE → VERIFY` is the declared protocol for Swarm · Convergence
  (PART 280 Gap 1, INV-4821..4823). Violation → `status:blocked`.
- Verification suite gates: `pytest`, `coverage_line ≥ 0.80`, `coverage_branch ≥ 0.70`,
  `canary_all_failed == true`, `mypy == 0`, `ruff == 0` (existing).
- Pipeline wiring probe, when `verification.pipeline_probe.enabled == true`
  (PART 280 Gap 4, INV-4830..4832). Violation → verification fails.
- `cdr == 1.0 / runnable_invalid == true` → RSI, Pattern Observatory, and Ablation
  Auditor refuse to score the candidate (PART 280 CDR, INV-4836..4838).
- Canonical metric required for scoring; missing → refuse (INV-4839).
- Best-checkpoint rows excluded from variance estimation (INV-4840).
- Hypothesis content hash checked at outcome time; tampered → outcome discarded (INV-4841).
- Banned agent identifiers refuse at pool validation, config validator, and dispatch (existing).
- Config-applied receipts emitted per phase entry; post-hoc declared-vs-consumed
  detection only, never blocking (PART 280 Gap 2, INV-4824..4826).
- Cross-round hygiene gate compares round manifests; advisory by default,
  blocking only when `cross_round_hygiene.enforce=true` (PART 280 Gap 3, INV-4827..4829).
- Heterogeneous reviewer assignment for flagged CRITIQUE stages only; opt-in,
  HDU-3 intact elsewhere; assignment recorded (PART 280 Gap 5, INV-4833..4835).

## Contract-text (advisory, not gated)

- `KARP-1` (assumptions logged): the agent is told, not gated.
- `KARP-10..14` (surgical changes): the agent is told, not gated.
- Ponytail decision ladder: the agent is told, not gated.
- Convergent-review trigger on `revision_count > 1`: configuration-driven, not enforced by
  dispatcher; the mode runner checks the config flag.
- Phase-instruction isolation (INV-4842): advisory probe (INV-4843); findings are surfaced,
  not blocked.

## Not guaranteed

- Semantic correctness of generated code. The verification suite is deterministic; it is
  not a proof of intent.
- That a passing run is scientifically valid in an ML-experiment sense. The pipeline
  wiring probe (Gap 4) is opt-in and covers four specific classes; it is not an oracle
  for the field.
- Cross-harness execution equivalence.
- Model training convergence under drift.
- Anything outside the hardware envelope (7-core / 64 GB / 8 GB RTX 2070, agents ≤ 4).

## Drift rule

`doctor --enforcement-contract` reads the actual gate list from the codebase and compares
against the **Runtime-enforced** section above. If the codebase enforces a gate not listed
here — or lists a gate that code does not enforce — `doctor` exits non-zero. This page is
the counterweight to the "fully self-contained, gapless, build-ready" posture: it names
what is promised.

<!-- v9.3 materialization note R-2 (disclosed): the final three Runtime-enforced
bullets (Gap 2/3/5) complete the INV set the drift check compares (INV-4821..4841
exact). Their semantics are unchanged from the spec: detection/advisory/opt-in,
never blocking beyond the stated enforce flags. -->
