<!-- Absolute path: /opt/peerforge -->

# The per-call ledger and the stage call table

This page is for the operator and for the architect who has to change a stage.
It describes the instrument behind the AC-mode promise: what a mode is allowed to
claim, what the run records, and where the evidence lives.

## What a stage mode promises

The mode chosen at intake is the default for every model-call-dependent stage.
A stage override replaces it for one stage without changing the run. A
deterministic stage has no mode and no control; it always runs.

A run is allowed to say "this mode changed the run" only when three things hold:

1. the stage's call count or route changes with the mode;
2. the change appears in the per-call ledger, not only in a plan;
3. the final gate still rejects a bad answer. A higher mode cannot buy past a
   citation, number, schema or entailment gate.

## The row contract — `adverge-call-ledger/1`

One JSONL row per model-call invocation the wrapper records. The normative
document is `mode-audit/CALL-LEDGER-CONTRACT.md`; the fields are:

```text
schema · ts · task_id · stage · mode · mode_source · role · route
provider_id · model · calls · tokens · usage · usage_source
latency_ms · cost · cost_state · status
```

Rules a reader can rely on:

- `tokens` is `null` when the provider reported none, and `usage_source` says
  `unreported`. A zero would be a measurement claim.
- `cost` is `null` with `cost_state: unaccounted` when no price is declared.
- `route` names the provider/model that answered, after any failover.
- `calls` counts provider calls the wrapper measured. A judge block that runs a
  lenient and a strict pass writes one row with `calls: 2`.
- A row is written after the call returns and is never rewritten. A re-run
  appends.
- A call that never reached a provider has no row.

Research writes `tasks/<task>/stage_ledger.jsonl`. The synthesis block inside
`synthesis.json` keeps its own `stage_ledger` list for the console; the JSONL is
the audit instrument and the two are built from the same rows.

## The call table

Each stage's worst-case call count per mode has one owner in
`adverge/retrieval/stage_modes.py` (`CALLS`). The stage matrix, the budget reserve
and the audit manifest read the same symbol. The audit kernel parses the literal
with `ast` and fails P1 when the manifest and the registry disagree, so a number
typed into the manifest cannot close a gap.

Synthesis is 1/3/3/3/2/1 and the strict judge is 1/2/3/3/2/1 for
Solo/Relay/Convergence/Verifier/Sidekick/Sequential. The judge's lenient second
opinion is one extra call under Solo only.

## The decision rule for a quality claim

A mode may be advertised as a quality upgrade only when the fixed set clears the
rule declared in `mode-audit/fixed-sets.json` before the runs:

- co-primary endpoints: `accepted_rate` (grounding precision) and `accepted`
  (grounded coverage);
- a pair wins only when neither endpoint falls and one rises; a
  coverage/precision trade is a tie;
- at least 6 same-task pairs across 2 task families;
- exact two-sided sign test at alpha 0.05;
- no gate regression, latency ratio at most 20× the baseline.

The evaluator returns `insufficient_evidence`, `no_detectable_lift` or `lift`.
Only `lift` supports the claim. The current recorded set has 3 of 6 pairs and
reports `insufficient_evidence`; the same-task replicates span 4–7 accepted
paragraphs, so a single one-run delta is inside the noise.

## Where the evidence lives

| surface | path |
|---|---|
| per-call ledger | `tasks/<task>/stage_ledger.jsonl` |
| synthesis artifact | `tasks/<task>/synthesis.json` |
| live mode matrix (12 cells) | `mode-audit/reports/2026-11-24-live/research-matrix.md` |
| fixed-set decision | `mode-audit/reports/2026-11-24-ledger-closure/stage-eval.md` |
| audit kernel | `mode-audit/reports/2026-11-24-ledger-closure/kernel-report.md` |

## Sequential transport

`swarm_sequential` is a real transport in the console: the ask route passes
`--sequence` to `peerforge.cli research run`, which dispatches the ordered
harness chain. The synthesis panel's one-step mapping is a fallback for a direct
`run_panel` caller, not the operator path. The UI label names the chain, and a
test pins the `--sequence` argv.
