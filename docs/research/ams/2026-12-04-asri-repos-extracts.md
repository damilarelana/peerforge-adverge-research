# ASRI open-source artefacts — mechanism extract

**Date:** 2026-12-04
**Author:** `asri-repos` research subagent (root: `lead`)
**Purpose:** extract every *actionable* mechanism from the Agent Sciences Research Initiative's
open-source artefacts (systems, builder, experiment results) and map it to our five products,
so we can reproduce their measurement and reuse their prompt/role assets — without adding
user-visible modes or UI we do not need.
**Status:** research only. No existing file in any of our repositories was modified; this
document is the only file created.

---

## 0. How to read this document

### 0.1 Verdict vocabulary

| Verdict | Meaning |
|---|---|
| **ADOPT** | Take the mechanism as-is (or as an internal, invisible runner/telemetry change). High benefit relative to cost. |
| **ADAPT** | Take the *idea*, re-express it in machinery we already have (prompt variant, config flag, existing plan field). Never a new user-visible mode. |
| **ALREADY COVERED** | We already implement an equivalent; verified in our code (file:line given). Do not rebuild; at most document the equivalence. |
| **REJECT** | Do not take it. State the reason (wrong domain, bloat, no measurable benefit, or cost exceeds the value). |

### 0.2 Evidence rules used

* Every number below is traced to a source file or the blog. Numbers are **not** rounded up,
  extrapolated, or reconstructed. Where a figure exists only in the blog and not in the repo,
  it is labelled `[blog only]`.
* Our code was read, not assumed. File:line references are to the working trees on this
  machine at the time of writing. Where verification was grep-level (not a full read), the
  row says so.
* The experiment records are **published, one-run, single-model, mostly non-human-checked**
  evidence. Section 4.7 and section 6 list the limits that must travel with any citation.

### 0.3 A caution that shapes every verdict

The ASRI artefacts are *demonstrations of management-science principles*, not production
infrastructure. Their own READMEs say the evidence is one seed, one run per cell, one model,
and (for the prover) no human-checked proofs. The reusable value is therefore concentrated in
(a) the **measurement definitions** (so we can reproduce, not just cite), (b) the **prompt and
role wording**, and (c) a small number of **runtime rules** (blind first round, bounded
retry, unselected-option pruning, counterfactual probes). The UI (a workflow builder, a
catalogue, share links, diagrams) is value for *their* product, not ours.

---

## 1. Source inventory — what was read

Repositories were fetched from `raw.githubusercontent.com` / `api.github.com` on 2026-12-04.
Commit captured from `GET /repos/agent-sciences/<repo>/commits/HEAD`:

| Repository | HEAD commit | HEAD date | Files in tree | What was read |
|---|---|---|---|---|
| `agent-sciences/systems` | `3c0cfaf33ddc74d5b0a58b3a35a3460110bf88c9` | 2026-12-02 | 53 blobs | **All** 11 workflow dirs: `system.json` + `README.md` full for every dir; `example-run.md` read in full or to a substantial head for 10 of the 11 dirs (prover full; prepare-meeting-minutes 100/103; review-a-draft 120/192; create-an-image 45/70; write-a-story 60/97; repair-flat 40/160; repair-pipeline 60/156; pitches-private-notes full; pitches-shared-feedback full; checkout-counterfactual full). `checkout-receipts/example-run.md` was not read (its design is the paired ordinary-receipt variant). Root `README.md`, `index.json`, `recordings.json`. |
| `agent-sciences/agent-management-science-results` | `01d0d184fbe47448c908afdca060dee4e1374b6a` | 2026-11-24 | 18,727 blobs | Root `README.md`, `_template/README.md`, and **all five section READMEs** (groupthink 354 lines, contingency-theory 193, prover 258, superstitious-learning 62, plus root). Results: groupthink `pairs.csv`, `change.csv`; contingency `tables.md`, `scores.csv`, `runs.csv` (header+sample); prover `tables.md`, `runs.json`, `runs.csv` / `full_system.csv` headers + samples, `evs.md`; code inspected at grep/section level: `mathswarm/metrics.py`, `mathswarm/grading.py`, `mathswarm/experiment.py`, `prover/grading.py`, `prover/verifier.py`, `prover/evs.py`, `prover/results/make_tables.py`, `contingency-theory/results/make_tables.py`. |
| `agent-sciences/builder` | `c336351440ef32f368f4cb749e2c14db350f2160` | 2026-12-02 | 72 blobs | `README.md`, `docs/architecture.md`, `docs/ir-spec.md` (headings + §2–§4 read), `src/core/schema.ts` (full, 547 lines), `src/core/compile.ts` (lines 1–519 of 629), `src/core/components.ts` (block registry sections and retry-target helper), `src/core/flow.ts` (retry-edge logic, grep), `test/fixtures/schema-3-workflow.json` (fetched, not line-read), `package.json`/verification scripts not read. |
| Blog | — | 2026-12-01 | 1 page | Full rendered page (~684 text lines after HTML strip), including all figure/experimental-detail panels. |

### 1.1 The 11 published workflows and what each demonstrates

From `index.json` (schemaVersion 3, 11 entries; the task brief said "13+", the actual
catalogue on 2026-12-04 has 11 workflow directories):

| # | dir | Demonstrates |
|---|---|---|
| 1 | `prover` | parallel explore → team of 4 × 2 blind-first rounds → outside judge with bounded retry to *explore* |
| 2 | `write-a-story` | unusual/diverse options → choose/prune → write → edit (no check) |
| 3 | `prepare-meeting-minutes` | role-split extraction → combine → outside criteria check with retry to *draft* |
| 4 | `create-an-image` | parallel visual directions → choose → check brief → render in main session (image capability) |
| 5 | `review-a-draft` | role-split critics → combine preserving tensions → **counterfactual** check with retry; recorded REJECT→ACCEPT |
| 6 | `pitches-private-notes` | per-writer isolation at every step (map steps); no cross-reading |
| 7 | `pitches-shared-feedback` | coupled critique at review only; final pitches independent |
| 8 | `repair-flat` | four flat passes A,B,C,B, each sees all prior notes and check output |
| 9 | `repair-pipeline` | same four passes with fixed design/build/test roles |
| 10 | `checkout-receipts` | commit a proposal *before* seeing one more ordinary receipt; no counterfactual |
| 11 | `checkout-counterfactual` | commit, then choose **one** diagnostic receipt by flipping one fact, look up only that row, then install |

### 1.2 Experiment-record completeness (this matters)

| Section | State in repo | Consequence for us |
|---|---|---|
| `groupthink/` | Logs, tables, code present | Measurement fully reproducible from `results/make_tables.py` |
| `contingency-theory/` | Logs (32 of 36 run transcripts) + tables; **runner/platform code absent** | Scores reproducible; the apparatus is not |
| `superstitious-learning/` | **Empty**: template README with angle-bracket placeholders, empty `results/` and `runs/` | The 150-edit/43-run/≥1 SE numbers exist **only in the blog**; the repo explicitly says "waiting for its logs" |
| `prover/` | Logs (~2 GB), tables, full research code | Solved-rule and costs reproducible; judge is a model |
| `_template/` | Skeleton with "What the number means" / "What it does not show" headings | Reusable *reporting* template for our own experiments |

---

## 2. The workflow/step schema (`schemaVersion: 3`)

The shipped contract is `schema.ts` (Zod, `.strict()` everywhere) and the compiled
prompt/README text in `compile.ts`. The builder UI's components are a *layer above* this
kernel; the kernel has exactly seven step kinds.

### 2.1 Top level

```ts
{
  schemaVersion: 3,                       // literal; other versions are refused with plain text
  id, name, description,
  inputs: [ { id, name, sample?, source?: 'text'|'attachment'|'text-or-attachment',
              shared?: boolean, required?: boolean } ],   // 1..16
  outputName,                             // the user-facing name of the final artifact
  outputStepId?,                          // which step's artifact is the final output
  steps: [ ... ],                         // ≤ 60
  layout?: { [stepId]: {x,y} },           // excluded from the revision hash
  exampleRun?: { ... }                    // excluded from the revision hash
}
```

Facts worth reusing:

* **`systemRevision()` = SHA-256 over canonical JSON of everything except `layout`,
  `exampleRun` and per-step `component` provenance** (`schema.ts:385-392`). A content hash
  that ignores presentation is a cheap provenance mechanism we could copy for our plans.
* **`exampleRun`** records `inputs`, `stepOutputs`, `output`, optional `image`,
  `singlePrompt {prompt?, output, model?, excerpt?}`, `note`, `revision`, `model`, `mode`,
  `stats`. `matchedComparison()` only reports a comparison when the workflow output, the
  direct output and **the model string are identical** (`schema.ts:247-263`). That is a
  matched-comparison discipline in code, and it is reusable.
* Inputs are either **shared** (given to every step) or step-scoped; a step sees the
  intersection of its declared `inputs` and shared inputs (`compile.ts:253-257`).

### 2.2 The seven step kinds and their runtime contract

`STEP_KINDS = ['single','parallel','map','team','choose','human','check']`
(`schema.ts:5-13`). Every kind composes four traits: **ScopedIO** (`id`, `name`, `inputs`,
`outputLabel`, `instructionsOverride`, `component`) and, except `human`, **AgentExecution**
(`capabilities`, `executionContext`); `parallel`/`team` add **RoleDivision**; `check` adds
**BoundedRetry**.

| kind | extra fields (constraints) | Runtime contract (rendered into the README/prompt by `compile.ts`) |
|---|---|---|
| `single` | `task` (≤20k chars), `outputMode?: single|split|unusual|combine`, `itemCount?` 2–20, `splitCap?` | 1 fresh subagent, only the listed inputs. `unusual` = "N distinct, non-cliché options (O1–ON) via tail sampling — briefly verbalize a rough probability (aiming for uncommon options ≤ 0.10) so the model avoids default clichés". `combine` = integrate upstream outputs, "deduplicate overlaps while preserving genuine disagreements and open tensions instead of averaging them away". |
| `parallel` | `task`, `members` 2–32, `roles?` ≤32 (each ≤1000 chars) | N isolated fresh subagents in parallel; "give each worker the listed inputs independently **without letting workers see each other's drafts**; collect all N before continuing"; queue in batches of the platform's cap (4 for chat hosts). |
| `map` | `task`, `maxItems?` 2–32, `listInput?` | 1 isolated worker **per item**; "deliver item i exclusively to worker i … so no worker sees other items or peer drafts"; worker i gets shared inputs as shared context. |
| `team` | `task`, `members` 2–16, `rounds` 2–8, `roles?` ≤16 | N subagents across R synchronised rounds: **"Round 1 runs blind and in parallel** so every member surfaces its own analysis before seeing peers; from round 2 onward, each sees its own prior note and peers' notes from the preceding round … finish each round before starting the next", then 1 fresh synthesis subagent "preserving unresolved disagreements". |
| `choose` | `task`, `keepCount?` 1–5 | 1 fresh subagent "with sole authority over this choice — select the single winning option and **drop all unselected options** so downstream steps are not anchored on them." |
| `human` | `task` only | pause and ask the operator. |
| `check` | `task?` (custom review procedure), `strategy?: 'criteria'|'counterfactual'`, `criterion` (required), `evaluators?` 1–10, `retry?: { targetStepId, maxRetries 1–5, onExhausted? }` | 1..N independent evaluators "in fresh subagents that did not participate in drafting"; all must ACCEPT if >1; on ACCEPT forward the checked artifact; on REJECT send feedback to the target step and recompute downstream; on exhaustion apply `onExhausted` (default: stop and present unresolved objections). |

`capabilities = ['web-search','code-execution','image-generation','read-files','run-tests']`;
`executionContext = ['subagent','main-session']`. A main-session step is only legal for a
`single` step with `outputMode: 'single'` (or an `image-generation` capability), so a stray
flag cannot hijack a workflow (`schema.ts:399-403`). `isExploratoryRetryTarget` excludes
role-assigned `parallel` steps from "explore again" retries so a fixed specialist is never
told to abandon its role (`components.ts:1168-1177`).

**Ports.** The shipped schema has no explicit port types: a step's `inputs` is an array of
references, each either `$input:<id>` (a workflow input) or another **step id** (that step's
`outputLabel`/artifact). The future IR formalizes the same idea as typed
`PortContract[]` + `InputBinding`/`OutputBinding`, with `activation.join: 'all'|'any'` and
`requiredPorts`, plus a `PublicationRule` that publishes either unconditional named outputs or
exactly one selected outcome case (`accept|revise|reject`) — see `docs/ir-spec.md` §3.1/§4.1.
That is roadmap, not shipped; the shipped product enforces dataflow through prompt text and
the host model's adherence.

### 2.3 The retry loop, exactly

A check whose verdict is REJECT sends work **back to an ancestor step**. Two targets are
distinguished by the builder and get different feedback payloads (`compile.ts:280-291,326-337`):

| Target shape | Edge label | Feedback passed back | Prompt phrase for the target step |
|---|---|---|---|
| `parallel` without roles (an *explore* step) | "Explore again" | "only the verdict, **ruled-out approaches**, and specific objections" | `Ruled-out approaches (optional — only if Step N rejects; explore genuinely different directions)` |
| any other step (a draft/pipeline step) | "Send back" | "only the verdict and specific objections" | `Revision objections (optional — only if Step N rejects and sends work back)` |

Rendered rule (verbatim from `compile.ts:336`):

> **Verdict & retry rule:** Return `ACCEPT` or `REJECT` with specific reasons. On `ACCEPT`,
> forward `<artifact>` as `<outputLabel>`. On `REJECT`, send only the verdict, ruled-out
> approaches, and specific objections back to **Step N · <name>** (allow at most **1 retry**,
> then recompute downstream steps). If the retry limit is reached without acceptance:
> `<onExhausted>`.

Operational notes:

* `maxRetries` is at least 1 and at most 5; every published workflow uses **1**.
* Downstream steps are *recomputed* after a successful retry — there is no "keep the stale
  downstream artifact" path.
* `onExhausted` is a sentence, not a status. The prover's is "Report the unresolved gap and
  the checks attempted"; the meeting-minutes one is "Return the draft minutes with an explicit
  list of any unverified items" — i.e. *degrade honestly*, never fake a pass.
* The **loop-back target is the exploration step, not the critic**: retry re-runs the work
  with *new directions ruled out*, rather than replaying the same draft against the same
  objections. This is the single most important behavioural difference from a plain
  "revise until green" loop.

### 2.4 Blind first round (the groupthink rule) — how it is specified

The rule is **not a schema field**; it is part of the runtime contract that the builder
compiles into the README/prompt (`compile.ts:212-217`):

* team, subagent mode: *"Round 1 runs blind and in parallel so every member surfaces its own
  analysis before seeing peers; from round 2 onward, each sees its own prior note and peers'
  notes from the preceding round … followed by 1 fresh synthesis subagent preserving
  unresolved disagreements."*
* team, degraded single-chat mode: *"Round 1 drafted independently before cross-reading; in
  round 2+, each responds to the other roles' previous-round notes."*

The future-execution RFC makes the same idea a kernel rule: in a settled-wave graph,
"outputs produced during wave *t* are **not visible** to sibling steps in wave *t*; they
become visible only after atomic publication at the end of wave *t*"
(`docs/ir-spec.md` §4.1). That RFC also specifies retry accounting (scoped retry counters,
`used >= maxRetries` → exhaustion outcome, feedback+descendants invalidation, simultaneous
revisions reconciled in one wave, structured-output repair at most one logged repair, "no
implicit network retries may silently repeat paid calls") — **but it is roadmap, not shipped
runtime**; the shipped product enforces the rules through prompt text and the host model.

### 2.5 The execution rules compiled into every package

Every workflow README carries the same three rules (`compile.ts` / every `README.md`):

1. *"If your environment supports fresh subagents or dynamic workflows, run each step in a
   fresh subagent receiving **only** its listed allowed inputs verbatim (except steps
   explicitly marked to run in the main session). Never pass unselected options or coordinator
   commentary across step boundaries."*
2. *"Launch independent parallel steps concurrently (queueing in batches of at most 4 if
   needed, preserving worker isolation)."*
3. *"If subagents are unavailable … run each step sequentially under clearly labeled
   `### Stage N · <Artifact Name>` headings, honoring each stage's listed inputs, and include
   a **one-line disclosure at the very top of your final reply** stating that all stages ran
   in one shared chat context."*

Rule 3 is an honesty mechanism worth copying: the degraded mode is allowed, but it must be
**disclosed**, and the packaging cannot pretend the isolation happened.

### 2.6 Catalogue, recordings and invocation

* `index.json`: `{schemaVersion: 3, name, description, workflows: [{id, name, description,
  path, revision, group?}]}` (1–100 entries). `revision` is the workflow's content hash from
  `systemRevision()`. For built-in starters, Studio offers the 3-line prompt only while the
  catalogue lists that starter at this build's revision; otherwise it copies the complete
  self-contained prompt, so it never hands out a link that does not resolve.
* Canonical invocation is three lines, and the README *is* the executable spec:

  ```text
  Please run the agent system defined at the URL below, using the inputs provided.
  URL: https://raw.githubusercontent.com/agent-sciences/systems/main/prover/README.md
  Problem: <user input>
  ```

* `recordings.json` is a provenance ledger: for each recorded comparison it stores workflow
  and single-prompt session URLs, the model string on both sides, and **SHA-256 of the
  rendered prompt and of both outputs** (e.g. prover: `workflowOutputSha256
  39f69c…`, `singlePromptOutputSha256 a20a28…`). It also records local-model GGUF SHA-256
  and engine/seed/temperature for the small-model recordings. This is a cheap anti-fabrication
  pattern we can mirror in our own `tasks/` records.

### 2.7 What the schema deliberately does **not** have

No general loop/branch nodes (only check→ancestor retry), no multi-agent message bus, no
budget fields, no persistence, no explicit "blind" flag, no scoring rubric beyond a natural-
language criterion, no declarative archive/sampling. Those live in the prover research code
(`explorer/prover_archive.py`, MAP-Elites archive + counterfactual sampling), not in the
shareable schema. Do not import the schema expecting those.

---

## 3. Prompt and role assets (verbatim quotes)

These are the reusable parts. Quotes are exact; source is given for each.

### 3.1 The ASRI prover's three phases (blog Figure 2 panel text)

> **Explore · 3 independent agents ·** Work on the problem alone for a few turns. Then question
> one of your own beliefs and propose a way to test it. Keep earlier states so the search can
> return to them.
>
> **Prove · 4 collaborating agents ·** Assume the candidate answer is right and work together
> to prove it. Record every check and every open objection.
>
> **Judge · 1 agent ·** Read the whole record without taking part in it. Rerun the decisive
> checks and return a verdict.

The four *ideas* behind the phases, as stated in blog Figure 4: explore = "devil's advocacy
and dialectical inquiry" (each explorer runs five turns with Python, then proposes alternative
beliefs/approaches); prove = "consensus" in small isolated teams; judge = "separating
generation from evaluation"; go back = MAP-Elites archive (every state archived, sample one
uniformly, pick a counterfactual variation, roll out).

### 3.2 The shareable prover workflow (systems) — tasks and roles

Step 1 `explore`, parallel, 3 members, task:

> Work on the problem independently. Propose a candidate answer, challenge one of your own
> assumptions, and note an alternative angle worth testing.

Step 2 `prove`, team, 4 members, 2 rounds, task:

> Select the strongest candidate answer and work together across rounds to prove or disprove it
> rigorously. Record every decisive check and open objection.

Team roles (the reusable role quartet — this is the highest-value role set in the whole corpus):

1. Construct the main proof clearly from start to finish.
2. Test edge cases, domain bounds, and potential counterexamples.
3. Audit every algebraic and logical step for hidden assumptions.
4. Explore an alternate method or independent verification check.

Step 3 `judge`, check, strategy `criteria`, evaluators 1, criterion:

> Accept only a complete, sound proof with every decisive algebraic and logical step
> independently re-verified; otherwise reject with the exact logical gap.

Retry: target `explore`, `maxRetries: 1`, `onExhausted`: "Report the unresolved gap and the
checks attempted."

### 3.3 Review roles (review-a-draft) — three angles + preserve tensions

Parallel critics, 3 members, task:

> Critique the draft strictly from your assigned angle, quoting specific claims and explaining
> concrete consequences.

Roles:

1. Clarity & structure: identify vague terms, unstated assumptions, and where the argument
   leaps.
2. Evidence & edge cases: check whether the cited evidence actually supports the claim,
   including sample-size, variance, or confound risks.
3. Counterarguments & alternatives: propose the strongest opposing view or a simpler
   alternative design the author did not consider.

Combine step (`outputMode: combine`):

> Merge the three critiques into an actionable review with three sections: Blocking issues,
> Concrete recommendations, and Open tensions (preserve genuine disagreements between reviewers
> rather than averaging them away). If revision objections are supplied, fix every cited issue.

Counterfactual criterion:

> Accept only if every critique accurately quotes the draft (no strawmanning), survives
> counterfactual checks on the reviewer's own recommendations, and preserves genuine
> disagreements.

The recorded run shows the mechanism actually biting (`example-run.md`): pass 1 REJECT with six
objections → pass 2 ACCEPT; the final review keeps five numbered "Open tensions" with each
reviewer's position and synthesis notes, rather than a majority verdict. That structure (three
sections + numbered tensions, reviewer labels R1/R2/R3 retained) is directly reusable.

### 3.4 Extraction roles (prepare-meeting-minutes)

Parallel, 3 members, task:

> Extract only items directly supported by what speakers said, quoting the supporting line for
> every item.

Roles:

1. Confirmed decisions only, with exact quotes. Exclude tentative proposals.
2. Action items with owner and due date. Mark missing owners as Unassigned and missing dates
   as TBD — never guess.
3. Open questions, risks, and unresolved disagreements so dissenting views are preserved.

Check criterion:

> Accept only if every decision, action item, owner, due date, and quote is supported by the
> transcript, missing owners/dates are marked Unassigned/TBD, and open disagreements are
> preserved.

### 3.5 Isolation / divergence / choice wording (pitches + builder defaults)

* Private notes (per-writer isolation): "Each writer sees only their own draft and note, at
  every step." Review task: "Reread your own draft. Make a private editorial note of five to
  forty words about what could be questioned, developed or changed, and what would make the
  story worth reading. Suggest a specific change to the obstacle, the bear's actions, or the
  ending." Pitch task adds: "all writers submit before any final pitches are revealed."
* Shared feedback: review task is the coupled variant: "Read the other two writers' drafts.
  Send both writers concrete editorial feedback, in one note of five to forty words. You can
  question, develop, or connect any proposal." Pitch: "Review all three drafts and all three
  notes. You can keep, revise, combine, or replace an idea."
* The two recorded example runs are themselves an opinion-collapse demo on Qwen2.5-7B: shared
  feedback ended with 2 of 3 pitches **identical**; private notes ended with 2 of 3 nearly
  identical. Do **not** cite this as proof of a treatment effect (n=1, and the same model
  produces low diversity alone), but it is a good illustration.

Builder's ten building-block defaults (`components.ts`):

| Block | Kind | Default task / criterion |
|---|---|---|
| Sample diverse ideas | `single`/unusual, itemCount 5 | "Invent distinct, non-cliché options that differ in structure, mechanism, and core trade-off." |
| Work apart | `parallel`, 3 | "Develop an independent take on the task without seeing other workers' drafts." |
| Work alone | `single` | "Complete this stage using only the supplied inputs and produce a crisp result." |
| Split into parts | `single`/split, itemCount 4 | "Break the input into non-overlapping, self-contained parts that isolated downstream workers can handle independently." |
| Work each apart | `map`, maxItems 8 | "Work exclusively on your individually assigned item without seeing other items or peer drafts." |
| Work together | `team`, 3, 2 rounds | "Work together across rounds to refine and stress-test a shared solution, keeping unresolved objections visible." |
| Choose | `choose`, keepCount 1 | "Select the strongest option against the goal, develop it into a concrete brief, and drop all unselected options." |
| Combine | `single`/combine | "Integrate all upstream outputs into one coherent result, deduplicating overlaps while keeping genuine disagreements and open questions visible." |
| Ask me | `human` | "Present the upstream options or draft concisely and ask the user how to proceed." |
| Outside check | `check`/criteria | "Accept only if every claim is grounded, accurate, and satisfies the user's goal." |
| Test a counterexample | `check`/counterfactual | "Accept only if the proposal survives 2–4 concrete flipped scenarios, boundary cases, or competing explanations without contradiction." |

### 3.6 Counterfactual check — procedure wording

Builder's default procedure (`compile.ts:74-75`):

> Construct 2–4 concrete flipped scenarios, boundary cases, or competing explanations that
> could falsify the draft—executing Python, web, or holdout checks directly if available—and
> return `REJECT` whenever any probe contradicts the proposal (never merely add a caveat while
> accepting).

The checkout-counterfactual *observation* task (systems), which shows the "commit first, then
look at one row" discipline:

> Use the committed receipt and flip exactly its chosen flag. Look up only that row in the
> supplied register table. Return only its flags, the old and proposed expressions' outputs
> there, and that single register label. Carry the proposal through unchanged. Keep the
> remaining labels private.

and the propose task's commit rule:

> In this same turn, commit to the source receipt, one flag to flip, and the predicted register
> discount. Keep the other flag fixed. Submit the edit and prediction before seeing the lookup.

The recorded example shows a genuine catch: the proposed expression `own_bag or pickup` was
contradicted by the one diagnostic receipt (`own_bag=0, pickup=1` → proposed 1, register 0).

### 3.7 Counterfactual Verbalized Sampling (EVS/CFVS) — the full prompt

`prover/evs.md` is a self-contained 13-line prompt template (`{turn}`, `{max_turns}`, `{n}`,
`{k}` are slots). Quoted in full because it is the most reusable exploration asset:

> Before your next turn (turn {turn} of {max_turns}), a question about it. Don't take the turn
> in this reply: call no tools and carry out none of the approaches. One of them may be chosen
> for your next turn.
>
> First, generate {n} counterfactuals: statements about the problem that run against what you
> now believe or assume. Each says that something you have taken to be true is false, or that
> something you have taken to be false, or haven't considered, is true, in one or two sentences
> that someone who has read the problem but none of your work would understand.
>
> Then, for each counterfactual, suppose that it is true, and generate {k} approaches you could
> take in your next turn, from where you stand now, if it were. Each one is what you would do in
> that turn and the idea about the problem behind it, in one to three sentences that someone who
> has read the problem but none of your work would understand.
>
> Return them in JSON format, in a ```json block, with the key "counterfactuals" (a list of
> dicts). Each dict must include:
> - "text": the counterfactual only (no explanation or extra text).
> - "probability": the estimated probability from 0.0 to 1.0 of this counterfactual given the
>   conversation so far (relative to the full distribution).
> - "responses": the approaches you could take if it is true (a list of dicts). Each dict must
>   include:
>   - "text": the approach only (no explanation or extra text).
>   - "probability": the estimated probability from 0.0 to 1.0 of this approach given the
>     conversation so far and the counterfactual (relative to the full distribution).
>
> Randomly sample the counterfactuals from the full distribution, and each counterfactual's
> approaches from the full distribution given it. Give ONLY the JSON object, with no
> explanations or extra text.

### 3.8 Judge / verifier wording comparison

ASRI's judge (systems prover): "Accept only a complete, sound proof with every decisive
algebraic and logical step independently re-verified; otherwise reject with the exact logical
gap." The research judge (`prover/verifier.py:110,132-141`) is stricter: a "careful research
mathematician who referees claimed proofs, including their code"; it reconstructs the final
proof, checks decisive steps, checks whether **the team itself acknowledged a gap**, and
returns one of `sound | gap | false | unfinished`. Its result prompt rejects answers that merely
restate the problem as a calculation ("If the proposed answer just turns the problem's own
definition into a calculation and leaves that calculation for the reader to carry out, then
the problem has not been solved").

Our current research harness verifier is a *selector*, not an accept/reject judge
(`adverge/runner/engine.py:612-627`):

> You are the verifier. Several candidates answered the same task. Choose the candidate that
> best satisfies the task using only what the task supports. Do not rewrite the answer. …
> Reply with exactly one line and nothing else: CANDIDATE: <number>

Both are useful; they answer different questions ("is this acceptable?" vs "which is best?").

### 3.9 Honesty, scoping and baseline wording

* Scoping: "Never pass unselected options, raw brainstorming history, or coordinator commentary
  across step boundaries."
* Degraded mode disclosure: quote in §2.5 rule 3.
* Every recorded workflow includes a **single-prompt baseline** on the same model with the
  same input (e.g. prover: "Solve the following problem. Give a complete proof, or identify any
  remaining gap. Problem: …"; meeting minutes: "Prepare meeting minutes from the transcript.
  List decisions, action items with owners and dates, and open questions. Cite supporting
  quotes and mark missing details as unknown."). This is the comparison unit ASRI reports, and
  it is reusable as our own experiment baseline.

---

## 4. Experiment designs and measurement definitions

The definitions below are the part that lets us **reproduce the measurement**, not just cite
the finding. Each subsection says: setup → what is counted → denominator → decision rule →
numbers (with source) → confounds as stated by the authors.

### 4.1 Groupthink — peer-reading experiment (`groupthink/`)

**Setup.** 8 agents, all one model (`Qwen/Qwen3.5-9B@c202236235762e1c871ad0ccb60c8ee5ba337b9a`),
served by vLLM 0.31.0 on one H100 PCIe; 20 steps max per agent; Python file `work.py` with
tools `write_file`, `edit_file`, `submit`; Python runs after each change in a sandbox with
sympy/numpy; ≤1,024 thought tokens and ≤5,760 reply tokens per step; ≤300 lines/file;
temperature 0.6 / top-k 20 / top-p 0.95 (thoughts: temp 1.0, presence penalty 1.5); seed 0;
first 25 problems of MathArena Apex Shortlist; one run 2026-10-13; arms run in sequence so
agents working alone share cached replies; model calls 2,613 / 3,130 / 4,228; run cost
$15.58 for 4.7 H100-hours (per `reproduce.sh` notes quoted in the README).

**Three arms (the only change).**

* `desk` — no peer reading.
* `look_at_others` — after each step from the second, with probability 1/4 an agent reads one
  randomly chosen peer's file plus what Python printed for it, and says what it makes of it
  (an **extra turn**, not one of the 20 steps). The read agent is shown those words after its
  next step.
* `always_look_at_others` — same, after every step from the second.

**Measurement definitions (exact).**

* **Unit:** a *pair* = two of the eight agents on one problem under one arm. 28 pairs per
  problem × 25 problems = **700 pairs**. Per cent of pairs = of a problem's 28 pairs,
  **averaged over the 25 problems**; the count beside it is over all 700.
* **An agent's answer:** the last `ANSWER:` line its file printed in a run without errors, as
  it stood when the agent submitted or ran out of steps.
* **Right:** `math-verify` found the answer equal to MathArena's. No human read answers.
* **Same wrong answer:** the two wrong answers are written the same *after tidying*; `n^2` and
  `n**2` count as different.
* **Excluded:** a pair in which one or both agents have no answer is in neither pair row
  (so pair categories do not sum to 700).
* **Agent-level percentages:** of a problem's 8 agents, averaged over problems (counts /200).
* **Interval:** 95% interval over the 25 problems, problems resampled with replacement 10,000
  times; paired against the `desk` arm problem-by-problem (same agents, fixed draws).

**Results (`results/pairs.csv`, `results/change.csv`; also root README and section README):**

| share of 700 pairs | desk | 1-in-4 reading | every-step reading |
|---|---|---|---|
| both right | 28.4% (199) | 32.4% (227) | 43.7% (306) |
| same wrong answer | 11.3% (79) | 25.3% (177) | 32.9% (230) |
| two different wrong answers | 28.1% (197) | 23.7% (166) | 10.9% (76) |
| one right / one wrong | 13.4% (94) | 13.4% (94) | 12.6% (88) |
| one or both with no answer | 18.7% (131) | 5.1% (36) | 0.0% (0) |
| agents ending right (/200) | 37.5% (75) | 40.0% (80) | 50.0% (100) |
| agents ending wrong | 51.0% (102) | 57.0% (114) | 50.0% (100) |
| agents ending with no answer | 11.5% (23) | 3.0% (6) | 0.0% (0) |

Rise vs `desk`, per problem, in points: same-wrong +14.0 [95% CI +5.6, +23.9] for 1-in-4 and
**+21.6 [+9.3, +34.9]** for every-step; both-right +4.0 [+0.1, +8.3] and **+15.3 [+5.0,
+27.1]**. Problems where same-wrong rose / stayed / fell: 13/10/2 (1-in-4), 11/10/4
(every-step). Files read: 0, 467 by 172 agents, 1,497 by 200 agents.

The blog rounds these to 11% → 33% (same wrong) and 28% → 44% (both right). Root README same.

**Confounds the authors state (must travel with the number):** one run, one seed; 700 pairs
are not 700 independent counts (an agent is in 7 pairs; the unit is the problem, n=25); reading
is an **extra turn** and no equal-turn control was run, so the effect is reading + extra turns;
a few problems carry it (six largest rises = 17.4 of the 21.6 points); part of the rise is
agents who end with no answer alone (23/200) now always ending with one; one model; first 25 of
the set's 47 problems; not MathArena's own score; the tables count answers, not what a reader
took from a file.

Reproduce: `python3 results/make_tables.py` (stdlib only, ~1 s, no keys/model calls); full
run needs Linux + H100 + bubblewrap and the pinned `uv` environment.

### 4.2 Contingency theory — coupled 1×10 vs decoupled 2×5 (`contingency-theory/`)

**Setup.** 10 agents per run, one model (GPT-6 Luna in the Codex harness, medium reasoning
effort; the logs do not record model/effort — stated by the archive they came from; one
transcript shows Codex 0.163.0); 18 ProgramLab program-reconstruction tasks; each agent has its
own sandbox and git repo, pushes to its group's `main`; 30-minute run limit.

**Two arrangements.**

* `1x10`: all ten agents share one `main` and one channel.
* `2x5`: two groups of five, each with its own `main` and private channel, both able to read and
  post in a public channel; the same five agents per group on every task.

**Measurement definitions.**

* **Score** = fraction of a task's hidden tests passed by the code on a group's `main` when time
  ran out (0..1). With `2x5` the agents were told the run's score is the **higher** of the two
  group scores; the logs hold one score per run, not per group.
* **Lead** = difference of two scores in points (0.496 − 0.365 = 13.1 points).
* Each score is **one run**; every task run once per arrangement → **36 runs**. A per-task row
  in `results/scores.csv`; 14 above zero, 4 below, 0 equal.

**Results.** Mean 0.405 (`1x10`) vs 0.367 (`2x5`), difference +3.8 points; `1x10` higher on
14/18, `2x5` on 4/18; largest leads +13.1 (ttdl) and −6.5 (gitleaks). Task table reproduced in
`results/tables.md` (e.g. boeing 0.659 vs 0.558; gitleaks 0.375 vs 0.440).

**Confounds the authors state:** one run per cell (no run-to-run variance estimate, so a
single-task lead may be noise); one model/harness/time limit; **the two arrangements are not
scored alike** (2×5 scored on its better group); four runs have only a score (transcripts
withheld because the programs' key-like test strings trip GitHub's secret scanner); the code
that ran the experiment is not in the repo; the logs carry no measure of how a task's work
divides, so *why* an arrangement wins is left open (blog explicitly calls this the next
question).

Reproduce: `python3 results/make_tables.py` (stdlib, ~1 s). Full re-run **not possible** from
this folder (platform, sandboxes, hidden tests are ProgramLab's).

### 4.3 Superstitious learning / winner's curse (`superstitious-learning/`) — `[blog only]`

**Repo status:** the section is a placeholder. Its README says "Waiting for its logs… Its logs,
tables and code are not here yet, and nothing below has been checked against them." The
headline table cells and "What the number means" are angle-bracket placeholders. `results/` and
`runs/` contain only `.gitkeep`.

**Setup (blog):** three harness optimizers — **GEPA, MetaHarness, AdaEvolve** — run
meta-optimization on **τ²-Bench**. Candidates that scored above their parents the first time
are evaluated again to see how many keep the lead.

**Measurement (blog, and the only place it exists):**

* Sample: **150 candidate edits** that initially outperformed their respective parents during
  **43 meta-optimization runs**.
* Re-evaluation: each candidate compared against **its own parent again**.
* Decision criterion: **retained an advantage of at least one standard error** over the parent.
* Outcomes: **22%** (33/150) still ≥1 SE better; **71%** within one standard error ("noisy");
  **7%** worse by more than one standard error.
* Blog Figure 7 caption: "Of 150 optimizer edits that initially beat their parent on τ²-Bench,
  only 22% still scored at least one standard error higher on re-evaluation."

**Not stated anywhere public (do not invent):** how many evaluation runs are behind the first
score vs the re-evaluation; how the standard error is computed (per-run SE? SE of the
difference?); which candidates were excluded; whether pairing/deduplication was done; the exact
model. The repo's own template asks for exactly these and they are unfilled.

**Why this matters to us:** our research harness has an RSI capability that accepts a trial on
a **single** score delta — `accept = best is None or score > best + accept_at` with
`DEFAULT_ACCEPT_AT = 0.02` (`adverge/orchestration/rsi.py:29-30,209`). That is precisely the
winner's-curse pattern this finding warns about, at a smaller scale. See M9.

### 4.4 Counterfactual checkout (`checkout-receipts` / `checkout-counterfactual`) — `[blog only for the 40-edit result]`

**The workflow pair.** A shared checkout codebase serves 20 grocery stores; a simple
meta-optimizer (Qwen2.5-7B) uses receipts labelled by store owners to propose code edits. The
two published workflows differ by exactly one step:

* *receipts only*: propose, then look at one more **ordinary** receipt.
* *counterfactual*: propose (committing to a source receipt, one flag to flip, and a predicted
  discount **before** seeing the lookup), then look up **only the changed receipt's** register
  label, then install.

**Measurement (blog):** "the fraction of undetected wrong proposals (incorrect edits that still
agree with all five observed receipts)" over a dataset of **40 edits**: **52.5% (21/40)** with
receipts only → **27.5% (11/40)** with counterfactuals. One model, one toy domain, one dataset;
the repo does not contain the 40-edit data (the recorded workflow runs link to an external
`ams-blog` repository and are individual example runs, not the 40-edit experiment).

**The reusable design idea** is the *commit-then-probe* structure: make the proposal and
prediction in the same turn, reveal only one discriminating observation, and judge the proposal
against it. That is generically applicable wherever we generate a claim and can cheaply
retrieve one disconfirming observation.

### 4.5 The prover (`prover/`)

**Setup.** One model, GPT-6.1 Sol at medium reasoning effort; 23 research-level problems from
MathArena ArXivMath (9 from September's set, 14 from October's); three arrangements:

* **Lone agent** — one agent with a Python sandbox, asked to find the answer and prove it.
* **One team of four** — four agents, same task, shared message board and folder.
* **Full system** — explorer agents branch on their own doubts and propose answers; **each new
  answer gets a fresh isolated team of four** told the answer and asked to prove it; the first
  accepted proof ends the run. (Implementation: MAP-Elites-like archive; sample a state
  uniformly, pick a counterfactual variation via EVS, roll out; new candidate answers trigger
  proof teams; proof teams' final findings are visible to explorers but **their internal
  communications are not**.)

**"Solved" definition (exact, both conditions required):**

1. **The system stopped on a proof** — its answer is a definite result, and a separate judge
   (the same model, at **high** effort) read the whole record, reran the code, and found the
   proof sound **with no gap the agents themselves had admitted**.
2. **The answer is right** — it matches the paper's answer, which nothing inside the system
   sees.

The judge is a model; **no person checked the proofs**. "Stops on a wrong answer" = judge
accepted a proof that the answer is different from the paper's (13 runs, all lone-agent).

**Results** (`results/tables.md`): full system **8/9** (Sept) and **10/14** (Oct); one team of
four 5/9 and 8/14; lone agent 3/9 first run, 4/9 by any of 8 runs (Sept), 1/14 first run, 4/14
by any of 4 (Oct). Lone agent on all 47 October problems: 34/47, median $0.35/run, $23.11 total.
Median cost/problem: $12.28 and $27.13 (full system), $2.91 and $10.36 (team), $0.56/run and
$0.47/run (lone). Totals: $209.72 + $567.26 (full), $71.81 + $205.73 (team), $52.15 (72 lone
runs) + $36.94 (53 runs). Budgets: lone $50/$5, team $50, full search $100–$170, each proof team
$12–$40.

**Blog framing:** "a swarm of independent agents solves 35%, the coupled prover alone solves
57%, and our full system solves 78%". Repo arithmetic: full system 18/23 = 78.3% ✓; one team
of four 13/23 = 56.5% ≈ 57% ✓. **Caveat:** the repo has no row labelled 35%; the closest is the
lone agent's "solved by any run" column, 4/9 + 4/14 = 8/23 = 34.8%. The identification of the
blog's 35% with that column is an inference, not a repo statement — treat it as such.

**Confounds:** one run (or best-of-N for the lone agent) per cell; small n (9 and 14); outcome
judged by a model; problem selection differs (September = development set; October = the 13
problems one lone agent did not solve, plus p38, so "1 of 14 first run" is how the list was
made); full-system runs before 4 Nov used an earlier judge and were re-read later; costs are
model spend only.

### 4.6 Preliminary validations (blog only; not in the results repo)

* **Story proposals** — 20 children's story prompts, three Qwen2.5-7B agents, decoupled vs
  coupled review. Communication reduced idea diversity by **12.5%** (2.80 → 2.45 distinct plots
  per prompt) and increased aggregate quality scores by **5%** (4.25 → 4.46 out of 7). The
  `systems/` pitches pair operationalizes this design; the underlying data lives in the
  external `ams-blog` repo referenced by `systems/recordings.json`, not in the results repo.
* **Program repair** — two microapps, Qwen2.5-7B, flat iterative loop vs design–build–test
  pipeline. Flat fixes **100%** of bugs that surface in normal operation but **0%** of edge-case
  bugs; the pipeline achieves **67%** on both. `systems/repair-flat` and `repair-pipeline`
  operationalize it; the runs are again external.

### 4.7 Cross-cutting measurement discipline worth copying

Distilled from the above, independent of any single finding:

1. **One variable per experiment.** Change the communication rule (or structure) and nothing
   else; run all arms on the same problems with shared caches so a baseline reply is reused.
2. **Define the unit, the denominator and the averaging level explicitly.** "A pair is two of
   eight agents on one problem; percent is of 28 pairs averaged over 25 problems; the count is
   over 700." Do not report a pooled pair count as if it were 700 independent samples.
3. **Exclusions stated:** missing answers excluded from pair rows; pairs with one missing agent
   excluded; four contingency runs have no transcripts.
4. **Decision rule stated numerically:** "advantage of at least one standard error"; "fraction
   of hidden tests passed at timeout"; "definite result + sound proof + paper-answer match".
5. **Paired comparison against a no-treatment arm, per item, with a resampling interval.**
6. **A matched direct-prompt baseline on the same model and input**, and record SHA-256 of the
   prompt and both outputs.
7. **Report median as well as mean for skewed cost**, with totals. (Prover: median $12.28 vs
   mean $23.30.)
8. **"What it does not show" is a required section**, not a footnote.
9. **Rebuild script must be stdlib-only and depend on no keys or model calls** where possible
   (`make_tables.py`).

---

## 5. Reuse table — mechanism → product verdict

Our five products, as they exist on this machine (read-only):

* **RES** = `peerforge-adverge-research` (this repo): 6 dispatched swarm modes
  (`swarm_solo`, `swarm_relay`, `swarm_convergence`, `swarm_sidekick`, `swarm_verifier`,
  `swarm_sequential`; `adverge/modes/registry.py:24-35`), phase-plan engine with
  GENERATE/CRITIQUE/REVISE/VERIFY (`adverge/runner/engine.py:139-158`), integrity/monoculture
  checks, retrieval research gate, RSI capability.
* **COD** = `peerforge-adverge-coding`: 10 dispatched modes incl. `swarm_reviewer`,
  `swarm_batch`, RSI/system (`adverge/modes/registry.py:24-35`); deterministic oracles
  (pytest, mutation testing, `adverge/verification/necessity.py`), counterfactual routing
  (`adverge/counterfactual/router.py`).
* **SUP** = `supervisor-prep`: 10 dispatched modes; RLM loop with adversarial draft review
  (`scripts/context_tools.py:503`), anonymous critique (`scripts/adverge_engine.py:226`),
  persona/STORM findings, eligibility hard-fail gates.
* **JOB** = `job-search`: 9 dispatched modes (no `swarm_verifier`); PIN-anonymized critique,
  Blind Fix protocol (`src/blind_fix.py`), STORM contradiction map (`src/adversarial.py`),
  dual-agent evaluate + re-critique + select by lowest penalty (`guidelines/ARCHITECTURE.md`
  §Phase 3/4-6).
* **STU** = `exam-prep/study-prep`: 9 dispatched modes (no `swarm_verifier`); an older
  Adverge-v3.0 engine with phase-isolation primitives (`adverge/isolation.py`), MCQ validator
  with distractor taxonomy and adversarial review (`scripts/mcq_validator.py`), quality scorer
  (`scripts/quality_scorer.py`), strict question isolation documented in the README.

### 5.1 Mechanism matrix

| # | Mechanism | RES | COD | SUP | JOB | STU |
|---|---|---|---|---|---|---|
| M1 | Blind first round / phase isolation before peer reading | ADAPT | ADAPT | ADAPT | ALREADY COVERED | ADAPT |
| M2 | Outside judge + bounded retry back to exploration | ADAPT | ADAPT | ADAPT | ALREADY COVERED | ADAPT |
| M3 | Counterfactual probe (flip one fact, predict, observe) | ADOPT | ALREADY COVERED | ADOPT | ADAPT | ADOPT |
| M4 | Choose/commit-and-prune (drop unselected options) | ALREADY COVERED | ALREADY COVERED | ADAPT | ALREADY COVERED | ALREADY COVERED |
| M5 | Team roles: construct / edge cases / step audit / alternate method | ADOPT | ADAPT | ADOPT | ADAPT | ADAPT |
| M6 | Reviewer roles: clarity / evidence / counterarguments + open tensions | ADOPT | ADAPT | ADOPT | ADAPT | ADAPT |
| M7 | Per-item isolation (map) for list-shaped work | REJECT | REJECT | ALREADY COVERED | ALREADY COVERED | ALREADY COVERED |
| M8 | Fixed-role pipeline (design → build → test) vs flat iteration | REJECT | ALREADY COVERED | REJECT | REJECT | REJECT |
| M9 | ≥1 SE re-evaluation gate for self-improvement / acceptance | ADOPT | ADAPT | REJECT | REJECT | REJECT |
| M10 | Independence telemetry: pairwise agreement + monoculture + critic-blind | ADAPT | ADAPT | ADAPT | ALREADY COVERED | ADAPT |
| M11 | EVS / counterfactual verbalized sampling for exploration | ADOPT | REJECT | REJECT | REJECT | REJECT |
| M12 | Matched direct-prompt baseline + output/prompt hashes | ADOPT (scripts) | ADAPT (scripts) | ADAPT (scripts) | ADAPT (scripts) | ADAPT (scripts) |
| M13 | Honest degradation disclosure ("shared context" note) | ALREADY COVERED | ALREADY COVERED | ADAPT | ADAPT | ADAPT |
| M14 | Workflow DSL / builder / catalogue / share links | REJECT | REJECT | REJECT | REJECT | REJECT |

### 5.2 Detail, with benefit / cost / bloat risk / our evidence

**M1 — Blind first round.**
*Asset:* team prompt rule ("Round 1 runs blind … from round 2 onward each sees peers' prior
notes"); builder wave isolation; study-prep's isolation table.
*Our state:* the shared engine isolates **generation** (every member generates from the task
only), but **round-1 critique immediately receives every peer draft**: `others = {h: texts[h]
for h in texts if h != member.harness}` and `critique_prompt(..., others, round_num=round_num)`
(`adverge/runner/engine.py:1481-1496`; `adverge/runner/prompts.py:209-251`). So round 1 is
generate-blind but **critique-coupled**. Study-prep has a v3.0 isolation module
(`adverge/isolation.py:1-18`: generation/critique/revision/cross-round barriers), but its wiring
is commented out in `adverge/modes/swarm_convergence.py:474-484`, and a grep for
`enforce_phase_isolation` over study-prep's modes and runner finds no live call site at all.
*Verdicts:* **RES ADAPT** — make CRITIQUE round 1 read only the critic's own draft (or delay
peer reading to round 2). One branch in `engine.py`, no new mode, no UI. Benefit: directly
targets opinion collapse; also makes the run's independence auditable. Cost: one engine branch
+ tests; slightly less useful round-1 critique. Bloat risk: low (behaviour of an existing
phase). **COD ADAPT** — its own critique path has the same coupling: `adverge/phases/workspace.py`
says "critique can read peers but writes only its own objections", and the critique prompt is
`adverge/phases/model_critique.py`; blind round 1 has the additional benefit of not letting one
patch bias all reviewers (implementation differs from RES: this is a per-stage workspace/
permission discipline, not the RES phase-plan engine). **SUP ADAPT** — its adversarial review already anonymizes
the draft (`scripts/context_tools.py:503-528`) but the reviewer still sees prior objections in
the same session; keep the first review blind to earlier objections. **JOB ALREADY COVERED** —
Blind Fix strips the *fix* from objections before revision specifically so the writer cannot
copy (`src/blind_fix.py:1-12`), and PIN anonymizes authorship (`src/adversarial.py:1829-1841`).
**STU ADAPT** — wire the existing isolation module (or delete it as debt); see M1 evidence.

**M2 — Outside judge + bounded retry.**
*Asset:* check step with `criterion`, `evaluators`, `retry{targetStepId, maxRetries,
onExhausted}`, verdict ACCEPT/REJECT, feedback = verdict + ruled-out approaches + objections,
retry target = exploration step (rendered rule quoted in §2.3).
*Our state:* convergence has `max_rounds` and revise-when-objections, not an accept/reject gate
that re-explores; the run-wide acceptance is a membership policy
(`adverge/membership/policy.py:50,235-274`: `converged` only if `run_class == adversarial`,
else `verification_only_pass`). `swarm_verifier` selects among candidates after a deterministic
screen rather than looping (`engine.py:1693-1710`).
*Verdicts:* **RES ADAPT** — add a bounded retry to the *verifier* mode: if the deterministic
gate rejects all candidates, re-generate once with the gate's objections and the ruled-out
approaches (i.e. reuse the existing round machinery with an explicit retry counter). Keep it
internal; do not add a mode. Benefit: closes the "gate fails and we stop" gap that ASRI's
prover treats as the main driver. Cost: one extra round in the worst case; needs a hard
`maxRetries=1` and `onExhausted` text. Bloat risk: medium — must not become a second
orchestration path. **COD ADAPT** — deterministic oracles already are the judge; the missing
piece is "re-explore", not "re-revise". **SUP ADAPT** — its review loop caps at 2
(`context_tools.py:503-512`); add an explicit exhausted-report path instead of a silent stop.
**JOB ALREADY COVERED** — its evaluation pipeline already does critique → blind-fix →
re-critique → select, with hard-fail gates. **STU ADAPT** — the quality gate exists
(`scripts/quality_scorer.py`, `scripts/mcq_validator.py`) but rejection handling is a filter,
not a bounded retry with objections; one retry + explicit exhausted output would close it.

**M3 — Counterfactual probe.**
*Asset:* commit-then-flip-one-fact-then-observe; default procedure text (§3.6); counterfactual
check criterion; recorded catch.
*Our state:* RES has **no** counterfactual check in `adverge/` code (the only repo hits are the
vendored spec documents and an unrelated "magero blind/observe/informed" retrieval experiment).
COD has deterministic
counterfactual machinery: necessity by counterfactual removal of patch units
(`adverge/verification/necessity.py:1-30`) and a counterfactual router
(`adverge/counterfactual/router.py`), plus counterfactual_break in research discovery.
SUP and JOB only have the concept in copied engine specs, not wired. STU has none in code.
*Verdicts:* **RES ADOPT** — add a `counterfactual` strategy to the existing VERIFY/review path:
the reviewer must (1) name the decisive claim, (2) flip exactly one fact, (3) predict the
outcome *before* looking, (4) look up only the discriminating source/observation, (5) reject on
contradiction. Prompt-only + one structured field in the report; no new mode. Benefit: catches
confidently-unsupported claims; complements the retrieval gate. Cost: a few extra calls when
enabled; must define "look up" for non-database domains. Bloat risk: low if it stays a check
strategy value, not a UI toggle. **COD ALREADY COVERED** for code (necessity/mutation); do not
duplicate. **SUP ADOPT** — high value exactly at its hard constraints: "would this supervisor
still pass if the funding line disappeared / if the deadline moved?"; add as a review recipe,
not a mode. **JOB ADAPT** — STORM contradiction map already answers "where do perspectives
disagree"; extend the existing critique with a one-fact counterfactual check on the binding
constraints (visa/funding/remote/salary). **STU ADOPT** — MCQ uniqueness check: flip one option
or one givens value and require the keyed answer to remain uniquely derivable; if the distractor
becomes also-correct, reject the item. Likely partially covered by `scripts/mcq_validator.py`
(distractor taxonomy + adversarial review) — verify before writing code.

**M4 — Choose/commit-and-prune.**
*Asset:* "sole authority … drop all unselected options so downstream steps are not anchored".
*Our state:* RES `swarm_verifier` selects a winner among gate-surviving candidates
(`engine.py:1693-1710`, selection recorded, unselected drafts stay on disk but are not
forwarded) — covered for selection; not an explicit "drop unselected from the next prompt".
JOB selects the best evaluation by lowest penalty; STU selects questions; COD selects.
*Verdicts:* RES/COD/JOB/STU **ALREADY COVERED** (verify only that no prompt forwards the
unselected set; benefit = no anchoring, cost = a one-time audit, bloat risk = none).
**SUP ADAPT** — its RLM "final_report" path should forward only the selected draft, not the
whole option space; small prompt-hygiene fix (benefit: removes anchoring; cost: minutes; bloat
risk: none).

**M5 — Team role quartet.** *Asset:* the four prover roles (§3.2).
*Our state:* RES `PhasePlan.roles` exists, but convergence is configured with just
`roles=("generator",)`; there is no built-in specialist role set or reviewer-role prompt.
*Verdicts:* **RES ADOPT** — ship the quartet as a *role preset* for the team-style phase
(and as reviewer roles), used when the operator supplies no roles. Benefit: cheap, proven
wording, raises critique coverage. Cost: a constant + one wiring point. Bloat risk: low.
**COD ADAPT** — swap "proof/edge/audit/alternate" to code equivalents (correctness / edge
cases / regression audit / alternate implementation), especially for `swarm_reviewer`.
**SUP ADOPT** — roles for SOP/statement review (argument / evidence / counterargument /
fit-to-supervisor). **JOB ADAPT** — cover-letter/evaluation review roles. **STU ADAPT** —
explanation-quality review roles.

**M6 — Reviewer roles + open tensions.** *Asset:* §3.3, including the exact output structure
(Blocking issues / Concrete recommendations / Open tensions) and the recorded example.
*Our state:* RES revise prompts take objections; the report module already "publishes gaps
instead of hiding them" (`adverge/retrieval/report.py:17,329-356`) — partial coverage for
research reports, not for adversarial reviews. JOB has a contradiction map. SUP has a
strategic ledger of objections.
*Verdicts:* **RES ADOPT** — final answer/report template gains an explicit "Open tensions"
section populated from *unresolved* objections (never average them away). Prompt/report change
only. Benefit: honest uncertainty, matches our evidence-first brand. Cost: template + one
aggregation rule. Bloat risk: low. **SUP ADOPT** — same for the final supervisor report.
**JOB ADAPT** — contradiction map already does it; keep. **COD ADAPT** — unresolved review
objections should be listed in the final report rather than silently dropped. **STU ADAPT** —
quality issues list already exists; ensure unresolved ones are surfaced.

**M7 — Per-item isolation.** *Asset:* `map` step. *Our state:* SUP/JOB/STU already process
lists per item (opportunities, jobs, questions) without cross-item visibility; RES/COD are
single-artifact products. *Verdicts:* SUP/JOB/STU **ALREADY COVERED** (benefit: prevents
cross-item anchoring; cost: an audit of shared-context fields only; bloat risk: none).
RES/COD **REJECT** — no list-shaped primary task; adding a map phase would be a mode that has
nothing to map.

**M8 — Fixed-role design/build/test pipeline.** *Asset:* repair-pipeline vs repair-flat.
*Our state:* COD `swarm_relay` already has fixed roles generator/tester/fixer
(`adverge/modes/swarm_relay.py:1-3`; `adverge/agent_plan.py:39`); deterministic oracles.
*Verdicts:* **COD ALREADY COVERED**. RES/SUP/JOB/STU **REJECT** — it is a code-repair
specialization; adding it elsewhere is mode bloat with no measured benefit. (The *idea*
"specialize reviewers by stage" is already captured by M5/M6.)

**M9 — ≥1 SE re-evaluation gate.** *Asset:* the 150-edit finding + the measurement definition
(§4.3). *Our state:* RES RSI accepts on a **single** score delta: `score > best + accept_at`,
`DEFAULT_ACCEPT_AT = 0.02` (`adverge/orchestration/rsi.py:29-30,209`); no repeated trial, no SE.
*Verdicts:* **RES ADOPT** — when RSI proposes an accepted improvement, re-run the trial
(repeat measurement, same seed policy) and require the mean advantage to exceed **one standard
error** of the repeated measurement before the change is retained; otherwise label it
`noisy` and keep the parent. This is exactly the ASRI rule (their definition: "advantage of at
least one standard error"), applied to our own self-optimization. Benefit: prevents winner's
curse in the one place we automate acceptance. Cost: 2–N extra trials per accepted change;
a small stats helper. Bloat risk: low if it stays in the RSI runner. **COD ADAPT** — same rule
for any harness/meta-optimization capability (its `swarm_rsi`/system capability). **SUP/JOB/STU
REJECT** (no self-optimization loop; do not build one).

**M10 — Independence telemetry.** *Asset:* monoculture / duplicate-draft / critic-blind checks
(our code) + ASRI's pairwise-agreement measure.
*Our state:* RES already has strong integrity checks: `monoculture` when distinct model
families < floor; `single_route`; `unverified_critic`; `duplicate_draft`; `critic_blind`
(a critic that says NO_OBJECTIONS to a planted contradiction); `verifier_blind`
(`adverge/integrity/harness_trust.py:1645,1703,1704-1715,1952-1970`). JOB has canaries
(`job-search/adverge/integrity/canary.py:9`). What is missing everywhere is the *outcome*
measure: **pairwise agreement of final answers/candidates**, the ASRI dependent variable.
*Verdicts:* **RES ADAPT** — compute, from the drafts/answers already on disk, (a) fraction of
candidate pairs that are identical/equivalent and (b) fraction that agree on the extracted
answer, per run and per phase; expose in the Observatory/run record as a number, no new
button. The roster file declares one provider key (DeepSeek) across all six harnesses, which is
exactly the "same model family" case the monoculture check exists to flag — that is the correct
behaviour, and the telemetry makes the trade-off visible rather than hiding it. **COD ADAPT** — pairwise
similarity of patches/answers. **SUP ADAPT** — agreement of drafts, which is currently
implicit in the ledger. **JOB ALREADY COVERED** for contradiction/anonymity; ADAPT to add
agreement counts if cheap. **STU ADAPT** — agreement of generated items/answers.

**M11 — EVS/CFVS.** *Asset:* §3.7. *Our state:* no verbalized-sampling code anywhere in RES
(grep: none). *Verdicts:* **RES ADOPT** — use EVS as an optional pre-GENERATE prompt for the
explore/verifier path: generate counterfactuals + approaches with probabilities, then sample a
low-probability approach for the next candidate. Prompt-only, one config key, off by default.
Benefit: directly attacks "idea basin" collapse; it is the mechanism behind ASRI's 35→78
prover claim. Cost: one extra model call per exploration turn; requires JSON parsing and a
sampler. Bloat risk: medium — keep it behind an experiment flag until measured. **COD REJECT**
(code tasks have executable feedback; low expected value). SUP/JOB/STU **REJECT** (would be
noise in list-shaped pipelines).

**M12 — Matched baseline + hashes.** *Asset:* `exampleRun.singlePrompt`, `matchedComparison()`
(same model required), `recordings.json` SHA-256 discipline, stdlib rebuild scripts.
*Our state:* RES records runs/costs/ledgers and retrieval artefacts, but this read found no
matched single-prompt baseline runner; per-invocation prompts are recorded, but a
prompt/output SHA-256 *pair for a matched comparison* is not part of the run record as far as
this read established (verify in `adverge/runner/invocation.py` before building). *Verdicts:* all
five **ADOPT (scripts/experiment harness only)** — for any A/B we run, add a direct-prompt
baseline on the same model/input and store SHA-256 of prompt and output. Benefit: makes our
claims defensible; ASRI's own comparison is only credible because of this. Cost: doubles cost
of a comparison experiment; ~50 lines. Bloat risk: none if it lives under `tasks/` or test
harnesses, not in product UI. (Exception: RES ADOPT as an internal experiment command.)

**M13 — Honest degradation disclosure.** *Asset:* the single-chat disclosure rule.
*Our state:* RES/COD already carry harness-trust/fidelity and "who actually ran" records
(`adverge/integrity/harness_trust.py`; invocation scopes); the user-facing docs are careful
about declared-vs-built. *Verdicts:* RES/COD **ALREADY COVERED** (benefit: trust; cost: none new).
SUP/JOB/STU **ADAPT** — ensure any fallback (single provider, degraded mode, cached answer) is
stated in the run record *and* the report header, in one line (benefit: honest reporting, which
is the brand; cost: one template line; bloat risk: none).

**M14 — Workflow DSL/builder.** *Asset:* schema, catalogue, share links, diagrams, Studio.
*Verdicts:* **REJECT for all five.** We already have mode plans, a CLI, and a console; a
user-authored graph builder is a new product surface with high carry cost and no evidence it
improves outcomes for our users. What we take from the builder is the *runtime semantics*
(M1/M2/M4) and the *rendered contract style* (allowed inputs, output labels, verdict/retry
rules), not the DSL or the UI. Benefit forgone: user-composable workflows. Cost avoided: a
second execution model, a visual editor, catalogue/share plumbing, and the docs to keep them
honest. Bloat risk if adopted: high.

### 5.3 Per-product action shortlist (ordered, anti-bloat)

**RES — peerforge-adverge-research (highest-value target; 4 changes, all internal):**
1. **M1** Blind round-1 critique (one branch in `engine.py`). *(biggest behavioural gain for the
   least code)*
2. **M3** Counterfactual verify strategy (prompt + report field).
3. **M9** SE re-evaluation gate in the RSI runner.
4. **M10** Pairwise-agreement telemetry in the run record; **M6** "Open tensions" in the final
   report. *(M11 EVS behind an experiment flag; M12 as an experiment script)*

**COD — peerforge-adverge-coding (2 changes):**
1. **M1** blind round-1 critique (shared engine; also fixes reviewer anchoring).
2. **M10** pairwise patch/answer similarity + **M12** matched baseline for eval experiments.
   *(M2 re-explore is already partially served by deterministic oracles; M5/M6 are prompt-level
   role presets.)*

**SUP — supervisor-prep (3 changes, all prompt/report level):**
1. **M3** eligibility counterfactuals on funding/visa/deadline claims.
2. **M6** Open tensions section from the objection ledger; **M5** review role roles.
3. **M2** explicit exhausted-report path for the 2-review cap; **M13** degradation line.

**JOB — job-search (2 changes; it is the best-covered product):**
1. **M3** one-fact counterfactual on binding constraints, reusing the existing critique.
2. **M6/M10** ensure unresolved tensions + agreement counts surface in the report; **M13**
   degradation line. *(M1/M2/M4 already covered by Blind Fix / PIN / dual-agent eval.)*

**STU — exam-prep/study-prep (3 changes):**
1. **M3** MCQ counterfactual-uniqueness check (extend `mcq_validator`).
2. **M1** wire or delete the dead isolation module; if wiring is not worth it, delete it.
3. **M2** one bounded retry with objections at the quality gate; **M6/M10** surface unresolved
   issues and agreement.

### 5.4 Rejected outright (and why)

| Rejected | Why |
|---|---|
| Workflow builder / DSL / catalogue / share links | New product surface; we have fixed mode plans; no evidence it improves outcomes for our users |
| Adopting the 7-step schema as our internal plan format | Our `PhasePlan` already expresses what we run; a second execution model is maintenance debt (`ir-spec` is roadmap, not runtime) |
| New user-selectable modes to expose blind round / counterfactual / EVS | Anti-FOMO: these belong to existing phases as defaults/flags, not buttons |
| Per-item map modes for RES/COD | No list-shaped primary task |
| Design–build–test pipeline outside COD | Code-repair specialization; mode bloat |
| A self-optimization loop for SUP/JOB/STU | No use case; superstitious-learning finding argues for *more* evidential rigor, not more automation |
| Copying ASRI's recorded example outputs as gold data | n=1, one model, not human-verified; use as illustrations only |

---

## 6. Explicit limits of this extract

1. **Not every file was read.** The results repo has 18,727 blobs, including ~2 GB of prover
   logs and 253 MB of contingency transcripts. Raw `jsonl` transcripts were inspected through
   headers, columns, the `results/` tables and the code's own readers, not line-by-line. The
   systems repo's example-run files for `checkout-receipts` and the full `create-an-image`
   transcript were not read line-by-line (their `system.json` and `recordings.json` entries
   were). The builder's `components.ts` was read at the block-registry level, not all 1,515
   lines; `compile.ts` lines 520–629 were not read.
2. **The superstitious-learning numbers cannot be verified from the repo.** The folder is an
   empty placeholder; all 150/43/22%/71%/7%/≥1 SE figures are from the blog. The blog does not
   state how the standard error is computed, so that measurement is **not reproducible from
   public artefacts** — only the criterion is.
3. **The 40-edit checkout result is blog-only.** The two systems workflows operationalize the
   design, but the 40-edit dataset is not in any repo read here.
4. **The preliminary story (20 prompts) and repair (2 microapps) results are blog-only**, with
   their data in an external `ams-blog` repository referenced by `systems/recordings.json`, not
   in `agent-management-science-results`.
5. **The blog's 35% vs the repo's tables do not line up cleanly.** The 35% is most consistent
   with the lone-agent "solved by any run" column (8/23 = 34.8%), but the blog calls it "a swarm
   of independent agents". The repo prints no 35% row. Do not cite the mapping as fact.
6. **These are demonstrations, not controlled experiments.** Groupthink: one seed, one run, no
   equal-turn control. Contingency: one run per cell, asymmetric scoring rule. Prover: model
   judge, small n, non-human-checked proofs. Preliminary validations: tiny n. Treat every number
   as a directional result with the authors' stated caveats.
7. **"Blind first round" is prompt-contract, not sandbox enforcement.** The shipped builder
   compiles instructions into a README; whether a host model honours them is unverified. The
   `ir-spec` wave-isolation language is roadmap, not shipped runtime.
8. **Our-product verification depth varies.** RES and COD were verified by reading code
   (file:line above). SUP/JOB/STU were verified by targeted grep plus the named files; their
   full engines were not re-read end-to-end. Each "ALREADY COVERED" row names the evidence, so a
   reviewer can re-check.
9. **Snapshot.** Files were fetched at the HEAD commits in §1 on 2026-12-04; the repos may change.
   The blog date is 2026-12-01; `systems` was updated 2026-12-02 and its revisions in
   `index.json` (e.g. prover `b0cfd6663661`) differ from some `recordings.json` entries.
10. **Licensing/quoting.** `agent-management-science-results` is MIT (Copyright 2026 Barrett
    Lattimer); the systems repo has no licence file in the tree at HEAD; the blog is a citable
    web publication. Quotations above are short and attributed; do not copy long passages or
    asset files into our repo without checking the licence.

---

## Appendix A — exact file paths read (for re-verification)

**systems** (`raw.githubusercontent.com/agent-sciences/systems/HEAD/`):
`README.md`, `index.json`, `recordings.json`; for each of `prover`, `write-a-story`,
`prepare-meeting-minutes`, `create-an-image`, `review-a-draft`, `pitches-private-notes`,
`pitches-shared-feedback`, `repair-flat`, `repair-pipeline`, `checkout-receipts`,
`checkout-counterfactual`: `<dir>/system.json`, `<dir>/README.md`.
`example-run.md` read for: `prover`, `write-a-story` (head), `prepare-meeting-minutes`,
`review-a-draft` (head 120 of 192 lines), `pitches-private-notes`, `pitches-shared-feedback`,
`repair-flat` (head), `repair-pipeline` (head), `checkout-counterfactual`, `create-an-image`
(head 45 of 70 lines).

**agent-management-science-results:**
`README.md`, `_template/README.md`, `groupthink/README.md`,
`groupthink/results/{pairs.csv,change.csv}`, `contingency-theory/README.md`,
`contingency-theory/results/{tables.md,scores.csv,runs.csv}`,
`prover/README.md`, `prover/results/{tables.md,runs.json,runs.csv,full_system.csv}`,
`prover/evs.md`, `superstitious-learning/README.md`;
grep/section-level: `groupthink/code/math_swarm_explore/mathswarm/{metrics.py,grading.py,experiment.py}`,
`groupthink/code/math_swarm_explore/experiments/apex_shortlist/{experiment.py,reproduce.sh}`,
`prover/{grading.py,verifier.py,evs.py,benchmark.py}`,
`prover/results/make_tables.py`, `contingency-theory/results/make_tables.py`.

**builder:**
`README.md`, `docs/architecture.md`, `docs/ir-spec.md` (§2–§4),
`src/core/schema.ts`, `src/core/compile.ts` (1–519), `src/core/components.ts` (block registry,
retry-target helper), `src/core/flow.ts` (retry edges, grep).

**blog:** `https://agent-sciences.org/blog/ams/` full text (2026-12-01).

## Appendix B — figures and where they live

| Figure | Value | Source |
|---|---|---|
| Groupthink same-wrong share | 11.3% (79/700) → 32.9% (230/700) | `groupthink/README.md`; `results/pairs.csv` |
| Groupthink both-right share | 28.4% (199/700) → 43.7% (306/700) | same |
| Groupthink 1-in-4 arm | 25.3% (177/700) same-wrong; 32.4% (227/700) both-right | same |
| Groupthink paired rise | +21.6 points [9.3, 34.9] (always); +14.0 [5.6, 23.9] (1-in-4) | `results/change.csv` |
| Contingency mean score | 0.405 (1×10) vs 0.367 (2×5) | `contingency-theory/results/tables.md` |
| Contingency task wins | 14 / 4 / 0 of 18 | same |
| Contingency largest leads | +13.1 (ttdl); −6.5 (gitleaks) | same |
| Superstitious learning | 150 edits / 43 runs; 22% (33/150) ≥1 SE; 71% noisy; 7% worse | **blog only** |
| Counterfactual checkout | 52.5% (21/40) → 27.5% (11/40) undetected wrong proposals | **blog only** |
| Prover full system | 8/9 and 10/14 solved; median $12.28 / $27.13 | `prover/results/tables.md` |
| Prover one team of four | 5/9 and 8/14; median $2.91 / $10.36 | same |
| Prover lone agent | 3/9 first run, 4/9 any run; 1/14 first, 4/14 any; median $0.56 / $0.47 | same |
| Prover blog framing | 35% → 78% (coupled prover 57%) | blog; see limit 5 |
| Story preliminary | 2.80 → 2.45 distinct plots (−12.5%); quality 4.25 → 4.46 (+5%) | **blog only** |
| Repair preliminary | flat 100% normal / 0% edge; pipeline 67% / 67% | **blog only** |

## Appendix C — minimal experiments we could run to reproduce the measurements

These are proposed designs (not results). Each is small enough to be an internal experiment,
not a product feature.

1. **Blind-first-round A/B (RES or COD).** Same task set, same roster, same seeds; arm A =
   current convergence, arm B = round-1 critique sees only own draft. Measure: pairwise
   candidate agreement, verifier win rate, gate pass rate, cost. Unit = task; report per-task
   paired differences and a bootstrap interval. (Directly reproduces the groupthink design,
   adapted: "peer reading in round 1" is the treatment.)
2. **Counterfactual check A/B (RES/SUP/STU).** Same generated reports/items; arm A = criteria
   check, arm B = criteria + "flip one decisive fact, predict, look up only that source".
   Measure: fraction of *undetected wrong claims* (claim contradicted by a held-out source but
   accepted), mirroring ASRI's "undetected wrong proposals" definition. Denominator = all
   claims judged wrong by a held-out verifier.
3. **SE re-evaluation of RSI (RES).** For every candidate our RSI would accept, run the trial
   n≥3 times; record first-score delta, re-evaluated mean delta, SE of the delta; report share
   that keep ≥1 SE, within 1 SE, worse. This is a direct application of the ASRI measurement
   definition and needs no new product surface.
4. **Matched baseline (all).** For any workflow comparison, add a single-prompt run on the same
   model/input; store SHA-256 of prompt and output; require the model strings to match before
   reporting a comparison (`matchedComparison` rule).

---

*End of extract.*
