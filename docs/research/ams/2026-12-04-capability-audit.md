# 2026-12-04 — Agent Management Science capability audit (five repos)

Read-only audit of nine Agent-Management-Science (AMS) mechanisms across the five
sibling repos. Purpose: decide what we **extend** and what we must **not rebuild**.

- Working tree audited: `/opt/peerforge`
- Repos: `peerforge-adverge-research` (this repo), `peerforge-adverge-coding`,
  `supervisor-prep`, `job-search`, `exam-prep/study-prep`.
- Generated copies are **not** evidence. Paths under `*/tasks/`, `*/dist/`,
  `*/build/`, `*/__pycache__/`, `node_modules/` were excluded. A module counts as
  evidence only if it is reachable from a shipped dispatch path (a `modes.registry`
  port, the orchestrator, `run_plan`/`run_stage`, or a CLI entry). A module imported
  only by `tests/` or only by `doctor.py` probes is labelled **dormant**.
- Line numbers are from the current working trees at audit time.

### Verdict legend

| Verdict | Meaning |
|---|---|
| **PRESENT** | Wired into a shipped dispatch path and actually exercised (by default, or by a documented config the operator can set). |
| **PARTIAL** | A real component exists but one of: not wired to any shipped path; wired but inert (measured and never acted on); covers only part of the mechanism. |
| **ABSENT** | No implementation on any shipped path. Adjacent building blocks, if any, are named. |

## Matrix

| # | Mechanism | research | coding | supervisor-prep | job-search | exam-prep |
|---|---|---|---|---|---|---|
| M1 | Phased structure: independent parallel exploration → coupled synchronized rounds → independent judge | PARTIAL | PARTIAL | PARTIAL | PARTIAL | PARTIAL |
| M2 | Blind first round (no peer visibility before round-1 submission) | PRESENT (implicit) | PRESENT (implicit) | PRESENT (implicit) | PRESENT (implicit) | PRESENT (implicit) |
| M3 | Diversity / groupthink telemetry (distinct outputs, pairwise agreement, collapse) | **PRESENT (strong)** | PARTIAL | PARTIAL | ABSENT (claim is fabricated) | ABSENT (claim is fabricated) |
| M4 | Archive + backtracking (resample, counterfactual, rollback/fork/replay, ruled-out retry) | PARTIAL | PARTIAL | PARTIAL | PARTIAL | PARTIAL |
| M5 | Winner's-curse guard (post-hoc re-evaluation before retention) | ABSENT | ABSENT | ABSENT | ABSENT | ABSENT |
| M6 | Task-dependent structure recommendation (deterministic classifier/advisory) | ABSENT | PARTIAL (complexity-only) | ABSENT (domain gate only) | ABSENT (domain gate only) | **PRESENT (advisory)** |
| M7 | Judge independence (artifact+task only, never generator transcript) | **PRESENT (strong)** | PARTIAL | PARTIAL | PARTIAL | PARTIAL |
| M8 | Communication-topology control (peer-reading frequency / graph) | ABSENT | ABSENT | ABSENT | ABSENT | ABSENT |
| M9 | Prompt assets: challenge own assumptions / distinct team roles / structured ACCEPT-REJECT with gap | PARTIAL | PARTIAL | PARTIAL | PARTIAL | PARTIAL |

Two headline facts:

1. The **loop** (M1/M2/M7) is real and shipped in all five repos; the **science
   instrumentation** (M3/M8) and the **epistemic guards** (M5) are the holes.
2. The only *strong* M3/M7 implementations both live in `peerforge-adverge-research`
   (`adverge/integrity/harness_trust.py`, `adverge/runner/engine.py`). The only
   *wired* M6 implementation lives in `exam-prep/study-prep` + `peerforge-adverge-coding`.

---

## M1 — Phased structure (explore → coupled rounds → independent judge)

| Repo | Verdict | Where |
|---|---|---|
| research | PARTIAL | `adverge/runner/engine.py:1389-1649`; judge at `:1705-1913`, `:2123-2135` |
| coding | PARTIAL | `adverge/modes/_common.py:64-450`; `adverge/convergence.py:227-294` |
| supervisor-prep | PARTIAL | `adverge/modes/swarm_convergence.py:366-700`; `adverge/modes/swarm_sidekick.py:13-23` |
| job-search | PARTIAL | `adverge/modes/swarm_convergence.py:310-600` |
| exam-prep | PARTIAL | `adverge/modes/swarm_convergence.py:405-760`; `adverge/stage_modes.py:59-77` |

What exists (all repos, same shape):

- A **synchronized-round** loop: `GENERATE` every cell independently → `CRITIQUE`
  all peers → `REVISE` each cell → deterministic `VERIFY` → convergence check.
  `peerforge-adverge-research`: `adverge/runner/engine.py:1389` (round loop),
  `:1399-1480` (generate), `:1484-1507` (critique), `:1509-1554` (revise),
  `:1577-1599` (verify), `:1601-1649` (round boundary + convergence).
  `supervisor-prep`: `adverge/modes/swarm_convergence.py:379-392`, `:420-471`,
  `:473-562`, `:564-592`, `:594-700`; `job-search`: `:317`, `:360`, `:411`, `:506`,
  `:548`; `exam-prep`: `:409`, `:464`, `:556`, `:679`, `:722`. Coding:
  `adverge/modes/_common.py:215` (generate), `:298-310` (critique), `:356`
  (convergence), `:380-450` (revise).
- A **coupled team mode**: `swarm_sidekick` in supervisor-prep implements
  EXPLORE → PLAN → IMPLEMENT → REVIEW → RESPOND → FINALIZE → VERIFY with a
  fixed-coupling pair (`adverge/modes/swarm_sidekick.py:13-23`, `:215`, `:225`,
  `:241`, `:278`, `:313`, `:336`, `:362`). Coding has a fixed-role pipeline
  (`orchestration/system.py:22` `ROLES = ("orchestrator","critic","executor","verifier","archivist")`,
  `:48` `SystemRunner`; shipped as `modes/swarm_system.py`).
- An **independent judge** of some kind: research has a real LLM verifier for
  `best_of` (`engine.py:1705-1913`) and a deterministic run gate for the
  convergence modes (`:1577-1599`); the app repos have only the deterministic
  suite (`supervisor-prep/adverge/phases/verify.py:24-97`) plus a deterministic
  tiebreaker (`supervisor-prep/adverge/convergence.py:85-150`).

Genuine gaps:

1. **No exploration phase precedes drafting anywhere.** The `explore_ac` phase
   plan exists but has no caller — `peerforge-adverge-research/adverge/runner/engine.py:135-159`
   defines it, `adverge/modes/__init__.py:15-17` says its caller "lives in
   `adverge/orchestration`, which this tree does not yet materialise", and no
   module in any repo dispatches it. "Parallel independent exploration" is therefore
   *parallel independent drafting* in all repos.
2. **Convergence modes have no judged winner.** In research,
   `adverge/runner/engine.py:1919-1920` sets `winner = sorted(drafts)[0]` when the
   plan is not `best_of` — the final artifact is the alphabetically-first
   successful draft while the verdict is a run-level gate. The app repos do better
   (deterministic tiebreaker, e.g. `supervisor-prep/adverge/convergence.py:85`),
   but it is a metric composite, not a judge accepting/rejecting an answer.
3. **No single shipped flow chains the three phases.** Exploration, coupled
   convergence and independent judge exist in *different modes* (sidekick,
   convergence, verifier), never composed into one run.

Build on: `adverge/runner/engine.run_plan` (research), `adverge/modes/_common.run_stage`
(coding), `adverge/modes/swarm_convergence.py` (three app repos). Do **not** write a
new orchestrator.

---

## M2 — Blind first round

| Repo | Verdict | Evidence |
|---|---|---|
| research | PRESENT (implicit) | `adverge/runner/engine.py:1399-1480` runs before `:1484`; `adverge/runner/prompts.py:30-34` |
| coding | PRESENT (implicit) | `adverge/modes/_common.py:215` before `:298`; `adverge/contracts/generate.md:3-4` |
| supervisor-prep | PRESENT (implicit) | `adverge/modes/swarm_convergence.py:379-392` before `:420`; `adverge/phases/generate.py:90-96`; config `modes.swarm_convergence.isolation` |
| job-search | PRESENT (implicit) | same layout: `adverge/modes/swarm_convergence.py:317` before `:360` |
| exam-prep | PRESENT (implicit) | same layout: `adverge/modes/swarm_convergence.py:409` before `:464` |

Every convergence mode generates all drafts in one phase (parallel, separate
workspaces) *before* any critique spawn, so round-1 submissions cannot be
anchored on peers. The isolation is prompt-stated: "You cannot see the other
agents" (`research/adverge/runner/prompts.py:30-34`), "You CANNOT see other
agents' drafts" (`supervisor-prep/adverge/phases/generate.py:95`), "You cannot see
another agent's draft" (`coding/adverge/contracts/generate.md:3-4`).

Two important behavioural facts:

- In research, rounds 2+ are *also* blind: `generate_prompt(..., prior_objections=...)`
  exists (`adverge/runner/prompts.py:139-178`) but the engine never passes it
  (`adverge/runner/engine.py:1400-1404`). No peer text reaches any generation
  prompt in any round.
- In all three app repos, each round re-generates from scratch
  (`prior_output=None`, `supervisor-prep/adverge/modes/swarm_convergence.py:391-395`),
  so rounds are repeated independent trials rather than incremental refinement.

Genuine gap: blindness is a **by-product of phase ordering**, not an enforced,
measured protocol. Nothing records, per round, that the round-1 prompt contained
no peer content; only research even measures the *consequence* after the fact
(duplicate drafts, M3). A "blind submission receipt" (prompt-digest + peer-text
absence check written into the round record) does not exist in any repo.

Build on: the existing phase ordering and isolation config. Do not add a second
blind-first-round mechanism.

---

## M3 — Diversity / groupthink telemetry

| Repo | Verdict | Evidence |
|---|---|---|
| research | **PRESENT (strong)** | `adverge/integrity/harness_trust.py:491-530`, `:559-650`, `:1928-1987`; `adverge/runner/engine.py:1637-1644`, `:2011-2012`, `:2057-2069` |
| coding | PARTIAL | `adverge/quality/critique_diversity_meter.py:32-76`; caller `adverge/modes/_common.py:349-360`; `adverge/convergence.py:249-252`; lens `adverge/phases/critique.py:19-26` |
| supervisor-prep | PARTIAL | canary only: `adverge/modes/swarm_convergence.py:333-360`; draft-diversity claim is a placeholder `:705` |
| job-search | ABSENT as measurement | fabricated claim `adverge/modes/swarm_convergence.py:176-180` |
| exam-prep | ABSENT as measurement | fabricated claim `adverge/modes/swarm_convergence.py:224-228` |

### What `critique_diversity_meter.py` actually measures, and who calls it

`peerforge-adverge-coding/adverge/quality/critique_diversity_meter.py` (77 lines):

- `measure(objections)` (`:32-66`) takes an iterable of objection mappings and
  computes three sub-scores over the **objections** (not over drafts):
  - **lens entropy** (`:51`, weight 0.4, `:14-16`): normalised Shannon entropy of
    the `lens` field across objections;
  - **unique-evidence ratio** (`:52`): distinct `sha256` of the normalised
    `evidence` string / number of objections (exact-duplicate only; near-duplicate
    wording counts as unique);
  - **severity spread** (`:53`): distinct `severity` values / 3.
  - weighted sum `diversity` in [0,1] (`:54-56`), `ok = diversity >= 0.5` (`:65`).
- `flag_low_diversity(report, minimum=0.5)` (`:69-76`) returns human-readable
  reasons (low diversity, duplicate evidence lines, all objections share one lens).
- It does **not** measure pairwise agreement between drafts, same-wrong-answer
  rate, or opinion collapse over rounds. There is no ground-truth label, so
  "same wrong answer" is not measurable by this module.

Sole production caller: `peerforge-adverge-coding/adverge/modes/_common.py:349-355`
(`from adverge.quality.critique_diversity_meter import measure`;
`diversity = measure(flat)` over `by_critic` rows), written to the vote ledger at
`:360` as `critique_diversity`. `run_stage` is the shared pipeline behind every
coding mode (`swarm_convergence`, `swarm_relay`, `swarm_solo`, `swarm_sidekick`,
`swarm_verifier`, `swarm_rsi`, `swarm_batch`, `swarm_system`, `swarm_reviewer` —
`adverge/modes/_common.py:1-9` and each mode's import). So the meter **is** in a
shipped path in coding.

Its weakness: nothing acts on `diversity["ok"]`. `flag_low_diversity` has no
production caller. The lens field it consumes is produced only by the coding
repo's own lens assignment (`adverge/phases/critique.py:19`, `:25-26`; emitted at
`adverge/phases/model_critique.py:113`). The app repos' critique schema has no
`lens` field (`supervisor-prep/adverge/phases/critique.py:93-97`), so the meter
would degenerate there (every row defaults to `lens="correctness"` →
`lens_entropy == 0`).

### The strong implementation (research)

`adverge/integrity/harness_trust.py`:

- `assess_drafts(texts, threshold)` (`:491-530`): pairwise Jaccard similarity over
  word shingles; reports `duplicates` (named pairs + similarity), `insubstantial`
  drafts, and `independent` = size of a greedy maximal pairwise-distinct set —
  i.e. **"how many opinions, not how many members"**.
- `classify_critique` / `critique_coverage` (`:559-650`): a round is `covered` only
  when every draft-bearing critic either raised an objection or returned a
  `NO_OBJECTIONS` line that quotes a ≥5-token span of the draft. Silence,
  unparseable output and unverified no-objection are distinct states and are
  **not** agreement.
- `withheld_reasons` (`:1928-1987`) turns those measurements into run-level
  refusal reasons: `monoculture` (model-family floor), `unattributed`,
  `single_route`, `duplicate_draft`, `insufficient_independent_drafts`,
  `silent_critic`, `unparseable_critic`, `unverified_critic`.
- Consequence: `run_class` becomes `unaudited` and
  `accept_converged_verdict` withholds convergence
  (`adverge/membership/policy.py:235-266`); the result verdict drops from
  `converged` to `verification_only_pass` (`adverge/runner/engine.py:2123-2135`).
- Plus cross-member passage movement telemetry (`revision_fidelity.detect_moves`)
  at `adverge/runner/engine.py:1570-1572`, aggregated `:2039-2046`.

This is the only place in the five repos where diversity telemetry **changes an
outcome** rather than being written to a ledger.

### The fabricated claims (job-search, exam-prep)

Both pass a synthetic drafts block into `assess_run`:
`drafts={"drafts": len(agents), "independent": len(agents), "duplicates": [], "insubstantial": []}`
(`job-search/adverge/modes/swarm_convergence.py:176-180`,
`exam-prep/study-prep/adverge/modes/swarm_convergence.py:224-228`). `independent`
is never measured — it is set equal to the member count, so
`insufficient_independent_drafts` can never fire. supervisor-prep passes zeros
(`supervisor-prep/adverge/modes/swarm_convergence.py:705`), which is honest but
equally uninformative. All three do run the critic canary
(`supervisor-prep .../swarm_convergence.py:333-360`, job-search `:218-240`,
exam-prep `:313-335`) — that measures *can the critic read a planted bad draft*,
not *are the outputs diverse*.

Genuine gap: the app repos have no output-diversity measurement and no lens field
in their critique schema, so the coding meter cannot be dropped in without a schema
change. And no repo measures opinion **collapse over rounds** (round-N agreement
vs round-1 agreement) or same-wrong-answer rate.

Build on: research `harness_trust.assess_drafts` + `critique_coverage` +
`withheld_reasons` (the consequential design) and coding `critique_diversity_meter`
+ `assign_lens`. Do not write another diversity meter.

---

## M4 — Archive + backtracking

| Repo | Verdict | Evidence |
|---|---|---|
| research | PARTIAL | `adverge/runner/chain.py:1270-1275` (archive), `:2741-2776` (accepted lineage), `:2496-2530` (decide), `adverge/runner/handoff.py:574-585`; `adverge/runner/mode_handoff.py:386-389` |
| coding | PARTIAL | same chain family; `adverge/modes/_common.py:74-82`; dormant `adverge/fork_and_flush/`, `adverge/forkflush/` |
| supervisor-prep | PARTIAL | `adverge/rollback.py:34-101`; used at `adverge/modes/swarm_batch.py:521-524`, snapshot `:712`, restore `:751-757`; ledger keeps every round |
| job-search | PARTIAL | chain lineage only: `adverge/runner/chain.py` (same family); no rollback module |
| exam-prep | PARTIAL | chain lineage only: `adverge/runner/chain.py`; no rollback module |

What exists:

- **Retained prior states**: every convergence mode writes per-round drafts,
  critiques, revisions and verification results to a ledger tree
  (`supervisor-prep/adverge/modes/swarm_convergence.py:403-406`,
  `:468-471`, `:487-489`); research writes per-round draft files plus an artifact
  chain (`adverge/runner/engine.py:1475-1480`, `:1967-1981`).
- **Rollback**: `supervisor-prep/adverge/rollback.py:34` `SnapshotStore` copies the
  previous accepted output before overwrite (`:55` `snapshot`), and `swarm_batch`
  restores it when the deterministic supervisor/readability gate refuses
  (`adverge/modes/swarm_batch.py:751-757`; decision logic
  `adverge/supervisor.py:111-125`). Note `modes.swarm_batch.enabled: false` in
  `supervisor-prep/adverge/config.json:68-69`, so this path is opt-in in practice.
- **Git-level rollback / replay of an earlier state**: the sequential chain in all
  five repos runs each step in a detached worktree and only advances the branch on
  accept; a rejected step is reverted and the next prompt carries
  `"Previous step outcome: rejected (reverted)"`
  (`peerforge-adverge-research/adverge/runner/chain.py:14-20`, `:1208`, `:1270-1275`,
  `:2741-2776`; note text `adverge/runner/handoff.py:574-585`). It also carries
  every *accepted* step's message forward (`chain.py:2741-2776`,
  `prior_outputs: "accepted"` default `:155`).
- **Resume** of an interrupted run from a mode handoff: `adverge/runner/mode_handoff.py:386-389`
  ("a completed run is never replayed").

What does not exist anywhere:

1. **Resampling from an archive.** The stored prior states are never re-entered as
   candidate states; no sampler picks a rejected/parked state to retry.
2. **Counterfactual variation.** No code re-runs a trial with one factor changed
   against a retained baseline. The research repo's `adverge/research/ablation.py`
   plans factorial configurations (`:54` `plan(factors, replicates)`) but is not
   called by the runner; only `adverge/chaos/scenario_matrix.py:213-221` uses it.
3. **Retry back to an earlier phase with ruled-out approaches.** The chain passes
   only a *decision token* (`chain.py` → `handoff.prior_state_note`), not the
   approach that was ruled out; no convergence mode has a retry-to-earlier-phase
   primitive.

Build on: research `runner/chain.py` (accepted-lineage + git rollback + step
decisions) and supervisor-prep `rollback.SnapshotStore` + `swarm_batch` retention.
Dormant fork machinery exists in coding only (see inventory) — do not build a new
fork engine without first deciding whether `fork_and_flush`/`forkflush` should be
wired.

---

## M5 — Winner's-curse / superstitious-learning guard

| Repo | Verdict | Evidence |
|---|---|---|
| research | ABSENT | `adverge/orchestration/rsi.py:209-215`; retention `adverge/modes/swarm_rsi.py:80-93` |
| coding | ABSENT | `adverge/orchestration/rsi.py` is byte-identical (same md5) `:209-215` |
| supervisor-prep | ABSENT | `adverge/modes/swarm_rsi.py` (same RSI runner); chain acceptance is evidence-based only `adverge/runner/guard.py` |
| job-search | ABSENT | `adverge/orchestration/rsi.py` identical |
| exam-prep | ABSENT | `adverge/orchestration/rsi.py` identical |

All five repos ship **the same** `RSIRunner` (identical SHA: `25da5fd…`):
`adverge/orchestration/rsi.py:143-266`. The acceptance rule is one-shot:

```
elif result.score > best + self.accept_at:      # :209
    best = result.score; accepted += 1
    result.status = "accepted"; result.accepted = True
```

- `accept_at` is an **absolute score margin** (default `0.02`, `:30`), not an
  estimate of measurement noise and not a standard-error/k×SE bound.
- There is **no post-acceptance re-evaluation**: the accepted trial is never
  re-measured on a held-out slice, never repeated "n times", never given a
  confidence interval. Retention begins at the next line.
- Failure mode is worst in the research repo: the winner is copied to
  `final/stage_output.md` by `max(score)` over all trials
  (`adverge/modes/swarm_rsi.py:87-93`), **even when the runner recorded no
  acceptance** (`summary["improved"]` is not consulted before the copy).
- Trials differ only by declared depth (`standard`/`deep`,
  `adverge/modes/swarm_rsi.py:19-23`) or by roster rotation
  (`peerforge-adverge-coding/adverge/modes/swarm_rsi.py:21-32`) — a best-of-2 with
  immediate retention is exactly the winner's-curse setup.

Dormant primitives that already implement the missing guard (do not re-implement):

- `peerforge-adverge-coding/adverge/self_improvement/regularized_rsi.py:11-20` —
  `evaluate(before, after, margin=0.05, min_samples=3)`: refuses when the sample is
  below minimum or the delta is below the margin. Imported **only** by
  `tests/test_improvement_harnesses.py:12`.
- `peerforge-adverge-coding/adverge/orchestration/rsi_regularizer.py:12-19` —
  damp/clamp a proposed step; no production caller.
- `peerforge-adverge-coding/adverge/subsystems/harness_delta_attribution.py:1-100`
  — splits a measured gain into `overfit` / `test_time_scaling` / `generalizable`
  using a `holdout_score`; only called by the CLI report command
  `adverge/cli.py:1169-1175`, where the operator supplies the numbers.
- `peerforge-adverge-coding/adverge/subsystems/goodhart_defense.py:17-41` —
  a `Holdout` partition that refuses to serve holdout ids to training; **no caller**.
- `peerforge-adverge-research/adverge/assurance/recheck.py:1-621` and
  `second_checker.py:1-199` — run a verification command **twice from fresh copies**
  with a clean environment, fail-closed on any mismatch, and report
  `consistent`/`inconsistent`. No production caller (the `assurance.pipeline_gate`
  that is wired at `adverge/pipeline/entry.py:166-180` does not import them; only
  `adverge/assurance/receipt.py` parses their report shape).
- `peerforge-adverge-research/adverge/retrieval/eval_rigor.py` — binomial standard
  error + CI machinery (`:7`, `:217-220`), used for retrieval-eval slices only.

Genuine gap sentence: **no repo re-evaluates an accepted optimization/self-improvement
trial before retaining it; the margin in `RSIRunner` is a fixed absolute delta, and
the two existing statistical guards (`regularized_rsi`, `recheck`) are dormant.**

Build on: wire `regularized_rsi.evaluate` into `RSIRunner` retention (or an
accept→recheck→retain step) and `assurance.recheck` as the repeat-measurement
primitive. Do not write a new statistics module.

---

## M6 — Contingency / task-dependent structure

| Repo | Verdict | Evidence |
|---|---|---|
| research | ABSENT | no router, no `task_kind`; mode comes from config/session only |
| coding | PARTIAL | `adverge/subsystems/complexity_router.py:31-52`; wired `adverge/orchestrator/__init__.py:259-266` |
| supervisor-prep | ABSENT (domain gate only) | `adverge/phases/task_kind.py:90-137`; called only `adverge/modes/swarm_sequential.py:35-61` |
| job-search | ABSENT (domain gate only) | `adverge/phases/task_kind.py` identical; caller `adverge/modes/swarm_sequential.py:35-61` |
| exam-prep | **PRESENT (advisory)** | `adverge/subsystems/complexity_router.py:59-148`; wired `adverge/orchestrator.py:248-262`; config block `adverge/config.json` `complexity_router` |

- `complexity_router` is a deterministic, LLM-free keyword counter: three keyword
  bands, `score_complexity` normalised 0..1, security keywords clamp to "high",
  thresholds `medium=0.45`/`high=0.70`, `mode_map` low→`swarm_solo`,
  medium→`swarm_convergence`, high→`swarm_sidekick`
  (`exam-prep/study-prep/adverge/subsystems/complexity_router.py:59-133`).
  It is **advisory by design**: `applied` is always `false` (`:129`, `:147`) and
  the suggestion is written to `tasks/<id>/complexity_suggestion.json` (`:151-156`).
  Wired on every dispatch (`exam-prep/study-prep/adverge/orchestrator.py:248-262`)
  and imported by the policy layer (`exam-prep/study-prep/adverge/policy.py:32`).
- exam-prep additionally has an escalation ladder `swarm_reviewer → swarm_sidekick
  → swarm_convergence` driven by run status (`exam-prep/study-prep/adverge/policy.py:1-31`).
- The coding repo has the same router (keywords at `adverge/subsystems/complexity_router.py:9-28`,
  default `enabled: True` at `adverge/config_loader.py:64`) wired at
  `adverge/orchestrator/__init__.py:259-266`.
- `task_kind` in supervisor-prep/job-search/exam-prep is a **different axis**: it
  classifies whether the prompt is in the product's domain and can refuse up front
  (`adverge/phases/task_kind.py:90` `classify`, `:118` `preflight`, `:139` `record`;
  policy `advisory` default vs `refuse`). It never recommends a structure.

Genuine gap: no repo classifies the *structure* a task needs (flat vs
design-build-test, coupled vs decoupled, explore-first vs build-first). The one
wired classifier maps *keyword complexity* → *mode*, which is a cost/latency proxy,
not a structure recommendation; and it is `applied: false` everywhere.

Build on: `complexity_router` (exam-prep + coding) for the deterministic
suggestion/receipt pattern; `task_kind` (`adverge/phases/task_kind.py:90-137`) for
the advisory-vs-refuse policy pattern. Do not write a new classifier shell — extend
the existing one with structure axes.

---

## M7 — Judge independence

| Repo | Verdict | Evidence |
|---|---|---|
| research | **PRESENT (strong)** | `adverge/runner/engine.py:612-652`, `:1705-1913`, `:1577-1599` |
| coding | PARTIAL | `adverge/phases/verify.py` (deterministic); `adverge/modes/swarm_verifier.py:37-48`; `adverge/retrieval/verify_claim.py:1-88` |
| supervisor-prep | PARTIAL | LLM verifier mode `adverge/modes/swarm_verifier.py:320-350` (opt-in, non-default); default judge deterministic `adverge/phases/verify.py:24-97` |
| job-search | PARTIAL | deterministic only `adverge/phases/verify.py:1-16` ("no judge model") |
| exam-prep | PARTIAL | deterministic only `adverge/phases/verify.py:31-90` |

Exact input assembly:

- **research, LLM verifier (`best_of`)**: `verifier_prompt_from_handoffs`
  (`adverge/runner/engine.py:628-652`) builds *"You are the verifier. Several
  candidates answered the same task… TASK: <<quoted task>>"* plus, per candidate,
  `"Candidate N (harness X), gate: <status>\nartifact: <path>\nexcerpt: <≤EXCERPT_CHARS, fenced>"`.
  The verifier never receives the generator prompt, the critique text, the
  revision history, or a full draft (path + bounded excerpt only). The older
  `verifier_prompt` (`:612-625`) is the same shape with bounded candidate text.
  Additional independence properties: the verifier may not choose a candidate it
  authored (`:1812-1821`, refusal recorded); a second verifier from a **different
  model family** must choose the same survivor or the choice is discarded
  (`:1857-1893`, `corroborate_verifier` default true); the deterministic gate is
  final (`:1705-1730`); self-selection and disagreement are integrity violations
  (`:1887-1893`).
- **research, convergence modes**: the "judge" is the operator's verify command run
  against the round's draft files (`engine.py:1577-1599`), with receipt/mutation
  checks; the verifier process is an external command, so it cannot see transcripts
  by construction.
- **coding**: the judge is `verify_draft` (deterministic tools on the artifact);
  `swarm_verifier` **declares** a verifier but never invokes it — the winner is
  `max(passing, key=composite_score)` (`adverge/modes/swarm_verifier.py:40-48`),
  despite the module docstring saying the verifier selects. The one genuine
  proposer/falsifier/judge assembly is claim-level:
  `adverge/retrieval/verify_claim.py:1-88` — falsifier receives no judge verdict
  (`:64-70`), judge must differ from proposer (`:74-78`), judge resolves from
  `probe_results` (`:79-85`); wired at `adverge/retrieval/session.py:318-395` but the
  probes/probe_results are **supplied by the caller** (CLI `--claims` file), so no
  agent is actually spawned by this path.
- **supervisor-prep, LLM verifier mode**: `_build_verifier_prompt`
  (`adverge/modes/swarm_verifier.py:320-350`) is task + each draft's content
  (bounded 6000 chars) + five criteria (completeness/correctness/clarity/efficiency/safety);
  returns JSON `rankings`/`selected_draft`/`reasoning`. No transcript. This mode is
  default-off, not the default mode, and **not ported** in job-search/exam-prep.
- **all app repos, default judge**: `run_verification_suite(revised_draft_path, ledger, …)`
  (`supervisor-prep/adverge/phases/verify.py:24-97`) reads the revised draft file
  and the objection ledger (metadata), never a transcript; job-search/exam-prep are
  pure deterministic tooling on the draft path.
- **tiebreakers** (`supervisor-prep/adverge/convergence.py:85-150`, coding
  `adverge/convergence.py:271-294`) are metric composites over verification
  results; no generator prose enters them.

Genuine gap: the *strong* assembly exists only for research `best_of`. The three
app repos and coding's convergence modes have no LLM that reads artifact+task and
issues an accept/reject with reasons; and coding's `swarm_verifier` labels a
deterministic `max()` as a verifier verdict.

Build on: `adverge/runner/engine.py:1705-1913` (handoff input, non-author
preference, second-family corroboration) and `adverge/retrieval/verify_claim.py`
(judge≠proposer, falsifier-blind-to-judge). Do not build a second verifier-input
contract.

---

## M8 — Communication topology control

| Repo | Verdict | Evidence |
|---|---|---|
| research | ABSENT | `adverge/runner/engine.py:1488` critiques all peers; no knob |
| coding | ABSENT | `adverge/phases/model_critique.py:54-113` critiques all peers |
| supervisor-prep | ABSENT | `adverge/modes/swarm_convergence.py:21` (N×(N-1) stated as invariant), `:438-451` (pair loop) |
| job-search | ABSENT | same loop `adverge/modes/swarm_convergence.py:360-410` |
| exam-prep | ABSENT | same loop `adverge/modes/swarm_convergence.py:464-555` |

- In research, a critic receives *every* other draft:
  `others = {h: texts[h] for h in texts if h != member.harness}`
  (`adverge/runner/engine.py:1488`). The commentary calls complete cross-critique an
  invariant, not a setting: `swarm_convergence.py:21` in supervisor-prep
  ("Cross-critique is complete: N×(N-1) critique streams").
- No config key controls peer-reading frequency, graph degree, or phase-level
  visibility. Searched all five `adverge/` trees for `critique_scope`, `topology`,
  `peer_fraction`, `communication_graph`, `critique_graph`, neighbour/adjacency
  controls — the only `adjacency` hits are unrelated graph algorithms in coding
  (`knowledge/scientific_graph.py`, `subsystems/modularity_checker.py`).
- Two things that *look* like topology control but are not:
  - `peerforge-adverge-research/adverge/swarm/swarm_graph.py` is **descriptive**
    post-hoc (overlap edges/clusters/hubs), and says so: "It does not prescribe
    agent exploration" (`:2-8`).
  - `peerforge-adverge-research/adverge/integrity/heterogeneous_reviewer.py:21-65`
    `assign_reviewer` assigns one alternate-backend reviewer to a *critique slot*
    for flagged stages (`security`, `crypto`, `formal_proof`), default off
    (`config.json` `heterogeneous_reviewer.enabled: false`) and only reachable from
    doctor probes (`adverge/doctor.py:224-230`). It is the nearest existing
    topology assignment primitive.
- The shared blackboard (`adverge/collaboration/blackboard.py`) and deterministic
  quorum voting (`adverge/collaboration/consensus.py`) exist but are used only by
  the chaos/redteam harnesses (`adverge/chaos/scenario_matrix.py:29-32`), not by any
  shipped mode.

Genuine gap: **the peer-reading graph is hard-coded to complete cross-critique in
every multi-agent mode; the operator cannot reduce coupling to test groupthink.**

Build on: the frozen-roster/phase-order structure already in the engine, plus
`heterogeneous_reviewer.assign_reviewer` as an existing slot-assignment precedent.
Do not treat `swarm_graph.py` as a control surface.

---

## M9 — Prompt-design assets

| Repo | Verdict | Evidence |
|---|---|---|
| research | PARTIAL | `adverge/runner/prompts.py:30-34`, `:139-178`, `:209-251`, `:254-286`, `:289-307`; judge format `adverge/runner/engine.py:612-652` |
| coding | PARTIAL (best roles) | `adverge/phases/critique.py:19-26`, `:42-120`; `adverge/contracts/critique.md:9-27`; `adverge/contracts/generate.md` |
| supervisor-prep | PARTIAL | `adverge/contracts/{generate,critique,revise,plan,review}.md`; prompts `adverge/phases/critique.py:70-97`, `adverge/modes/swarm_verifier.py:320-350` |
| job-search | PARTIAL | same 5 contracts + `sidekick.md`, `sidekick_main.md` |
| exam-prep | PARTIAL | same 5 contracts; `adverge/modes/swarm_relay.py:26` "Blind Fix Protocol" |

### (a) Do prompts tell explorers to challenge their own assumptions / note an alternative angle?

**No.** A repo-wide grep for "challenge … assumption", "alternative angle/approach/
method/explanation" over every `*.md`, `*.py`, `*.yaml`, `*.json` prompt asset and
phase file returned **zero** hits in all five repos. Generation prompts are
single-answer instructions: research `generate_prompt` (`prompts.py:139-178`)
demands "The draft, as markdown"; coding `contracts/generate.md` demands one
complete draft; supervisor-prep `contracts/generate.md:14-21` says "Follow the
specification exactly. Do not add features not in the spec." There is no
instruction to state uncertainty, a rejected hypothesis, or an alternative method.

### (b) Distinct team roles (construct / edge cases / step audit / alternate method)?

- **coding is the strongest**: five critique lenses `LENSES = ("correctness",
  "security", "performance", "readability", "generality")`
  (`adverge/phases/critique.py:19`), assigned deterministically per critic
  (`:25-26 assign_lens`, consumed in the prompt at
  `adverge/phases/model_critique.py:73` and emitted per objection at `:113`). The
  objection schema carries `lens`, `severity`, `evidence`, `suggestion`
  (`adverge/phases/critique.py:28-39`; contract `adverge/contracts/critique.md:9-27`).
  Coding also has genuine fixed *pipeline* roles
  (`adverge/orchestration/system.py:22`), distinct from lens roles.
- **supervisor-prep**: distinct coupling roles exist in the sidekick mode
  (main/sidekick: explorer, planner, implementer, reviewer —
  `adverge/modes/swarm_sidekick.py:13-23`; contracts `plan.md`, `review.md`), but
  the convergence team has **no lens diversity**: every critic gets the same
  instructions (`adverge/phases/critique.py:70-97`) and the same turn.
- **research**: roles are per-mode labels only — `swarm_convergence` → `("generator",)`
  (`adverge/runner/engine.py:140-141`), `swarm_relay` → `("generator","tester","fixer")`
  (`:142-144`), `swarm_sidekick` → `("main","sidekick")` (`:145-147`). In convergence,
  every member generates with `role=plan.roles[0]` (`:1400`), so no construct /
  edge-case / step-audit / alternate-method split exists.
- **job-search / exam-prep**: same as supervisor-prep at the contract level.

### (c) Structured ACCEPT/REJECT with the exact gap?

- **research**: the critic contract is line-marker based — either `NO_OBJECTIONS` or
  one `OBJECTION: <one sentence>` per line (`adverge/runner/prompts.py:247-250`,
  parsed at `:289-307`); revise must "address every objection or state in one line
  why it does not apply" (`:283-285`). The verifier returns exactly one line
  `CANDIDATE: <number>` (`adverge/runner/engine.py:624`, `:651`). The run verdict is
  `converged` / `verification_only_pass` / `verification_failed` / `unverified`
  (`engine.py:93-95`, `:2123-2135`). No judge returns "REJECT — the gap is X" to
  the author.
- **coding**: `swarm_verifier` returns `{"verdict": "accepted"|"rejected"|"accepted_below_gate", "scores", "threshold"}`
  (`adverge/modes/swarm_verifier.py:42-47`) — structured, but no gap text and no
  agent-authored reasoning; the chain has `accepted|rejected_regression|no_change`
  step decisions (`adverge/runner/chain.py:97`).
- **app repos**: the LLM reviewer contract returns per-issue
  `Severity/Location/Problem/Suggestion` blocks (`supervisor-prep/adverge/contracts/review.md:14-39`),
  so the *gap* is expressible, but there is no single `ACCEPT/REJECT` verdict with
  the gap: acceptance is the deterministic `pass` flag
  (`adverge/phases/verify.py:88`) and the tiebreaker's metric composite.
- Verdict tokens `ACCEPT/REJECT` appear in no prompt or judge schema in any repo
  (grep of `phrase-level` tokens: only chain step decisions and config enum values).

Build on: coding `LENSES`/`assign_lens` + objection schema (roles + evidence), and
the research `OBJECTION:`/`NO_OBJECTIONS` marker contract (machine-parsed, bounded).
Do not invent a second objection format; extend these with a verdict envelope
(ACCEPT / REJECT + gap + lens) and add the challenge/alternative-angle line.

---

## Dormant / half-built inventory (evidence of "class exists ≠ wired")

`peerforge-adverge-research`
- `explore_ac` phase plan with no dispatcher — `adverge/runner/engine.py:135-159`, `adverge/modes/__init__.py:15-17`.
- `generate_prompt(prior_objections=…)` parameter never passed by the engine — `adverge/runner/prompts.py:139-178` vs `adverge/runner/engine.py:1400-1404`.
- `assurance/recheck.py` + `assurance/second_checker.py`: no production caller (only receipt parsing references).
- `assurance/pipeline_gate` wired but default-off — `adverge/pipeline/entry.py:166-180`.
- `critique/saturation.py` telemetry-only, no caller — `adverge/critique/saturation.py:1-14`.
- `integrity/cross_round_hygiene.py` and `integrity/heterogeneous_reviewer.py` only reachable from doctor probes — `adverge/doctor.py:177-230`.
- `swarm/swarm_graph.py` descriptive only — `:2-8`.
- `collaboration/blackboard.py` / `consensus.py` used only by chaos/redteam — `adverge/chaos/scenario_matrix.py:29-32`.
- `modes/swarm_batch.py` and `modes/swarm_system.py` exist but are **not ported** (`adverge/modes/registry.py:24-32`); `orchestration/system.py` ships a `SystemRunner` no mode can dispatch.
- `learning/lesson_capture.py` reachable only from `adverge/doctor.py:672-673`.
- `orchestration/rsi.py:269-286` `run()` compatibility helper, test-only.

`peerforge-adverge-coding`
- Test-only phase modules (only import is `tests/test_phases_review.py:6-17`):
  `adverge/phases/adversarial_validation.py`, `context_aware_referee.py`,
  `hostile_referee.py`, `convergent_review.py`, `multi_style_critique.py`,
  `explore.py`, `explore_unknowns.py`, `parallel_verify.py`, `research_wave.py`,
  `promote.py`, `promote_builders.py`. Several are exactly the AMS primitives
  (hostile judge, convergent review, multi-style lenses, exploration planner).
- Test-only self-improvement harnesses — `tests/test_improvement_harnesses.py:9-14`:
  `self_improvement/regularized_rsi.py`, `rsi_classifier.py`, `pattern_rsi.py`,
  `failure_reviewer.py`, `fcer.py`, `stream.py`.
- `orchestration/rsi_regularizer.py:12-19` — no caller.
- `subsystems/goodhart_defense.py:17-41` `Holdout` — no caller.
- `fork_and_flush/*`, `forkflush/*`, `counterfactual/router.py` — only
  `tests/test_fork_flush_family.py:6-15`.
- `compounding/candidate_validator.py` — only `tests/test_singles_sweep.py:9`.
- `modes/swarm_verifier.py:37-48`: verifier role declared and recorded but never
  invoked; the winner is a deterministic `max()`.
- `subsystems/harness_delta_attribution.py` — only the CLI report command
  (`adverge/cli.py:1169-1175`), operator-supplied scores.
- `contracts/convergent_review.md:1-3` — a contract whose "content is generated".

`supervisor-prep`
- `rollback.SnapshotStore` is used only by `swarm_batch` (`adverge/modes/swarm_batch.py:521-524`, snapshot `:712`, restore `:751-757`), and `modes.swarm_batch.enabled` is `false` — `adverge/config.json:68-69`.
- `contracts/plan.md` / `contracts/review.md` are used only by the sidekick mode, which is not the default (`config.json` `mode: swarm_convergence`).
- `swarm_reviewer` (deterministic reviewer gate, `adverge/modes/swarm_reviewer.py:1-45`) is dispatchable but never the default and not used by the default path.

`job-search`
- `swarm_reviewer` registered opt-in only — `adverge/modes/registry.py:36-37`; `modes.swarm_reviewer.enabled: false` — `adverge/config.json:134`.
- No rollback module (unlike supervisor-prep); no critic-diversity telemetry.
- `swarm_convergence` returns `None` when max rounds pass without convergence (`adverge/modes/swarm_convergence.py:597`) instead of forcing a tiebreaker, so the caller can end with no artifact.

`exam-prep/study-prep`
- `swarm_relay` marked `deprecated: true` in `adverge/config.json`.
- `swarm_reviewer` opt-in/disabled as above.
- `modes/plan.py` is a live projection used by convergence/solo/sequential — not dormant.

---

## Build on this / do not duplicate

| Need | Existing asset to extend | Do not build |
|---|---|---|
| Diversity / groupthink telemetry | research `adverge/integrity/harness_trust.py:491-530`, `:559-650`, `:1928-1987`; coding `adverge/quality/critique_diversity_meter.py` + `assign_lens` (`adverge/phases/critique.py:19-26`) | a new diversity meter |
| Judge independence | research `adverge/runner/engine.py:1705-1913` (handoff input, non-author preference, second-family corroboration); coding `adverge/retrieval/verify_claim.py:1-88` (judge≠proposer) | a new verifier-prompt contract |
| Blind first round | existing GENERATE-before-CRITIQUE ordering + isolation config in all five repos | a new "blind mode" |
| Task-dependent structure | exam-prep/coding `adverge/subsystems/complexity_router.py` + `adverge/phases/task_kind.py:90-137` policy pattern | a new classifier shell |
| Archive / rollback / lineage | research+aapp repos `adverge/runner/chain.py` (accepted lineage `:2741-2776`, archive `:1270-1275`, decisions `:97`); supervisor-prep `adverge/rollback.py:34-101` | a new fork/rollback engine (coding's `fork_and_flush`/`forkflush` are dormant — decide first) |
| Winner's-curse guard | coding `self_improvement/regularized_rsi.py:11-20`; research `assurance/recheck.py` (repeat-run, fail-closed) + `retrieval/eval_rigor.py` (SE/CI) ; `subsystems/harness_delta_attribution.py` (holdout decomposition); `goodhart_defense.Holdout` | a new statistics/retention module |
| Structured verdict / roles | research `OBJECTION:` marker contract (`adverge/runner/prompts.py:289-307`) + verifier `CANDIDATE:`; coding objection JSON schema (`adverge/contracts/critique.md:9-27`) + 5 lenses | a second objection/verdict format |
| Topology assignment (future) | research `adverge/integrity/heterogeneous_reviewer.py:21-65` (slot assignment precedent) | a new graph/blackboard layer — `collaboration/blackboard.py` already exists, dormant |
| Phased orchestration | research `run_plan`; coding `run_stage`; app `swarm_convergence`/`swarm_sidekick` | a new orchestrator |

---

## Ranked genuine gaps (max 10)

1. **M5 — No post-acceptance re-evaluation before retention in the RSI loop (all
   five repos; worst in research where the best trial is copied to `final/` even
   when no trial was "accepted").** One measurement + a fixed 0.02 delta decides
   retention; no repeat/held-out measurement, no SE margin. The primitives to fix
   it (`regularized_rsi`, `recheck`, `harness_delta_attribution`, `Holdout`) already
   exist and are dormant. Highest value: it guards every other improvement we build.
2. **M8 — No communication-topology control: complete N×(N-1) cross-critique is
   hard-coded in every multi-agent mode** (research `engine.py:1488`, coding
   `model_critique`, three app repos). Groupthink cannot be tested or mitigated by
   the operator; no peer-reading frequency, degree, or graph knob.
3. **M1 — No independent exploration phase before the coupled build.** `explore_ac`
   has a phase plan and no caller (research `engine.py:135-159`); "explore" exists
   only as a one-sidekick codebase exploration step in supervisor-prep
   `swarm_sidekick`. Everywhere else the first phase is drafting.
4. **M1/M7 — Convergence modes have no judged winner and no verdict with a gap.**
   research picks `sorted(drafts)[0]` (`engine.py:1919-1920`); app repos use a
   metric tiebreaker (`supervisor-prep/adverge/convergence.py:85-150`); no repo has
   an independent judge that returns ACCEPT/REJECT plus the exact gap for the
   non-`best_of` modes.
5. **M3 — The three app repos have no output-diversity telemetry, and their
   independence claim is fabricated** (`job-search .../swarm_convergence.py:176-180`,
   `exam-prep ...:224-228`: `independent = len(agents)`; supervisor `:705` passes 0).
   Their critique schema also lacks a `lens` field, so the existing coding meter
   cannot be dropped in unchanged.
6. **M9 — No prompt asks an agent to challenge its own assumptions or record an
   alternative angle; no team-role lens split outside coding's 5 lenses; no judge
   returns a structured ACCEPT/REJECT with the exact gap.** Zero grep hits for
   assumption-challenge/alternative-angle prompts in all five repos.
7. **M4 — No archive resampling, counterfactual variation, or "ruled-out
   approaches" feedback.** Prior states are retained (ledgers, per-round draft
   dirs, git worktrees) but never re-sampled; the chain feeds the next step only a
   decision token ("Previous step outcome: rejected (reverted)").
8. **M2 — Blindness is unmeasured.** Round 1 is blind by construction, but no repo
   writes a receipt proving the round-1 prompt contained no peer text; only research
   measures duplicate drafts after the fact.
9. **M6 — Structure recommendation is complexity-only and advisory.**
   `complexity_router` maps keyword complexity → mode with `applied: false`
   (exam-prep wired, coding wired, absent in research/supervisor-prep/job-search);
   no flat vs design-build-test or coupled vs decoupled recommendation exists.
10. **M7 — Judge corroboration is `best_of`-only and absent where it matters most.**
    Research corroborates with a second model family for candidate selection; no
    app repo corroborates its LLM verifier (supervisor-prep has one verifier and no
    disagreement detection), and coding's `swarm_verifier` never invokes its
    verifier at all.

---

## Method notes and limits

- Audited by reading the phase/mode/orchestration/prompt files in full and by
  grepping for the mechanism vocabulary across all five `adverge/` trees; every
  claim above cites the file and line where the behaviour is defined or called.
- "Shipped" was decided from `adverge/modes/registry.py` (`PORTED_MODES`), the
  orchestrator dispatch tables, `run_plan`/`run_stage` call sites, and CLI entries —
  not from file existence.
- Not measured (out of scope of a static audit): runtime behaviour of the LLM
  harnesses, whether the app repos' deterministic ContentScorer discriminates well,
  and whether the dormant modules pass their tests. No production run was executed.
- `peerforge-adverge-research` and `peerforge-adverge-coding` share a byte-identical
  `adverge/orchestration/rsi.py` (md5 `25da5fdcbebe…`); the three app repos ship the
  same file. Findings on that file therefore apply to all five.
