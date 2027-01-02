# Patterns — matching the structure to the kind of work

`swarm_phased` has one opt-in setting, `pattern`. Its default is `general`, so a
run behaves exactly as before unless an operator asks otherwise.

## How the kind is decided

Every run is classified by a deterministic classifier
(`adverge/orchestration/patterns.py`) into one of seven work kinds — `general`,
`review`, `proof`, `creative_writing`, `minutes_extraction`,
`image_generation`, `code_repair` — using, strongest first:

1. an explicit operator `work_kind`;
2. the product's own `task_kind`;
3. the task text (artifact and output-form vocabulary);
4. the role label of a sub-process.

The result carries the kind, the recommended pattern, a confidence, and the
evidence that produced it. When the evidence is thin the answer is `general`
with `low_confidence: true` — the system says it does not know instead of
guessing. Batch items and phased sub-steps are classified as child units: they
inherit the parent's kind when their own text is silent and reclassify when it is
not.

## Choosing a pattern

| setting | behaviour |
|---|---|
| `general` (default) | the measured explore → prove → judge structure |
| `review_a_draft` | 3 critics → synthesize → outside check (retry the synthesis once) |
| `prepare_meeting_minutes` | extract separately → draft minutes → outside check (retry the draft once) |
| `create_an_image` | 3 directions → choose a brief → check the brief → render |
| `write_a_story` | premises → choose one → write → edit |
| `auto` | use the classifier's recommendation for this task |

`prover` is accepted as another name for `general`. `auto` is the only setting
that lets the classifier choose; everything else is the operator's decision.
Configure it per mode in `config/agents.yaml` under `modes.swarm_phased.pattern`,
or per run with `pattern` in the session config.

## What every pattern run records

`tasks/<id>/pattern/<pattern-id>/report.json`: pattern and work kind, every step
call (role, prompt excerpt, status), acceptance attempts, retries, unresolved
objections, and the final artifact. An outside check accepts only an explicit
`ACCEPT`; a rejection re-runs the named earlier step with the objections and is
bounded. When the retries run out the run records `exhausted` and writes the
unresolved list — it never publishes a fabricated pass.

## Where the patterns come from

The step structure of the task-specific patterns follows the ASRI builder
systems (`agent-sciences/systems`, fetched 2026-12-04: `review-a-draft`,
`prepare-meeting-minutes`, `create-an-image`, `write-a-story`; the prover is the
general structure). That repository carries no license, so only the *structure*
is adopted — every prompt in this product is its own wording, and each pattern
records its source in the catalogue.

## Measured: when a pattern is worth its cost

Two measurements (OPEN_GAPS §50, §51):

- **Easy/normal work:** on six checkable review and minutes tasks that one
  completion already handles, the patterns covered every planted fact too — but
  used **5.5x the calls**. No gain.
- **Long extraction (replicated three times):** on nine adversarial transcripts
  across three independent samples (11–14 checkable facts each, seven domains), a
  single completion missed 2–5 facts **every repetition** (mean 0.67–0.79), while
  `prepare_meeting_minutes` recovered every fact in 25 of 26 repetitions (mean
  0.99) — at 5–6x the calls and 3–10x the time. The dense review
  drafts showed parity at best: one pass already found the planted flaws, and the
  review pattern **dropped a flaw on one repetition**, so its synthesis is
  lossy.

Practical rule from that evidence:

| situation | recommendation |
|---|---|
| Long transcript, many decisions/actions/open questions, recall matters | use `pattern: prepare_meeting_minutes` (measured recall gain) |
| Short transcript or ordinary draft | one pass is as good and much cheaper |
| Reviewing a draft | not recommended: six structural attempts measured, mean 0.369 vs the single-completion baseline 1.000; critique recall is perfect (1.000) — the synthesis is output-budget bound, which is a model-contract limit, not a prompt tweak |
| Writing an image brief | measured parity at ~3.4x the calls — no gain; prefer one pass |
| Writing a short story | measured parity (slightly lower mean) at 2.4x — no gain; prefer one pass |
| Cost-sensitive run | keep `general` / single pass |

A paraphrase-tolerant re-score of the saved outputs (rubric: 60% content-word
overlap per expected fact, `scripts/score_patterns_rubric.py`) reaches the same
verdict: on the adversarial transcript sample the pattern still leads
(0.896 → 0.963), while the review pattern stays below the single completion under
both the strict keyword measure and the rubric. So the review's misses were not a
wording artefact; they are missing substance.

These are usage recommendations, not defaults: `pattern` stays `general` unless
an operator chooses otherwise. The samples are small (3 repetitions per task);
the claim is the recall gain on the adversarial transcripts, nothing wider.
