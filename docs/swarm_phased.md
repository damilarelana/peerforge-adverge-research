# Swarm · Phased — the Agent Management Science structure

`swarm_phased` is an **opt-in** AC mode (PART 488) that reorganizes the same
research passes across three phases instead of running one coupled loop. It is
not the default and it changes no other mode.

## Why it exists

A single agent, or a single tightly coupled team, settles into one line of
reasoning — an *idea basin* — and stays there. The Agent Management Science
programme (NeurIPS 2026 meta-agents workshop; `agent-sciences.org/blog/ams`)
found that reorganizing the **same** agents into independent exploration, a
coupled proving team and an independent judge, with backtracking after a
rejection, escaped those basins. This mode implements that structure, not the
paper's numbers: any claim about its effect has to be measured here.

## What one run does

1. **Explore apart.** Three independent research passes (configurable). Each
   gets its own invocation scope and directory, and the instruction to propose a
   candidate, challenge one of its own assumptions and name an alternative angle.
   No explorer sees another explorer's text.
2. **Prove together.** A four-member team (configurable) works over two rounds
   (configurable). **Round 1 is blind**: a member writes before it sees any peer
   note. From round 2 it sees its own previous note and the preceding round's
   peer notes, bounded. A synthesis pass writes the result and must record
   unresolved objections rather than average them away.
3. **Judge independently.** One fresh judge receives the task and the result
   under review — never the candidates, the notes or the discussion. It must
   return exactly one `VERDICT: ACCEPT` or `VERDICT: REJECT` plus the exact gap.
   An ambiguous reply, no reply or a failed judge call is a rejection.
4. **Backtrack once.** On a rejection the attempt is archived, its directions
   become ruled-out, and the exploration retries from an archived state with a
   counterfactual variation. The retry is bounded (one by default). When the
   budget is exhausted the run publishes `final/gap_report.md` and reports
   `exhausted` — a rejection never becomes a success.

## What it costs

`explorers + team × rounds + 1 synthesis + 1 judge` research passes per attempt:
3 + 4×2 + 1 + 1 = **13** by default, and the same again per retry. Each phase
agent runs a normal research pass (`swarm_solo` unless the operator sets
`phased_agent_mode`), so nothing new is invented underneath.

## Where to see what happened

- `tasks/<task-id>/phases/attempt-<n>/…` — one directory per phase call, with the
  bounded prompt and the response; each call also has an invocation scope.
- `tasks/<task-id>/phases/report.json` — attempts, verdicts, reasons, the
  archive, phase calls and the literal agreement metrics.
- `tasks/<task-id>/final/verified_result.md` on acceptance, or
  `final/gap_report.md` on exhaustion.
- The mode result carries `structure`, `verdict`, `attempts`, `diversity` and
  `phased` (the full PhaseRunner summary).

## Configuration

`config/agents.yaml` (or a per-run override) `modes.swarm_phased`:

| key | default | meaning |
| --- | --- | --- |
| `explorers` | 3 | independent exploration passes |
| `team` | 4 | proving-team members |
| `rounds` | 2 | team rounds; round 1 is blind |
| `max_retries` | 1 | bounded returns to the archived search |
| `workers` | 3 | exploration calls in flight at once |
| `agent_mode` | `swarm_solo` | the AC mode one phase agent runs |

## Measured status in this product — parity on a small sample

The first powered comparison (3 tasks × 3 runs per mode, 2026-12-04) exposed a
structural defect: phase agents were full research passes, so the judge correctly
rejected their extractive reports and every run exhausted. That composition was
replaced: a phase agent is now **one direct completion** (no retrieval inside
this structure — it is a reasoning/verification structure, not a literature
pass), and a second measured defect (a reasoning model spent a 2048-token budget
before emitting text) was fixed with an 8192-token budget.

Re-measured (`2026-12-04-phased-powered-v3.json`): convergence 9/9 delivered,
7/7 graded correct, 461 s; phased 9/9 delivered, 6/6 graded correct, 474 s; the
strict answer line was present in all 18 runs. That is **parity on this sample**
(n = 9 per mode, three checkable tasks), not a win. The mode stays opt-in and is
not a default; no superiority claim is made. Plan and result: `docs/OPEN_GAPS.md`
§42–§44.

## What it is not

- Not a correctness score: `diversity` measures literal agreement between
  independent texts (distinct fingerprints, identical pairs, token overlap).
  It is telemetry, never an acceptance gate.
- Not a structure recommender: the mode does not decide that phased is right for
  a task. The operator selects it.
- Not a change to the chain, the composed context plan, the retention rule or
  any existing mode's default.

## Verification

`tests/test_ams_phased.py` (the layer), `tests/test_ams_phased_mode.py` (this
adapter) and the cross-repo `scripts/check_mode_contract.py`
(`ALL_MODE_IDS = 11 ids`).
