# Mode-level handoff (every AC mode)

`adverge/runner/handoff.py` remains the **sequential chain's** pinned contract.
Every other AC mode uses the generic `adverge/runner/mode_handoff.py` lifecycle.

## Why

A harness can reach the end of its context window, stall, or be replaced while a
mode is still running. A claim is not an artifact, and the next process must not
depend on the previous transcript. The record is the handover: goal,
constraints, references, the last phase, accepted artifact refs, pending work
and the last error. It is bounded and redacted; it never contains a prompt or a
conversation.

## Lifecycle

| stage | call | result |
|---|---|---|
| start | `prepare(task_dir, task_id, mode, task_description, resume=False)` | writes `tasks/<id>/mode_handoff.json`; records the previous attempt's summary |
| resume | `prepare(..., resume=True)` | only for a stopped/partial/failed record; injects a bounded prompt block instead of the transcript |
| phases | `record_phase(phase, status, effects, pending, evidence, error)` | append-only, capped; a no-op when no start record exists |
| finish | `finish_result(result)` | maps the mode status to `completed` / `partial` / `stopped` / `failed`; `completed` requires at least one effect/artifact ref. A mode that reports `completed` but leaves no artifact is recorded `partial` with `effect_state: no_effect` |

A `completed` record is not resumable. A failed/partial record keeps the pending
work and the artifact refs. The effect gate matches the original plan rule: a
claim is not an artifact. The sequential chain still writes
`tasks/<id>/seq/handoff.json`; the generic record is additive.

## Where it is wired

`adverge/pipeline/entry.run_pipeline` + `adverge/runner/engine.run_plan`

Both are inside the product's real mode entry, so solo, relay, convergence,
sidekick, verifier, reviewer and the other ported AC modes all get the record.
Internal spawns already have an `InvocationScope`; the mode record is the
outer handover a fresh process can read.

## Resume

```json
{"mode": "swarm_convergence", "resume_from_handoff": true}
```

The next run of that task reads the previous record, injects only its bounded
`# Prior mode handoff` block, and records `attempt: 2`, `resumed: true` and the
previous status. It does not replay the prior conversation.

## Tests

`tests/test_mode_handoff.py` covers start/phase/finish, the no-record rule,
redaction and byte caps, partial/failed pending work, the bounded resume block,
and the pipeline integration. Product-suite tests for the repo's modes run the
same real entry.

## Limits

- The record is at the mode boundary (and, in coding/research, at stage/plan
  checkpoints); it does not duplicate every internal round.
- Resume injects the record into the task text; it does not replay a
  partially completed phase graph.
- A runner that creates no task directory leaves no record (supervisor's
  no-task-dir dispatch rule).
