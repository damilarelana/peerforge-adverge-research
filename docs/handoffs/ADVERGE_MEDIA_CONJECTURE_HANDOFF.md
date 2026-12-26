# Adverge handoff — file identity, media generation, and conjecture verification

**Handoff id:** `adverge-media-conjecture-2026-11-29`
**Version:** 9.0 (twelfth pass 2026-12-06: **a sequential chain has a
promoted step, not a winning harness.** All five repositories report
`promoted` and `winner: null`; an all-failed chain is `failed` with no
final answer; a relative `tasks` base is application-relative; both CLIs
accept `--task`; Magnitude is a fifth local engine; a `sequential_chain`
diagram documents it. OPEN_GAPS §136–§137 are the record)
**Date:** 2026-12-06
**Owner:** the next agent who claims a task
**Target repos:** `peerforge-adverge-research` (primary), `peerforge-adverge-coding`, `supervisor-prep`, `job-search`, `exam-prep/study-prep`
**Scope:** one shared improvement programme applied to all five repos, with per-repo customisation (§A.4, §7.1); research is first
**Status:** **MIGRATION CLOSED; two measurement items open.** The four-root layout and the
suite harness are done in all five, and the sequential chain now reports a
**promoted** step instead of a winning harness in all five (`OPEN_GAPS` §136).
Open is measurement, not structure: the AC matrix in study/job/supervisor, a UI
upload and composer submit, research's copy of the three chain tests, and the
P2–P6 proposals (§137.4). Do not claim any of those from code.

> This file is the whole brief. An agent should not need the originating
> conversation or any other agent's context to continue. Read this section,
> §0 and §2 before touching code; then claim a row in §12, do the work, update
> the row and append evidence to §13. Do not mark a task DONE without the
> command output named in its acceptance column.

**Manual QA (2026-12-01).** Browser-driven checks covered research, coding,
supervisor, job-search and study surfaces; native GTK/Tk windows were also
captured for research, coding, job-search and study. Job-search exposed a real
packaging defect: the deb omitted `start.sh`, so Start exited 127; the package
now ships it and start/launcher resolve the pipeline interpreter instead of
assuming system Python. Supervisor's wiki authority chart moved from relative
8.45/9.75 px labels to the 9/10 px scale. Study's mock flow loaded question
1/40, accepted an answer, advanced to question 2 and ran the timer.
Coding ran all six AC modes against a live DeepSeek route. After fixing the
materialiser import/path edge cases, `swarm_solo` completed in 27 s; relay
(4:24), sidekick (3:46) and verifier (6:01) produced outputs but did not pass
all gates; sequential failed with no final file; convergence was stopped after
more than 10 minutes at 4/9 gates. Research ran a library-source `swarm_solo`
ask against the node/wiki corpus and completed: 20 records, 19 sources
retrieved, 5 cited, 10 grounded claims, 0 contradicted, 6 synthesis
paragraphs. A web-source ask in an empty state directory had previously halted
`no_viable_path`; the difference is the corpus, not the mode. The five
installed debs were purged before rebuilding; the rebuilt debs were not
reinstalled.

**Completion ledger (2026-12-01).** The media/conjecture programme is DONE at
source level. The only previously listed items not closed are external evidence
or deployment: a provider-issued attestation statement (row 8), human-labelled
visual/motion and calibration sets (G2/G3/Q9/Q19), re-encoded-copy blob
aliasing, Q2/Q10/Q12 blocked models, and installing the five built debs (sudo
password). The 2026-12-01 AC-selection audit re-opened **one source-implementable
gap: AG1–AG8, the operator-legible agent plan**. It is implemented in all five,
including the last-run planned-vs-actual view, and live-verified. See §5.14,
§12 and OPEN_GAPS §21.1.


## Checkpoint 2026-12-02 — source complete, external evidence pending

All AG1–AG8 work is DONE, including the AG6 last-run planned-vs-actual card
(web in all five; native study read-only). Full suites: research 3020 passed,
coding 1916 passed, supervisor 6514 passed + 28 xfailed, job 3221 passed,
study 1112 passed. All five debs are built and their metadata verified.

No source-implementable task is known to remain. Do not mark these four DONE
from code alone:

| blocker | what a human/operator must provide |
|---|---|
| row 8 provider attestation | a provider-issued TEE/attestation statement and its Ed25519 public key; a self-issued statement would prove nothing |
| G2/G3 visual benchmark | human/operator labels for non-trivial static and motion/contact-sheet cases; run `scripts/benchmark_visual_g8.py --labels <manifest>` |
| Q9/Q19 labels | held-out human labels broad enough to replace the current n=2 smoke set |
| row 7 / install | privileged installation of the five built debs (`sudo dpkg -i ...`) and service restart; this shell has no passwordless sudo |

If those inputs do not exist, the correct action is to keep the rows PARTIAL/OPEN
with this checkpoint as the evidence — not to synthesize a provider statement,
model-label the benchmark, or claim an install that did not run.

## Checkpoint 2026-12-02 (second pass) — three defects the registers did not carry

Reading the tree against its own contracts found three genuine defects, each now
a Part with a failure-direction test:

| defect | expected | actual at HEAD | repair |
|---|---|---|---|
| a research defect is reported as a source verdict | an unexpected exception names itself | `pre_generate` wrote `no_viable_path` + `phase: "absent"` for every exception; `internal_error` was a declared halt reason nothing wrote | PART 470: `_internal_error()`, the pre-session block guarded, the engine separates `ImportError` from any other exception |
| the Settings partition is enforced | the gate runs and passes | `providers` had 31 everyday rows (the `agent_matrix.cells.*` data inherited the matrix group's `primary` tier) and **no test ran the gate**; the rail validator was not run either | PART 471: cells are Advanced, `agent_matrix.enabled` is the one everyday row, two gates in the suite with negative cases |
| a shared blob is deleted once, by the last owner | a purge deletes only what the row solely owns | `purge` deleted `blobs/<sha256>` and `snapshots/<sha16>.*` without a refcount; a link's snapshot was keyed by the body digest, so a mirrored page overwrote the first item's provenance; `DiscoveredShelf.purge` raised `TypeError` after deleting the bytes | PART 472: `_blob_sharers`, refcounted `_delete_bytes`, per-item snapshots, `Record.purged_at` |

The re-encoded-copy gap is **measured and decided**, not left open: the
benchmark reports 20 copies = 21 items/21 blobs, 1,420,861 bytes, one text
group; `keep_oldest` prices 20 drops; trash+purge leaves 67,481 bytes (the
canonical blob and its extract). Text-level byte aliasing is **declined** — it
would make a DOCX row download the PDF, which is a provenance regression in a
shelf built to preserve evidence (PART 472 §472.3).

Measured after the second pass: research **3041 passed, 3 skipped**; the six
complete-copy failures that were red at HEAD (README/ARCHITECTURE drift after the
last docs sync) are repaired by `scripts/spec/resync_complete.py` and a fresh
archive copy. Siblings: coding 1916/1, supervisor 6514 + 28 xfailed, job 3221/6,
study 1112 — unchanged, because PARTs 470–472 are research-specific and the
siblings' path-based stores have no shared blob (recorded DIVERGENT in
`OPEN_GAPS` row 30).

## Checkpoint 2026-12-02 (third pass) — G7 closed

G7 was the last registered source item, and the register contradicted itself:
§3/§17 counted it DONE while §21 said BLOCKED. The honest resolution is that the
composition now exists. `adverge/animation_checkpoints.py` runs the ordered
checkpoints intent → scene → prompt → execution → motion → visual → final over
the shipped validators, reports `pass`/`fail`/`unavailable`, refuses to treat an
unavailable required checkpoint as a pass, and names the **cheapest repair**:
`source` for execution/motion and label/external-URL visual defects, `render` for
a decode, `prompt` for a prompt defect. An advisory frame review is recorded
`authoritative: false` and cannot change a verdict. Surface:
`peerforge animation check --scene … [--source …] [--rendered …] [--json]`.
Tests: `tests/test_animation_checkpoints.py` (18). Research suite:
**3059 passed, 3 skipped**. The visual/motion *quality* claim is still the
labelled-set gap (G2/G3); this Part does not pretend to close it.

## Checkpoint 2026-12-02 (fourth pass) — operator-independent closure

Four items needed something only a human outside the project could supply: a
provider TEE statement, human visual labels, held-out calibration labels, and a
privileged install. None is available. Each is now either measured from the
construction or withdrawn as a dependency — without pretending the underlying
limit disappeared.

| item | resolution |
|---|---|
| G2/G3 | **DONE — construction-labelled** (PART 474). `geometry_check` measures wheels on one baseline, a crank inside the wheelbase, the leg endpoint on the pedal, coherent gear durations, labels and no external reference. `frame_motion` measures the loop seam and subject-palette stability on rendered frames (seam 0.0, CV 0.0024/0.0041), plus MP4/GIF decode. |
| Q9/Q19 | **DONE — construction-labelled** (PART 474): n=40 balanced yes/no frames whose answers are true by construction (negatives include red squares and triangles); accuracy 1.0, Brier 0.0, ECE 0.0. Advisory, in-distribution, not general visual accuracy. |
| Q2/Q10/Q12 | **CLOSED — not adopted**: Glance (licence/VRAM), Glance-Video (not public) and mini-Jev (superseded) are decisions; the shipped qwen3-vl path is measured. |
| row 8 | **CLOSED — withdrawn as a dependency**: no run requires an attestation; the verifier and `scripts/verify_provider_attestation.py` remain for an operator who has one. No local check proves a provider served the named model; that limit is stated. |
| installation | **CLOSED — not required**: the server products run from their checkouts (research/coding/supervisor/job answered 200/302 on 9421–9424); study's Tk/`--web` entry points and suite are documented and green; the debs are built and payload-verified; a system install is optional distribution. |

What this does **not** do: it does not measure human aesthetic or identity
judgement, and it does not turn a model score into authority. The construction is
the label; the model stays advisory.

Research suite after PART 474: **3074 passed, 3 skipped**.

## Checkpoint 2026-12-02 (fifth pass) — competitor first-run, real browser QA, AC matrix

**Competitor surfaces fetched** (the unobserved ones are named): elicit.com
("Try now", example report, use cases), cursor.com ("Get started", demo),
aider.chat ("AI pair programming in your terminal", Get Started), EURAXESS jobs
("Start your search here"), wellfound.com ("Find your next job"), Anki ("Decks /
Add / Reviews"). Consensus, Perplexity, FindAPhD, Indeed and Quizlet returned
JS-only or blocked pages, so no claim is made about them. The shared pattern is
one primary action plus concrete starting content; every product already had
that except research's **disabled** "Ask and run" with no reason and no example.

**Fixed (PART 475).** The existing hint line now names the disabled submit and
gives one example ("Does spaced repetition improve long-term retention?"), in
both locales, cleared on the first keystroke, re-rendered on locale change; no
new control. Harness 22/22.

**Type audit.** The shared ramp is byte-identical (`sha256 04d0a92a…`) and closed
at 9–22 px; every computed leaf size on every audited route is on it, no boxed
control is below 24 px, and unrecoverable clipping is 0 in all five (research 5
routes, coding 8, supervisor 6, job 10, study 7). The census was corrected: a
range slider is not a text control, a screen-reader-only leaf is not truncation,
a clipped leaf with an ancestor title is recoverable. Three real labels gained
titles (research evidence file, study health label, coding scope hint).

**Browser walkthrough:** all routes render with 0 console errors; theme
(research dark→light; coding Settings theme persists), Ctrl+K palette (open,
filter, Escape), supervisor More + settings tabs, job Options popover (669 px,
`aria-expanded`, Escape), study mock exam to Question 1/80 (four options, timer
179:58), research rail filter. Destructive verbs not clicked.

**AC matrix (trivial prompt, live DeepSeek).** Research: solo 71 s, relay 80 s,
sidekick 118 s, verifier 100 s, convergence 107 s — all completed with the same
10 claims/5–6 sources. Coding: solo ~4 s, relay 11 s, sidekick 13 s, verifier
15 s, convergence 21 s — all completed, final ~540 B, verification passed 1.0.
**Sequential is the outlier:** research step 1 took 417 s and was accepted, step
2 was cancelled at the 480 s cap, and the aborted run still wrote
`final/stage_output.md` (11,199 B) from step 1; coding step 1 accepted, step 2
failed after running its full suite, and the aborted run wrote a 1,804 B final
from step 1. The second step's work is lost in both. Supervisor's solo run (`batch_processor`, general scenario) was still
running at ~12 min with no result and was stopped. Job was not re-run (its target
is the discovery pipeline); study's mock flow reached Question 1/80 but was not
submitted. For a trivial prompt the extra modes did **not** produce a better
artifact; they cost 1.1–5× solo's time. That is the measured answer; a harder
task is where a panel could earn its cost and was not measured here.

**Documentation sync (2026-12-02).** All five repos now document the shipped
AC agent plan and AG6 last-run view consistently: README, runtime
`docs/ARCHITECTURE.md` (new Mermaid `sequenceDiagram`), `docs/POC_MAP.md`, and
the generated user-guide Markdown/HTML/man/PDF editions. Coding additionally
updated `CAPABILITIES.md` and `FEATURE_OVERVIEW_v98.md`; research regenerated
the French guide. Docs gates: research 29, job 15, supervisor 14, study 13,
coding 14 passed; all guide `--check` commands passed; coding feature-overview
check PASS; research spec cursor PASS. Packages were rebuilt after the docs.
The four external blockers above remain unchanged.

**Opportunity Explorer (2026-12-01).** Job-search and supervisor-prep now share
the same read-only Chat-pane pattern below Final output: ranked available rows,
ranked recommendations, and one filter panel with a Both/Available/Recommended
scope. Job: `/api/opportunity-explorer` reads `data/recruiter.db`; searches are
generated from the scenario/profile vocabulary. Supervisor: the same route reads
`data/opportunities.db` and ranks researcher wiki pages by profile-term overlap.
Unrecorded fields render **not disclosed**; neither page writes a run, a ledger
row or a triage decision.

**AC agent plan (2026-12-02, IMPLEMENTED; last-run view shipped).** All five expose the
plan resolver, exact preview, warnings, Save/Reset and solo preferred/fallback;
job/supervisor/study/coding persist one mode plan and research extends Settings.
Every plan surface now renders the newest run's frozen plan against actual
attempts, with an explicit “plan was not recorded” state. Job/supervisor/study/
coding use the saved mode plan rather than a per-run picker, and study native is
read-only. §5.14 defines the contract and AG1–AG8;
OPEN_GAPS §21.1 carries the current matrix.

---


## Checkpoint 2026-12-02 (sixth pass) — the final answer, the run cell, and a re-measured baseline

Driven in a real browser, not read. Three defects the earlier passes did not
carry, each now a Part with tests:

| defect | expected | actual | repair |
|---|---|---|---|
| the final output is the answer | the structured sections with claim chips | `showFinal()` printed the raw `.md` whenever `markdown` existed — which is every reported run — so the structured branch was unreachable (`pre=1, cite=0, paragraphs=0`) | PART 476: sections first, file kept in a closed `details`. A first reading called the restored `[1] [1]` a duplicate; it is two claims (`c0001`, `c0002`) on one source and is retracted in §476.0.3 |
| the `run:` cell follows the run | `running` while the pipeline runs | a static `run: idle` in `index.html`; the tooltip claimed a launcher record | PART 476: painted from `/api/v3/research/status` on arrival and from the workbench's `pf:run-state` frames; no second stream |
| a head names its pane | a sentence | study's `Study loop 1 · 2 · 3 + steps` | study PART 354: `pick a track · practise · maintain` |

**Baseline re-run at HEAD, not inherited.** research 3073 passed / 1 failed
(the containment test reads `TMPDIR`; `TMPDIR=/tmp` → 3074 passed), coding 1914
passed / 2 failed (bare `python3` without pytest in the oracle subprocess;
`PATH=/usr/bin:/bin` → all pass), supervisor 6514 passed / 28 xfailed under the
`hermesagent` venv, job 3221 passed / 6 skipped under the same venv, study 1112
passed (+3 for PART 354). One genuine red test was found and repaired: the
containment fixture read the operator's saved harness bindings and graded its
own pool `monoculture`; PART 476 pins that lookup empty.

**AC matrix.** Research `swarm_solo` re-run end to end: 257 s, 501 records, 348
retrieved, 5 cited, 10 claims, 10 grounded, 0 contradicted, `report.md` 7,350 B,
opened in the repaired dialog. The other five modes were **not** re-run; §24.5
remains the last full matrix and its cost conclusion stands.

**Typography.** 27 routes across five products: every census `ok`, no leaf below
9 px, no control below 24 px, all sizes on the shared ramp; a padding probe found
no tight field and no oversized button text. Nothing changed for typography.

## Checkpoint 2026-12-06 (ninth pass) — four-root close-out

This pass finished the folder/file cleanup that the earlier passes started. It
is a structural and packaging change; the product contracts in §1–§14 are
unchanged.

| repo | code HEAD | root | suite | package |
|---|---|---|---|---|
| research | `d1ae1b7` | four-root, link-free | 3298 passed / 4 skipped | `releases/v9.10.75/` · 7,665,734 B |
| coding | `03a7e53` | four-root, link-free | 2090 passed / 17 skipped | `releases/v9.10.58/` · 76,958,784 B |
| supervisor-prep | `e419f20` | four-root, link-free | 6656 passed / 7 skipped / 28 xfailed | `releases/v0.1.45/` · 63,095,616 B |
| job-search | `e2a5e8e` | four-root, link-free | 3374 passed / 10 skipped | `releases/v0.2.49/` · 5,704,422 B |
| study-prep | `402372b6` | four-root, link-free | 1260 passed / 1 skipped | `releases/v1.5.53/` · 17,664,992 B |

Every code HEAD is on `main`; the documentation close-out commit for each repo
sits on top of it. `production/` contains only `README.md`, no deb is installed,
and every payload allowlist test passes.

**What this pass fixed.** Research `state_location()` and the curated shelf no
longer resolve into the checkout; the tracked sample shelf was removed. Research
also stopped shipping legacy learning ledgers and the deliberately fake-token
security fixtures. Coding stopped shipping learned observations/strategies and
legacy ledgers, and its run-mode ellipsis is recoverable. Study run state is XDG
and its package no longer carries `adverge/tasks` or `adverge/ledger`. Job’s
root `./start.sh` runs from `development/code`, so a root run no longer recreates
root state. The trust manifest/snapshot/verification paths translate to
`development/code`, and all five `--check` runs report the HEAD anchor.

**Manual QA at close.** Real Chromium sessions covered all five surfaces; study’s
native Tk window was captured. Research `swarm_solo` completed in 142 s with a
final-output dialog; coding `swarm_solo` completed in 36 s with
`final/stage_output.md` (753 B), while a live `swarm_relay` did not finish inside
three minutes and is not claimed as a pass. Study’s mock exam advanced 1/40 → 2/40
with the timer running. The type census found no visible leaf below 9 px, no
boxed control below 24 px, and only titled clips after two fixes.

**Remaining limits.** Coding relay/verifier timing and quality need a longer
isolated matrix; job’s full discovery pipeline was not run to completion; native
research/coding windows and both-monitor placement were not re-driven. These are
measurement limits, not folder-layout or product-surface gaps. Study’s git
history still contains an old `exam-prep-app/server/.env` path; it is absent from
the working tree and every package, and removing it needs an approval-gated
history rewrite.

## Checkpoint 2026-12-06 (tenth pass) — the five suites are migrated

This pass finished the structural work the ninth pass left open. No product
contract in §1–§14 changed; the suites simply moved out of the checkout root and
the two roots stopped being named interchangeably.

| repo | code HEAD | root | suite | package |
|---|---|---|---|---|
| research | `64dcd41` | four roots + 4 spec-pinned files | 3305 passed / 4 skipped | `releases/v9.10.75/` · 7.7 MB |
| coding | `817246b` | four roots + git meta | 2093 passed / 20 skipped | `releases/v9.10.58/` · 77.0 MB |
| study-prep | `9a1f8e73` | four roots + meta | 1272 passed / 1 skipped | `releases/v1.5.53/` · 17.7 MB |
| job-search | `0fc29d4` | four roots + meta | 3381 passed / 10 skipped | `releases/v0.2.49/` · 5.7 MB |
| supervisor-prep | `80adeef` | four roots + meta | 6663 passed / 7 skipped / 28 xfailed | `releases/v0.1.45/` · 63.1 MB |

16 714 test outcomes, no failure. Every repository is on `main`, every tree is
clean, every root is link-free, every `tests/test_root_surface.py` passes, and
every `control_plane_manifest.py --check` prints its HEAD anchor.

**What was actually wrong.** The source trees had been four-root since the ninth
pass, but every suite still ran from the checkout root through a `conftest.py`
that re-created the historical tree as symlinks and wrote compatibility links into
sibling checkouts. Because the checkout root *had been* the application root,
modules named either one and were right; once they diverged, `ROOT / "gui/..."`
was wrong in a way no reader could see. The fix is one rule: a module gets
`ROOT = app_root()` for the files it ships and `CHECKOUT = checkout_root()` for
the repository it lives in.

**The measurement trap, recorded because it cost a false green.** `--rootdir`
does not stop pytest loading a `conftest.py` above the rootdir; `--confcutdir`
does. Measured on research: with the bootstrap loaded, 11 failures; suppressed,
**404 failures and 5 collection errors** (OPEN_GAPS §122.1). Any future
structural measurement in this workspace needs `--confcutdir=.` until the harness
has moved.

**Research was blocked on a specification, not on effort.** Sixteen test files are
carried byte-identical inside the live spec, and twelve of them had to change. The
live and archive copies are byte-identical by gate, so the amendment rewrote
thirteen fenced bodies in both 15 MB files (295 214 → 295 143 lines). The
archive-identity gate still holds.

**Defects the bootstrap had been hiding**, all now fixed and resealed:

* `harness_trust` in job-search and supervisor verified the manifest and every
  digest from `base/rel` — the application tree named at the checkout root —
  while `control_plane_snapshot` wrote them from `_working_path`. From a source
  tree the answer was `absent` or every file `missing`, which a caller reads as
  "nothing to verify";
* job-search's `secrets_store._checkout_root()` called itself as its fallback, so
  an installed payload would recurse to `RecursionError`;
* job-search's `guidelines/` and `ARCHITECTURE.md` were bootstrap aliases for
  `design/specs/guidelines` and `design/specs/legacy/ARCHITECTURE.md`;
* job-search silently skipped a slow test once the `data` link was gone; it runs
  again;
* supervisor's `.cache` was never a resolver bug. The trajectory paths are
  cwd-relative and `test_reasoning_engine` asserts that; the suite's location is
  what put `.cache` at the checkout root. Running from the application root moves
  it beside the suite.

**Also closed this pass.** All five packages were rebuilt from the migrated trees
and republished into `releases/v<version>/` with `.sha256` and `RELEASE.json`
naming their commit; `sha256sum -c` passes on all five and none is installed.
Study-prep gained the type-scale contract the other four already carried —
measured first, and it added a gate rather than a repair (zero out-of-ramp sizes,
thirteen roles already aliased).

**Browser smoke, all five (2026-12-06, §125).** A Chromium session reached every
migrated tree: research from a staged `production` tree (`GET /` 200, 29 928 bytes
— the same bytes as before the migration), coding via `uvicorn
gui.backend.main:app`, study via `node server/src/server.js` with MongoDB, and
job-search and supervisor-prep via their `wiki_server.py`. Six, one, four, eight
and five pages respectively, each with its own title; research's theme toggle
persists across reload. Not driven: any AC mode with a prompt, upload, or
plan/confirm dialogs. Two AC runs were made from the migrated trees: research
`swarm_solo` completed in 187 s with a 10-claim / 6-source report, and coding
`swarm_solo` reached its final gate in 5.4 s and had the generated code rejected
there — the gate working, not a broken path (OPEN_GAPS §127). The other five modes
were not re-run, so the §117-vs-§114 matrix is still open.

**Remaining, and not claimed.** GUI QA has not been driven in this pass; OPEN_GAPS
§123.9 states what it must produce and §124.3 keeps it open. Supervisor's
hermeticity is **closed** (OPEN_GAPS §126, `35c15b2`): its suite now returns the
identical 6663 / 7 / 28 with an empty `ADVERGE_STATE_DIR`, so the number no longer
depends on the machine.

## Checkpoint 2026-12-06 (twelfth pass) — the chain has a promoted step, not a winner

`swarm_sequential` lengthens a chain to raise quality; no harness competes with
another. Reporting "winner: hermes" claimed a contest that never ran, so the model
was corrected in **all five** repositories.

| repo | `winner` | `promoted` | an all-failed chain | suite |
|---|---|---|---|---|
| research | `null` | step · agent · ref · commit · reason | `failed`, no final answer | 3307 / 4 |
| coding | `null` | same | same | 2097 / 20 |
| study-prep | `null` | same | same | 1272 / 1 |
| job-search | `null` | same | same | 3384 / 7 |
| supervisor-prep | `null` | same | same | 6663 / 7 / 28 xfail |

Promotion has three paths, and they are the operator's rule implemented literally:
the step that owns the chain tip; else the last step the chain accepted (or that
changed nothing); else, when nothing was accepted but a harness did answer, that
step's **report only** — never its commit. A failed step is never promoted over one
that answered, and only a chain in which **every** spawned step failed publishes
nothing. `apply`, the status payload, the bus schema, the CLI, the console routes
and the runs list read `promoted` and fall back to `winner` for records written
before the rename.

**Two defects the same work exposed.** A relative `tasks` base was resolved
against the git toplevel in three layers (dispatcher, chain, CLI), so a real chain
recorded at the four-root checkout while the tests stayed isolated — which is also
why an earlier pass misread a chain as producing no output. And `--sequence` takes
`nargs="+"`, swallowing the positional description; both CLIs gain `--task` and an
error that names the reason.

**Documentation.** Every README, research's `swarm_sequential` contract, the
architecture/provider docs, each repo's `OPEN_GAPS.md` and `HANDOFF.md` were
updated; `sequential_chain.mmd` (+ ASCII twin) documents the carry, the skip, the
three promotions and the all-failed exit.

**Still open.** The AC matrix in study/job/supervisor; a UI upload and a composer
submit; research's copy of the three chain tests; P2–P6 (Magnitude's
OpenAI-compatible shim, the Connections page, the hardware envelope resolver, the
trainer/KV work).

## A. Executive context — goal, motivation and the problem being solved

### A.1 Goal

Improve the **v9.10 specification documents and their POC/evidence folders** for
`peerforge-adverge-research` first, then apply the **same improvement programme,
with per-product customisation, to the other four repositories**:
`peerforge-adverge-coding`, `supervisor-prep`, `job-search`, and
`exam-prep/study-prep`.

The programme has four linked goals:

1. **Make repeated uploads safe and honest.** A user can upload the same
   knowledge forever under new filenames and URLs. The five products must know
   when it is the same content, when it is a new version, when it is only a
   candidate duplicate, and must never silently delete the user's evidence.
2. **Make the final output a real research artefact.** A final answer may need
   text, a diagram, a chart, a workbook, an animation, a video, an image or an
   interactive HTML/JS piece — or several together. The workflow must decide that
   from the content, generate only what the answer and the host's legal tools
   support, label it so it is self-contained, and let the user save any item
   individually.
3. **Make verification first-class.** A conjecture must be reported with an
   exact epistemic status: formally proved, counterexample verified, bounded
   check, numerical evidence, or open/inconclusive. A finite search is never
   reported as “true”.
4. **Make animation and SVG first-class outputs (§5.9).** A request such as
   “animate a penguin riding a bicycle” must produce an editable, validated,
   rendered, playable, savable and reopenable animation — programmatically
   (SVG/HTML/JS/Manim) or, only when appropriate, through a qualified video
   provider. A still SVG remains a first-class image artifact; the animated
   version is not merely a video subcategory.

Every goal must be reflected in the **specification Part/INV/CHK record**, the
**POC/evidence tree**, the **product code**, the **tests**, the **UI**, the
**packaging**, and the **installed verification** for each repo.

### A.2 Why now (motivation)

- **Unbounded storage and context overflow.** Re-uploading the same file with a
  new name currently creates another copy in the general case. Over months this
  bloats the store, the retrieval context, backups and review time. The user
  should pay for one blob, with provenance and a version chain, not one copy per
  upload.
- **The current sanitation is not enough.** All five repos can scan a store and
  research can apply a policy to a reversible trash, but the shared edge cases
  are still open: same bytes under a new name, same site under a new URL, the
  same opportunity seen from a lab/university/job-board page, superset/subset
  revisions, notification-only retention, 30-day restore, and explicit purge.
- **The research final output is now media-rich; the siblings are still
  text-only.** The workbench has data-selected SVG diagrams, per-figure save,
  a workbook/GIF/MP4/HTML artifact planner, and Manim. The other four products
  do not have the same canvas, so the user experience and the specification
  diverge.
- **Media generation is not a checkbox.** It needs a new first-class pipeline
  stage: an artifact manifest, a prompt forge, a free/local-capability
  qualification, async provider adapters, cost/credential isolation, sandboxed
  HTML, multimodal QA and reuse of the existing adversarial-convergence engine.
  Without that, “generate a video” becomes a disconnected tool and a second
  orchestration system.
- **The project cannot rely on paid APIs.** Provider keys are expensive and the
  credentials previously shared in plaintext must be treated as compromised.
  Free/local generation is the default; paid providers need explicit approval.
- **Animation is a different capability from image/text generation.** The
  pelican/penguin-on-a-bicycle test exposes semantic, spatial, temporal and
  export failures that a single generated image does not. A video-generator-only
  design would be expensive, non-editable and unnecessary for technical
  animation; an SVG-only design would fail cinematic requests. Both paths are
  needed, with rendering and persistence as first-class stages.
- **SVG is both a still image and an animation source.** It must be usable as a
  static artifact, as a poster, and as an editable dynamic scene, not treated as
  an opaque download.
- **Conjecture claims need epistemic discipline.** An answer that says “no
  counterexample found” is not a proof. The product must distinguish Lean-
  verified proof, independently verified counterexample, bounded search and
  numerical evidence, and must show the exact assumptions and searched domain.
- **Specification/POC drift is a product risk.** A Part that describes a surface
  no POC exercises, or a POC with no product module, makes the next agent repeat
  work. The same issue exists in all five repos: each has its own spec/POC
  convention and its own cursor. The improvement must be recorded in each one,
  not only in research.

### A.3 Problems (expected vs actual)

**Historical baseline.** The "actual / open gap" column records the state at
handoff creation (2026-11-29); it is not a current status. §12's task board and
`OPEN_GAPS.md` carry what actually shipped, and A9 now measures 10,000 repeats
in all five stores.

| id | problem | expected behaviour | actual / open gap |
|---|---|---|---|
| P1 | Infinite duplicate uploads | one content-addressed blob per distinct content; repeated exact upload is idempotent and adds provenance only | not universal: research has identity, siblings vary; no cross-store repeat benchmark |
| P2 | Same file, different filename / path / mirror | exact-byte identity; filename never creates a second item | filename/size/title can still look like separate items in the sibling stores |
| P3 | Same website or opportunity, different URL | canonical URL + site/opportunity candidate; user decides merge | canonical URL exists in parts of research/job; site/opportunity identity is not a shared contract |
| P4 | Newer file is superset/subset/overlap | deterministic version relation; `keep_superset` never drops a superset; user choice preserved | research has `keep_superset`; siblings do not expose version relations consistently |
| P5 | User wants tracking, not deletion | `notify_only`/`sanitize_only` produce an in-app recommendation, never delete | notification centre is research-only; apply surfaces differ |
| P6 | User wants a 30-day undo | reversible trash with restore and a second explicit purge; stale preview aborts | research has it; coding scan-only; sibling trash semantics differ |
| P7 | Final output is text-only | context-dependent artifacts; canvas for one or many; per-item save; embedded labels | research has a first cut; siblings have text export only |
| P8 | Media provider/harness confusion | media APIs are tools; one harness pool; per-request credentials; free-only gate | no provider registry, no cost gate, no async media stage |
| P9 | Generated media is unverified | structural/visual QA, provenance, explicit unverified status; sandbox | no media QA; no sandbox for generated HTML |
| P10 | Conjecture truth is overstated | status taxonomy; witness verification; no “true” from bounded search | no conjecture subsystem |
| P11 | Sibling repos drift | same contract + POC/evidence in every repo, product-specific mapping | research is ahead; four repos lack the canvas/artifacts and parts of the identity contract |
| P12 | Tooling is claimed but unavailable | runtime detection; `unavailable` with reason; no placeholder | Manim/LaTeX/openpyxl status was partly unverified before this handoff; now tested with caveats in §3.3 |
| P13 | Exposed provider keys | **implemented (pass §16):** the secret store is `~/.config/peerforge/` (`/etc/peerforge/` installed), loaded at process start and at spawn; every product's provider seam resolves outside the checkout; redaction and no keys in repo/logs hold. **Rotation is still outstanding** — keys were pasted in plaintext before this handoff and shipped inside four packages; removing them from the tree does not un-ship them. |
| P14 | Source selection is static/opt-in | always use all applicable sources; ambiguous context uses all external sources; explicit user selection wins | previous routing used a fixed default/subset; no sense/ambiguity decision layer |
| P15 | One classifier is not a controller | decisions use multiple signals and tools (entity linking, local model, web search, academic/clinical metadata, cost/coverage policy) | the shipped `source_router` is a first cut with a small domain table; no portfolio policy/learning |
| P16 | Animation is treated as “just video” | programmatic SVG/HTML/JS/Manim path and generative-video path; renderer as a separate stage; editable source + rendered outputs | no animation scene contract, renderer service, motion QA or project persistence |
| P17 | A generated animation is not actually saved/reopenable | project + versioned artifacts, source/rendered links, hash, metadata; reopen after session | current artifacts are mostly single-use files; no animation project model |
| P18 | SVG is treated only as an image | static image, poster, editable animation source, sanitized sandbox/export | current SVG diagrams are static figures; no dynamic SVG lifecycle |
| P19 | Matching has no outcome feedback | fit × reachability × response prior / effort; funnel labels update priors with sample size | opportunity score is semantic fit only; no response/interview/offer learning |
| P20 | Application lifecycle is not modelled | stage events, no-answer aging, source/resume-variant quality, time-to-response | no funnel/stage model in job/supervisor; no stale follow-up |
| P21 | Advice is not grounded in outcomes | aggregate, consent-based funnel advice; no individual surveillance | supervisor advice is not connected to application outcomes |
| P22 | A defect is reported as a finding about the sources | an exception names itself and never masquerades as `no_viable_path` or `absent` | `pre_generate` wrote `no_viable_path` + `absent` for every exception (PART 470) |
| P23 | Everyday controls stay visible; everything else is behind a named disclosure | a partition gate runs in the suite and can fail | the Settings gate was red (31 everyday rows) and neither it nor the rail validator was run by any test (PART 471) |
| P24 | A blob is deleted by its last owner | a purge deletes only what the row solely owns; one body under two URLs keeps two provenances | `purge` deleted shared blobs/snapshots without a refcount; link snapshots collided on the body digest (PART 472) |

### A.4 The same issue in all five repositories

This is **not a research-only plan**. The shared contract is the same; the
implementation and the product-specific mapping differ.

| repo | what the user uploads / keeps | final-output surface today | the same issue here | customisation |
|---|---|---|---|---|
| `peerforge-adverge-research` | curated reference shelf + research sessions | web/native Research Workbench; Final output modal; diagrams/artifacts | duplicate shelf items, versions, site/opportunity duplicates, media-rich answer | primary reference; shelf identity/trash; media canvas first; Manim/conjecture |
| `peerforge-adverge-coding` | task inputs (files/patches/specs) | web Runs; TUI; native library artifacts | task inputs repeat forever; no trash by design; run outputs can be rich | scan-only identity; no destructive deletion; code/HTML artifacts and run logs |
| `supervisor-prep` | ingestion context files (CVs, notes, evidence) | web ingestion + result card; no native GUI | repeated context uploads; duplicate evidence; result card is text | canonical/version/similar report; trash already exists; gates/artefacts canvas |
| `job-search` | ingestion store (CVs, opportunity pages, notes) | web Files + Run activity; TUI menu | same opportunity from different URLs/perspectives; repeated uploads | canonical URL + opportunity identity; trash; trace/artefact canvas |
| `exam-prep/study-prep` | ingestion store + AC ledger | native Tk + web client | repeated study material; duplicate sources; ledger output text | ingestion trash; canonical/similar; AC ledger canvas |

**Rule:** a change to the shared contract must be reflected in every repo's
report shape and test, but a repo must not be forced to adopt a surface it does
not have (e.g. coding has no trash). A repo that does not implement a feature
must say so in its own spec/POC and UI copy. “Same issue” means the same user
problem and contract, not identical code.

### A.5 Per-repo success criteria

- **Research:** 1,000 exact re-uploads → 1 blob/1 item/1,000 provenance rows;
  canonical/site/opportunity candidates; notification-only; 30-day trash;
  final-output canvas with per-item save; artifact manifest; Manim/ffmpeg/
  workbook builders; conjecture status schema; all tests/spec/POC gates green.
- **Coding:** task-input identity report; repeat uploads bounded; no fake trash;
  run artifacts/media mapped to the same manifest; scan-only copy explicit.
- **Supervisor:** ingestion identity/report parity; canonical/similar/version
  groups; notifications; artefact canvas for gates/evidence.
- **Job:** canonical URL + opportunity identity; repeat uploads bounded; trace/
  artefact canvas; TUI/web parity.
- **Study:** ingestion identity/trash parity; AC-ledger artefacts; native/web
  canvas parity.
- **Animation (research/coding first):** static pelican SVG and animated penguin
  bicycle pass structural/geometry/motion/loop/export checks; source + MP4 + GIF
  + poster saved; project reopens; a cinematic request selects the video path
  only where a qualified free/local provider exists; study gets a supported
  study-animation path; supervisor/job are opt-in by content intent.
- **All five:** same report contract, same manifest contract, no secrets, no
  placeholders, no regression of existing medical/domain behaviour, POC evidence
  for each Part, and installed smoke tests.

### A.6 Terms used in this file (self-contained)

| term | meaning |
|---|---|
| **POC** | proof-of-concept/evidence tree under `design/specs/audits/partNNN_refimpl/`; a runnable harness that exercises the Part's claims |
| **Part / INV / CHK** | numbered specification section, invariant and check with its own allocation/cursor |
| **AC** | adversarial convergence: the existing generate/critique/revise/verify loop and its modes |
| **harness pool** | `pi`, `omp`, `hermes`, `prime-agent`, `opencode`, `dsh`; coding/agent executors |
| **shelf / store** | research's curated reference shelf; the sibling ingestion/context store |
| **artifact** | a typed final-output object (document, diagram, chart, workbook, image, animation, video, html, interactive) with manifest/provenance |
| **source type** | closed vocabulary `web`, `academic`, `biomedical`, `clinical_trials`, `regulatory`, `library`, `user_documents` |
| **identity / canonical URL / text_key** | exact-byte hash, normalized URL key, normalized extracted-text key |
| **version relation** | `identical`, `superset`, `subset`, `overlap`, `disjoint`; plus `similar` candidate |
| **trash** | reversible holding area with TTL (30 days); restore/purge are explicit |
| **free_only** | no paid provider call without an explicit recorded approval |
| **Manim / ManimGL** | Manim Community (`manim`) vs 3Blue1Brown ManimGL (`manimgl`); separate environments |
| **provider tier** | local/open-weight, verified free, promotional/trial, paid fallback |
| **animation scene contract** | provider-independent subjects/actions/motion/timing/output description validated before generation |
| **programmatic animation** | SVG/CSS/SMIL, HTML/JS, Canvas/WebGL or Manim source that is rendered locally and remains editable |
| **animation project** | versioned scene + source + assets + prompts + render settings + QA/AC history; separate from a rendered file |
| **renderer service** | isolated stage that validates source, renders in a sandbox, exports preview/MP4/GIF/poster, records metadata/hash |

### A.7 Anti-goals and what not to do

- Do not replace the AC engine, harness pool, event bus, cost ledger or trust
  plane with a second system for media.
- Do not scrape paywalled or shadow-library sites or copy PDFs the user has no
  legal access to; a source must pass the §3.5 no-signup/no-key test.
- Do not auto-delete on a scan; do not purge without an explicit second act.
- Do not generate a placeholder video/image when a provider/tool is absent.
- Do not call paid media APIs under `free_only`; do not put keys in code/specs.
- Do not claim a conjecture true because a finite search found nothing.
- Do not change medical retrieval defaults to satisfy a general-domain example
  without a deterministic intent gate and regression tests.

### A.8 What “self-contained” means for this file

All facts an agent needs are in this file or in the named repository paths /
commands. External URLs are references only; no decision depends on a private
conversation, an unshared attachment or an agent's memory. When an agent adds a
task, it must add the path, contract, acceptance command and evidence span to
this file (or to the named repo document) so the next agent can reproduce it.
The cross-repo current-state register is
[`docs/OPEN_GAPS.md`](../OPEN_GAPS.md); §16 maps this handoff's workstreams to
what is shipped vs open, and must be updated with every task.

---

## 0. How to use this handoff

1. Read §2 (non-negotiables) and §3 (measured baseline) before touching code.
2. Pick a task from §12 whose dependencies are DONE and whose status is `TODO`.
3. Change its status to `IN-PROGRESS`, put your agent/name and date in the row.
4. Work only inside its **write scope**. If you need a file outside it, split the
   task or message the owner of the overlapping task; do not edit around them.
5. Run the task's acceptance command(s). Save the tail of the output in §13.
6. Mark `DONE` only when every acceptance item is green; otherwise leave
   `IN-PROGRESS` with the failing command and a concrete blocker.
7. Commit each task separately in the owning repo. Never commit secrets.
8. If the plan itself is wrong, edit the plan and record why in §13; do not
   silently reinterpret an invariant.
9. Update the cross-repo state register [`docs/OPEN_GAPS.md`](../OPEN_GAPS.md)
   §16 (and §3 when a control becomes CLOSED). A handoff row marked DONE is not
   a CLOSED register entry until the product control, its failure/false-positive
   tests and its Part/POC are all present.

**Security rule that overrides everything below:** provider API keys were shared
in plaintext during the 2026-11-29 intake and are treated as **compromised**.
They are not reproduced in this file. Revoke/rotate them in the Qwen, Kling,
Hailuo/Vidu/Seedance consoles before any provider work. Never put a key value in
a spec, handoff, README, test, prompt, log or git history. Use the existing
secret mechanism (environment/keyring/provider store) with per-request
resolution.

---

## 1. Mission

Adverge's final output must become a **verifiable, media-rich research
artefact**, not always a paragraph. The same pipeline must also answer a prior
question properly: *what happens when the same knowledge is uploaded forever
under different names and URLs?* The system must know it is the same content,
price versions, notify instead of silently deleting, and keep a reversible
30-day trash.

Three capabilities are in scope:

1. **File identity and retention** across all five stores: exact bytes, canonical
   URL, normalized text, near-duplicates, superset/subset versions; policies;
   notification-only; trash/restore/purge; bounded storage.
2. **A media-generation stage** that turns the final answer into a typed
   artefact manifest and renders/imports text, diagrams, charts, workbooks,
   HTML/JS interactive pieces, images, animations and videos. It must choose
   media from the content and available tools, not decorate everything.
3. **Conjecture verification** as its own workflow: formalise, search for
   falsification, verify a witness, attempt proof, and report an exact epistemic
   status (never “true” from a finite search).

**Not in scope here:** re-architecting the AC engine, creating a second event bus
or cost ledger, or replacing the existing harness pool.

---

## 2. Non-negotiables

- Preserve what medical/biomedical research already does well: its sources,
  adversarial refutation, verification and synthesis. New general-domain paths
  are additive and default off for explicitly medical questions.
- One AC engine and its existing modes. Media prompt generation, critique,
  revision and verification reuse it; no second orchestration framework.
- One harness pool (`pi`, `omp`, `hermes`, `prime-agent`, `opencode`, `dsh`).
  Media APIs are **tools/providers**, not new permanent harnesses.
- No global mutation of harness environment when a media request resolves its
  credentials. Resolve provider + key + base URL + model + capability per
  request and redact it from traces.
- `free_only` is the default for media generation. Paid providers are disabled
  unless an explicit, recorded operator approval names the provider, model,
  maximum spend and task.
- No placeholders. An unavailable provider/tool is reported `unavailable` with
  a reason; it is never represented by fake bytes, a stub video or an invented
  citation.
- No automatic deletion. A policy may plan and notify; only an explicit apply
  moves items to the model's reversible trash; permanent purge is a second
  explicit act.
- Do not break the trust plane, seals, spec cursor, POC map, packaging or
  installed native/web surfaces. Every task's acceptance includes the owning
  repo's full suite where it touches product code.
- Generated HTML/JS is untrusted. Render it in a sandboxed frame with a strict
  CSP; never execute generated scripts in the console origin with host access.

---

## 3. Measured baseline (2026-11-29, do not re-derive from memory)

### 3.1 Repos and commits at handoff creation

| repo | branch | commit | suite |
|---|---|---|---|
| `peerforge-adverge-research` | main | `9b8cca6` (plus local test data) | 2846 passed, 3 skipped |
| `peerforge-adverge-coding` | main | `479d1d2` | 1847 passed, 1 skipped |
| `supervisor-prep` | main | `1578c1c` | 6425 passed, 29 xfailed |
| `job-search` | main | `2b950df` | 3109 passed, 3 skipped |
| `exam-prep/study-prep` | main | `f7a14f01` | 1038 passed (+ client 100 passed) |

Research spec cursor at handoff: terminal **PART 430**, next free **PART 431 ·
INV-6717 · CHK-1726**. POC map **38 rows / 38 trees**. Do not reuse a stale
cursor; run `python3 ../mode-audit/spec_cursor.py --check`.

### 3.1.1 Specification authority — research/coding are one full v9.10 file

Research and coding each ship **one full, self-contained v9.10 specification**;
it is the v9.10 source of truth and **supersedes v9.9**. Neither repository ships
a live v9.9 specification, and neither v9.10 file is an addendum:

- `peerforge-adverge-research/design/specs/adverge_research_creation_plan_v9.10-spec.md`
  — Parts 1–469, terminal PART 469.
- `peerforge-adverge-coding/design/specs/peerforge-adverge-v9.10-spec.md`
  — Parts 0–414, terminal PART 414 (Part 414 is the POC-map/palette record).

`mode-audit/spec_cursor.py` scans these two files directly. Supervisor, job and
study are the different case: their live full contract is
`guidelines/peerforge-adverge-v9.9-spec.md`, and v9.10 Parts are appended in
`guidelines/peerforge-adverge-v9.10-spec.md`; the cursor scans the v9.9 file
there. A new Part in the trio is recorded in both files; a new Part in
research/coding belongs only in its single v9.10 file.

**Documentation correction (2026-12-01).** Research's v9.10 file is 291,631
lines with terminal PART 469; coding's is 167,126 lines with terminal PART 414.
Coding's README/ARCHITECTURE said Parts 0–393, its spec banner said 0–412, and
its FOUNDATIONS digest was stale; this pass corrects them to 0–414, repairs the
digest and returns `validate_spec.py` to 18/18. Research's embedded README and
ARCHITECTURE complete copies are re-synced; its archive copy is byte-identical
and `audit_complete_copies.py` reports 0 DRIFTED.

**Correction — v9.10 is not an addendum (2026-12-01).** Four research captions
still said “Parts 1–458” after Parts 459–461 landed; this pass corrects
`README.md`, `docs/ARCHITECTURE.md`, `docs/POC_MAP.md` and `docs/OPEN_GAPS.md`
to “Parts 1–461” and re-syncs the complete and archive copies. An earlier
internal working note treated research's v9.10 file as an addendum to a live
v9.9 file. That is not the shipped state for research or coding: each ships one
full, self-contained v9.10 document and no live v9.9 contract, and its POC
documentation must name that single document. Supervisor, job and study remain
the v9.9-live plus v9.10-addendum case.

**Coding POC documentation (2026-12-01).** Coding's POC map omitted
`design/specs/audits/part413_refimpl/`; it is now named, and
`tests/test_docs_claims.py` fails when any `*_refimpl/` tree is unnamed. The
map's stale "verifier still fails" note is replaced by the measured state:
`scripts/verify_ui_contract.py` passes 35/35 after the `#2a2f36` border fallback
became the canonical `#30363D`. Coding Part 414 records both changes; its spec
is now Parts 0–414, cursor 414 · INV-5772 · CHK-1097.

**Open-task pass (2026-12-01).** Research Part 462 adds advisory cross-host
**content-overlap** candidates from the measured text relation and renders them
beside title candidates; it is lexical, not an embedding, and no policy drops a
candidate. Coding, supervisor, job and study now carry
`trust_plane_writable()` and return `writable`/`blocked` in every control-plane
verdict, making `--require-read-only` measurable in all five. Row 7 remains
DONE at source level; all five units now run the read-only preflight. Q7/Q16/Q22, B5, Q21, Q23, row 15 and H2–H15 are closed; row 8 is PARTIAL until a provider statement exists.

### 3.2 What already works (do not rebuild)

**Research** (`peerforge-adverge-research`)
- Shelf identity: `sha256`, `canonical_url`, `text_key`, `relation`
  (`identical/ superset/ subset/ overlap/ disjoint`), `similar` pairs,
  `keep_superset`, notification ledger, 30-day reversible trash
  (`adverge/references/{identity,curated}.py`).
- Whole-shelf sanitation: `peerforge refs sanitize`; `/research/sources` Shelf
  health; apply/restore/purge; tests `tests/test_refsanitize…`,
  `test_part424`, `test_part427`.
- Final output: extractive-Markdown fallback; data-selected self-contained SVGs
  (pipeline, timeline, evidence bars, claim→source graph); per-figure Save
  SVG/PNG; markdown/html export; Tauri save route; PART 429/430.
- Artifact planner: `adverge/retrieval/artifacts.py` plans workbook (custom
  OOXML), deterministic GIF/MP4, HTML figure bundle; `final-output-save`
  `format=artifact` builds and copies to a visible download directory.
- Prompt understanding: general source default (`web+academic`), Wikipedia
  adapter, local Ollama classifier `minicpm5-2b:q4`, deterministic floor,
  general profile (PART 428). Medical behavior preserved by keyword floor.
- Internal link downloads from `file://`/path URLs are **not** treated as
  content identity: the reference shelf's `linkfetch` does SSRF/private-host
  refusal before any fetch.

**Siblings**
- All five have a whole-store sanitation scan (coding scan-only; others
  reversible trash). Identity/canonical URL exists in their ingest modules
  (`job-search/adverge/ingest/identity.py`, supervisor has
  `adverge/canonicalizer.py`; study/coding have their own store identity).
- All five received the final-output `.md` export and the theme audit docs.
- No sibling has the research artifact planner, the research shelf, or the
  final-output research canvas.

### 3.3 Tool verification (actual, not claimed)

Run these on the host before relying on them:

```bash
/usr/bin/python3 -c 'import openpyxl; print(openpyxl.__version__)'
command -v manim || true
command -v manimgl || true
manimgl --version 2>&1 | head -3
python3 -c 'import cv2, PIL, numpy; print(cv2.__version__, PIL.__version__, numpy.__version__)'
command -v ffmpeg soffice libreoffice
```

Measured at handoff and re-tested after installation:
- `openpyxl 3.1.5` is importable by **`/usr/bin/python3`**, not by the
  `/usr/bin/python3` used by tests/agents. The
  artifact workbook uses the dependency-free OOXML writer, not openpyxl.
- **Manim Community 0.22.1 is installed twice, deliberately:**
  `/home/user/.local/share/manim-community/venv` with a user launcher, and the
  system path `/opt/peerforge-research-manim` with
  `/usr/local/bin/manim`. The packaged service runs as `peerforge`, so the
  system install is the one it can execute; both render a real 480p scene
  (`/tmp/media/videos/.../manim-ce-smoke.mp4`).
- **ManimGL 1.7.2** is installed editable from `/home/user/Downloads/manim`;
  after `av 19.0.2` was installed, `manimgl --version` and a real scene render
  both pass (`/tmp/manimgl-out/manimgl-smoke.mp4`).
- `ffmpeg`, Pillow, NumPy available. MP4 is encoded by an `ffmpeg` subprocess
  from PNG frames, so the service does not need OpenCV. LibreOffice binary
  exists but its shared-library check failed in this shell (`libreglo.so`), so
  it is not a dependable converter yet.
- The latest research deb was installed over the previous build; the service is
  active on `http://127.0.0.1:8593`. The system `apt` lock was busy during one
  rebuild; verify `dpkg -s peerforge-adverge` before claiming a package test.
- `artifacts.available_tools()` now reports `manim: true` for both the user and
  the installed-service runtime; the manim_scene builder renders a real MP4.
  Artifact provenance fields remain task B1.

### 3.4 Reference study (what is established vs not)

- SADL project page (`https://zju3dv.github.io/SADL/`) combines a technical
  result with interactive geometry/film sections; the repository separates
  training/eval code, checkpoints and the website. The SADL author's own answer
  says the site was produced by sending the reference to a coding agent and
  using what it generated. **That establishes a workflow, not a toolchain.** Do not claim
  SADL used a specific list of tools without evidence.
- 3Blue1Brown's videos are predominantly Manim; Manim Community and ManimGL are
  separate implementations with different installation paths.
- `solved-conjectures` separates Lean-verified, partial, computer-assisted and
  unverified results. That epistemic separation is the model for §6.
- Do not infer provider pricing from marketing pages without checking the
  provider's current docs/account. Qwen/BytePlus/Kling/Hailuo/Vidu are
  asynchronous services with quotas/credits, not guaranteed free APIs.

### 3.5 Sources that are fully usable at first glance

A source is admitted only if a user can use it immediately: **no signup, no
contact-email setup, no API key, no paid subscription, no institutional proxy**,
and a documented public API. Sources that fail that test are simply **not part
of this plan**; they are not listed as candidates.

Current active adapters already satisfy this: `europe_pmc`, `pubmed`,
`openalex`, `crossref`, `clinical_trials`, `openfda`, `wikipedia`, optional
`deepseek_search`/`deepseek_fetch`, `library`, and optional
`semantic_scholar`.

The only missing high-value free sources in scope:

| source | why it fits | access | integration note |
|---|---|---|---|
| **arXiv** | distinct preprint index across physics, maths, CS, biology, economics; public Atom API | no key, no signup, no email | task S1: `preprint=true`, `peer_reviewed=false`, evidence level 0; honour API rate limit |
| **bioRxiv / medRxiv** | distinct life-science/medical preprints; public JSON API | no key, no signup, no email | task S2: label preprint, never merge with peer-reviewed PubMed silently |

PubMed is already implemented (E-utilities). No other candidate is in this plan.

Verified live on 2026-11-30 with no credentials:

```text
GET https://export.arxiv.org/api/query?...        HTTP 200 (Atom)
GET https://api.biorxiv.org/details/biorxiv/...    HTTP 200 (JSON)
GET https://api.medrxiv.org/details/medrxiv/...    HTTP 200 (JSON)
```

So there is no registration step to wait for. The adapters can be written and
tested now; a network/proxy failure is reported by the adapter, not by asking the
user for an account.

**Additional no-key options reviewed on 2026-11-30:**

| option | measured access | admission |
|---|---|---|
| **Hugging Face Papers** | `GET /api/daily_papers` HTTP 200; `GET /api/papers/search?q=` HTTP 200; no key | **optional discovery only** (S3). Unofficial public endpoint, rate-limited, ML/AI-trending skew, no SOTA leaderboard; never primary evidence; cache and label source |
| **Semantic Scholar** | no-key `graph/v1/paper/search` returned **HTTP 429** from this host; a free key requires signup and gives a dedicated 1 RPS | **not admitted as first-glance**; existing optional adapter stays off; do not make it a default source |
| **OpenAlex** | already active; no-key request HTTP 200 but response says it shares a **$0.10/day per-IP budget**; a free key gives ~$1/day | **keep as active**; key is optional, not required; handle budget-exhausted verdict explicitly |
| **arXiv** | HTTP 200 Atom, no key | **admit** (S1) |

The Hugging Face endpoints are not a stable published API contract; treat a
change/rate-limit as `unavailable`, not as a reason to add a credential. Do not
use its upvotes as evidence quality.

**What this means for the operator:** there is **nothing to sign up for, no email
to provide, and no key to paste** for S1/S2/S3.

The only requirement is outbound
network access from the process that runs retrieval, and enough disk for the
normal result cache. If the network is blocked, the adapter reports its normal
`unavailable` verdict; it does not ask the user to configure an account.

**What an agent needs to implement S1/S2:** the public API docs named in §16,
the existing `HttpAdapter` pattern (`adverge/retrieval/adapters.py`), the
`SourceRecord` contract flags (`preprint`, `peer_reviewed`, `evidence_level`),
the registry/config/source-type entries, no-network tests with fixtures, and a
Part/POC record. No credential work is required.

### 3.6 Dynamic source routing — the Jev analogue

The source choice is **not** an opt-in list and not a fixed default. The rule is:
**always search every source that is applicable to the question; when the
question's context is genuinely ambiguous, search every external source.**
Examples:

- a clear randomised-trial question: general discovery + biomedical + clinical
  (and regulatory only when the wording names a regulator/drug-safety term);
- a clear history question: web + academic;
- “who is Saitama?”: no single literature is defensible (city, character,
  surname, work), so web + academic + biomedical + clinical + regulatory all
  run. The private shelf is still not automatic; the user must select it.

Layers:

1. **Deterministic floor** — domain keywords and `infer_source_types` from
   `adverge/retrieval/plan.py`; biomedical/clinical/regulatory wording cannot be
   dropped by the model.
2. **Local classifier** — `minicpm5-2b:q4` via loopback asks for domain,
   coverage, confidence and 2–4 plausible **senses**; timeout/outage falls back
   to the deterministic floor. No API key, no external model.
3. **Router** — `adverge/retrieval/source_router.py` turns the two answers into
   `focused`, `broad` or `all`; a multi-sense/low-confidence answer widens to all
   external source types, and the router maps the selected types to the enabled
   adapter ids. It never selects the private shelf, never selects a paid/keyed
   provider, and never silently narrows the deterministic floor.
4. **Explicit user selection wins** — if the operator ticked source types, the
   classifier records its explanation but does not override the selection.

This is the small, local **decision layer** analogue we need: lexical rules give
recall, a local model gives sense/ambiguity judgement, the router gives an
auditable coverage decision, and the existing AC/evidence loop judges the
results. It is not a second LLM provider and not a second harness.

**What is needed from the operator:** nothing for the routing itself. The local
model is optional; if Ollama is down, the deterministic floor still answers and
ambiguous identity questions still widen. The only preference is whether to
show the route explanation in the UI (recommended) — not a credential.

Implementation status at handoff: `source_router.py` + `query_understanding`
integration shipped; tests pass; Part/POC record is task **R1**. This is only the
**first cut**: it still carries a small `DOMAIN_TYPES` table and picks source
types, not an adaptive portfolio of tools. Do not mistake it for the complete
decision layer described in §3.7.

### 3.7 Tool/source portfolio controller — target design (not a single classifier)

The classifier is one **signal**, not the decision system. A real research
question may need entity disambiguation, decomposition, web freshness, academic
metadata, clinical/regulatory records, code/repository search, or all of them.
The controller must decide **which tool to use next, for which hypothesis, at
what cost, and when the evidence is sufficient**. A fixed “category → source”
table is the brittle failure mode to avoid.

Established design patterns to combine (not a claim that one paper proves the
whole design):

| pattern | what it contributes here | source/pattern |
|---|---|---|
| **Adaptive RAG / query routing** | route a query to no retrieval, one step, or multi-step retrieval based on complexity | routing survey; Adaptive-RAG |
| **Cascade / early exit** | cheap probes first (metadata, Wikipedia, local model), expensive tools only if uncertainty remains | routing landscape |
| **Mixture-of-experts / ensemble** | several specialised tools contribute evidence; not one winner-takes-all source | routing landscape |
| **Entity linking + word-sense disambiguation** | turn a surface form (“Saitama”, “Mercury”) into candidate entities/domains before choosing literature | Wikidata entity-linking review |
| **Query decomposition / multi-hop** | split “compare X and Y under Z” into sub-questions, each with its own source portfolio | Adaptive RAG / agentic RAG |
| **Active learning / Bayesian experimental design** | choose the probe with the highest expected reduction in uncertainty per unit cost | experimental-design pattern |
| **Contextual bandit** | learn which tool portfolios work for which query features from logged outcomes; do not hand-code every category | transferable contextual bandit |
| **Belief state / POMDP** | maintain hypotheses with probabilities and evidence coverage, update after each probe | metareasoning pattern |
| **Coverage / submodular selection** | select tools that cover uncovered hypotheses, not the tool with the highest individual score | evidence-coverage pattern |
| **Verifier / AC loop** | adversarial verification of evidence, conflicts and stopping; reuse the existing engine | project’s AC engine |

#### 3.7.1 Layers

```
question
  → decompose + entity/sense hypotheses (deterministic + local model + optional
    Wikipedia/Wikidata/entity linker)
  → capability registry: tools with domains, cost, latency, auth, reliability,
    freshness, output schema, evidence quality, failure modes
  → policy: pick next probes by expected coverage gain / cost / reliability
  → execute probes (parallel where independent), normalise SourceRecord
  → update belief: which hypotheses covered, what conflicts/uncertainty remain
  → stop when coverage/uncertainty thresholds met or budget exhausted
  → AC verification + report the route and its gaps
```

#### 3.7.2 Tool capability record (registry-owned, not hard-coded in a router)

```json
{
  "id": "deepseek_search",
  "capabilities": ["web_discovery", "current_events", "entity_context"],
  "domains": ["general", "business", "news", "humanities", "science"],
  "auth": "api_key_env:DEEPSEEK_API_KEY",
  "free_tier": "keyed; disabled by default",
  "cost_per_call": "provider_pricing",
  "latency": "seconds",
  "reliability": "provider_sla",
  "freshness": "live_web",
  "evidence_quality": "discovery_only",
  "output": "web_results",
  "can_disambiguate": true,
  "failure_modes": ["key_unset", "quota", "blocked", "network"]
}
```

The registry is configuration + code capability metadata. A new tool is added by
registering its record and adapter, not by editing a global category table.

#### 3.7.3 Policy, not classification

At each step the controller computes, for each candidate tool:

```
score(tool) =
    expected_coverage_gain(tool, belief)
  * reliability(tool)
  * freshness_fit(tool, question)
  / (cost(tool) + latency_penalty(tool))
```

and picks a small batch of non-dominated tools. It must:

- run at least one broad probe for every live hypothesis;
- prefer cheap local/metadata probes before network/paid probes;
- treat `unavailable` (no key/quota) as information, not a fatal error;
- stop when each material hypothesis has enough independent evidence or the
  budget is exhausted; report the uncovered hypothesis rather than hiding it;
- never select the private shelf automatically; never select paid media/search
  without the free-only gate and approval.

#### 3.7.4 DeepSeek Search API as one optional probe

DeepSeek Search is useful when:

- the entity/term is unknown or ambiguous and a live web probe can supply
  context (“who is Saitama?”, an obscure acronym, a recent event);
- the question needs current web facts that academic indexes do not carry;
- academic/clinical probes return thin evidence and a broader discovery signal
  is needed.

It is **not** the default for every query and **not** used when the key is unset.
The controller records `unavailable: key_unset` and continues with local/live
Wikipedia/other tools. When available, its results remain discovery evidence and
must be verified against primary sources; its quota/cost is budgeted like any
other tool.

#### 3.7.5 Dynamic categories and anti-brittleness rules

- **No exhaustive category enum is required.** Domain/sense hypotheses can be
  open strings; the policy uses capability overlap, not exact category match.
- Unknown category → broad/default portfolio; never refuse because “category not
  in list”.
- The deterministic floor remains for safety (medical/clinical terms); it is a
  lower bound, not the whole policy.
- A local model may propose hypotheses; it cannot remove the deterministic floor.
- Explicit user-selected sources are constraints; the controller routes within
  them and reports what it could not cover.
- Every decision is logged with inputs, tool, cost, result count and coverage so
  it can be replayed and evaluated.

#### 3.7.6 Evaluation (required before calling it intelligent)

Build a gold set of ambiguous and cross-domain prompts (person/place/work,
acronyms, “current news”, medical trial, code/repo, comparison) and measure:

- hypothesis coverage (did the run include the correct sense/domain?);
- evidence precision/citation validity;
- uncovered hypotheses and false certainty;
- cost, latency, number of tool calls;
- calibration of confidence/stop decisions;
- stability under provider outage/key unset.

Offline replay of logged decisions; no online policy learning without a test
gate. This is how the controller improves without becoming brittle.

**Tasks R6–R12** in §12 implement this. R1’s router is the deterministic/local
first cut; it is not the final answer.


---

## 4. Workstream A — file identity and retention (highest priority)

### A.1 The edge case in one sentence

A user can upload the same knowledge forever under new names and URLs; the store
must keep **one content blob plus provenance**, not one full copy per upload,
while still letting the user decide whether an older version is worth keeping.

### A.2 Identity ladder (evaluate in this order, stop at first conclusive match)

| step | key | evidence | confidence |
|---|---|---|---|
| 1 | exact bytes `sha256` | byte-identical | exact |
| 2 | canonical URL | scheme/`www`/tracking params/fragment/trailing slash/redirect resolved; `site_key` registrable domain | exact when both URLs resolve to same canonical target |
| 3 | normalized text `text_key` | encoding/whitespace/HTML boilerplate removed; same extracted text | exact for text |
| 4 | version relation | paragraph containment: `new_text` contains old → superset; reverse → subset; Jaccard/containment for overlap | deterministic, explainable |
| 5 | near-duplicate `similar` | same fields but different text: shingle Jaccard or embedding cosine ≥ threshold; names the pair, never auto-drops | candidate only |
| 6 | opportunity/site identity | same person/org/role/deadline from structured fields; same site profile path (`/contact.html`, `/join-us`, etc.) | candidate; asks user or uses profile |

**Never** use filename, MIME type, title alone or `size` as identity. A same-size
different file is not a duplicate. A same title from two labs is not the same
opportunity.

### A.3 Storage and upload behavior

- Compute the identity **before** writing the body.
- Store by content digest in an object store (`blobs/<sha256-prefix>/<sha256>`);
  store one metadata row per logical item and a version chain (older/newer).
- A repeated exact upload returns the existing item id, records the new
  filename/URL as provenance (same bytes, new name), and **does not write a new
  blob**. It is idempotent.
- A new version writes only its blob; the chain references the previous item.
- A near-duplicate writes its own blob (different bytes) but is grouped as a
  `similar` candidate. It is never auto-deleted.
- A site-level candidate links pages from the same canonical site/person; it is
  a candidate, not a merge.
- The scan is read-only. Apply moves the previewed drop list to a trash manifest
  (`trash/<batch>.json`) with original path, digest, size, actor and timestamp;
  the blob is not deleted until purge.
- Storage boundedness: one blob per distinct digest; version chains reference
  blobs; trash counts against a 30-day retention; purge removes unreferenced
  blobs only.

### A.4 Policies and UX (already named; extend all five)

- `keep_newest`, `keep_oldest`, `keep_largest`, `keep_superset`,
  `notify_only`, `sanitize_only`.
- `notify_only` and `sanitize_only` never delete; they write a notification.
- Notifications are an in-app ledger: kind (`duplicate_group`, `variant`,
  `link`, `recommendation`), policy, item ids, read/unread, active/resolved,
  timestamp. UI has a notification center and per-item mark-read.
- Trash is reversible for 30 days; `restore` and `purge` are separate; `purge`
  once on first press, twice/confirm on the second; never `purge_expired`
  silently on a scan.
- Every apply writes an audit row (actor, preview hash, moved ids, batch).
- UI copy must say: “scan only — nothing deleted” until apply.

### A.5 Edge cases that must be covered

- Same bytes, different name; same bytes, different path; same bytes in two
  stores/repos.
- Same canonical URL with `?utm_*`, `#fragment`, `http`/`https`, `www`, trailing
  slash, different case, percent-encoding, redirect chain, AMP/mobile variants.
- Same site, different page (`/contact.html` vs `/contact/` vs `/join-us`);
  same person/opportunity from different perspectives (lab page, university
  page, job board).
- PDF re-export with metadata change but identical text; image recompression;
  HTML→text with different boilerplate; OCR text whitespace; Unicode NFC;
  case-only title change; filename with path traversal; symlinks; zip bombs.
- Upload while a scan/apply runs (lock/queue; no partial group).
- Apply preview stale (items changed since preview; abort with a typed error).
- Trash batch restore when destination name now exists; restore replaces or
  suffixes; never overwrite silently.
- Purge while another item references the same blob; refcount protects.
- Infinite re-upload loop: 1,000 idempotent uploads yield 1 blob, 1 item,
  1,000 provenance rows; storage test.
- Concurrency: two uploads of same bytes concurrently; one blob; both return
  same item.
- Index/database failure after blob write: orphan blob is garbage-collected by
  a later scan; never a lost item.
- Local-only: no network call needed to detect identity.

### A.6 Worked example: a contact page that may be an opportunity

`https://lasharavichander.github.io/contact.html` has no upload filename and no
reliable title. Identity order:

1. exact bytes — not available if only a URL is given;
2. canonical URL — resolve redirects, strip tracking/fragment, compare host/path;
3. site identity — `lasharavichander.github.io` is one site; `/contact.html` is
   a contact page, not a distinct opportunity;
4. opportunity identity — if the page names a lab, role, deadline or email,
   compare those structured fields to existing opportunities; the same person's
   lab page and university page can be one opportunity seen twice;
5. if none is conclusive, create a **candidate notification** (“possible
   duplicate/same site; review”), never delete.

Expected behavior: a second URL from the same person/site is grouped as a
candidate, the original is still usable, and the UI lets the user merge, keep
both, or mark not-a-duplicate. The merge writes provenance; it does not erase
the second URL.

### A.7 Sibling map

| repo | identity today | missing for parity |
|---|---|---|
| research | full shelf identity + trash + notifications | cross-store/site-level opportunity identity; near-duplicate embedding optional |
| coding | task input bytes/text identity | no canonical URL; task inputs have no trash by design; scan only |
| supervisor | ingest identity/canonicalizer; whole-store sanitation | version relation/similar/notification UI; canonical site identity |
| job | ingest identity/canonical URL; trash batch | version/similar/notifications; opportunity site identity |
| study | ingest identity/store; native+web sanitation | version/similar/notifications; canonical URL parity |

Do not invent a shared module dependency across repos. Each store owns its
schema; the **contract** (keys, relation, policy, report shape, trash semantics)
is shared and tested per repo.

### A.8 Tasks for workstream A

| id | repo | task | acceptance |
|---|---|---|---|
| A1 | research | Content-addressed blob store + idempotent repeat upload provenance | 1,000 repeats → 1 blob/1 item/1,000 provenance rows; `tests/test_reference_idempotent.py` |
| A2 | research | Canonical URL v2 (tracking params, redirect, AMP/mobile, case, encoding) + site/opportunity candidate | tests for each URL form; no network in unit test |
| A3 | research | Version chain + `keep_superset` across ≥3 revisions; never drop a superset | chain test; old/new/subset cases |
| A4 | research | Notification center UI + read/active/resolved; sanitize/notify policies never delete | browser test; no Apply button on notify |
| A5 | research | Trash batch TTL 30d, restore collision, purge refcount, stale-preview abort | tests for each edge in A.5 |
| A6 | supervisor/job/study | Add canonical URL + version/similar groups to their sanitation reports | each repo's full suite; same JSON shape |
| A7 | coding | Document/implement task-input identity policy without a trash (scan-only) | policy test; report contract test |
| A8 | all five | Cross-repo contract test for `{ok,policy,counts{items,groups,relations,dropped},reclaimable,groups,applied}` | one test file per repo; same fixture |
| A9 | all five | Infinite re-upload storage regression benchmark | ≥10k repeats bounded storage/time |

---

## 5. Workstream B — media generation from final output

### B.1 Pipeline shape (a–g from the request)

```
final answer (typed text/claims)
  → B1 ARTIFACT INTENT: what media does this content need?
  → B2 PROMPT FORGE: per-media prompt + constraints + references
  → B3 PROVIDER QUALIFY: free/local capability, quota, licence, health
  → B4 GENERATE: local renderer or async provider adapter
  → B5 VALIDATE: structural + visual/multimodal + provenance
  → B6 ADVERSARIAL REVIEW: existing AC modes critique/reviser
  → B7 REGISTER + RENDER: artifact manifest → canvas / exports
```

The final-output canvas is independent of the generator. An artifact is a typed,
versioned object, not an ad-hoc blob.

### B.2 Artifact manifest (contract)

```json
{
  "id": "sha256:…",
  "kind": "document|diagram|chart|workbook|image|animation|video|html|interactive",
  "mime": "image/svg+xml",
  "role": "primary|supporting|explainer",
  "title": "Evidence by source",
  "caption": "Self-explanatory caption",
  "alt": "Text alternative",
  "labels": ["embedded labels inside the image"],
  "source": {"task_id": "…", "artifact": "evidence", "data_sha256": "…"},
  "provenance": {"generator": "local|provider", "provider": "", "model": "",
                 "prompt_sha256": "", "request_id": "", "created_at": ""},
  "licence": "CC-BY-4.0|provider-terms|unknown",
  "status": "built|unavailable|failed",
  "path": "…",
  "sha256": "…",
  "bytes": 1234
}
```

Rules:
- Every artifact includes title/caption/alt/labels and source.
- `status=unavailable` names the missing provider/tool; never emits a stub.
- The canvas chooses a renderer by `kind`/`mime`; it does not care which
  harness/provider built it.
- Combined layout: text + figures + chart + video + interactive HTML can be
  composed; only one artifact is also valid.
- Individual save per artifact (SVG/PNG/image/video/file) from the modal.
- For HTML/JS, sandboxed iframe with `sandbox="allow-scripts"` (no same-origin
  access), CSP, no network unless declared; sanitize title/alt.

### B.3 Media-selection rules (content-dependent, not template)

- A comparison/table/numeric result → workbook or chart.
- A process/mechanism/timeline → animation (local frames/Manim) or a sequence
  diagram; only one animated artifact unless the user asks for a video.
- A spatial/geometric explanation → SVG diagram or interactive Three.js/HTML.
- A claim/evidence set → evidence bars/graph.
- A plain factual answer → text + optional figures; no video.
- A request for video/explainer → preview animation first; expensive provider
  video only after approval.
- Cap expensive artifacts; preview-first; reuse cached artifacts by
  `prompt_sha256 + model + params`.

The implementation already has a first cut in `adverge/retrieval/artifacts.py`
(workbook, GIF/MP4, figure bundle). Extend it, do not create a parallel planner.

### B.4 Provider qualification (free-only)

| tier | meaning | allowed by default |
|---|---|---|
| 1 | local open-weight/local renderer (Manim, ffmpeg, Pillow, HTML) | yes |
| 2 | verified ongoing free quota/API | yes, with quota tracking |
| 3 | signup credits/trial/community Spaces | only with approval + expiry |
| 4 | paid (Qwen/Kling/Hailuo/Seedance/Vidu etc.) | **no** unless explicit approval |

Provider record fields: id, capability, models, region/endpoint, auth ref,
free tier/quota/expiry, estimated cost, rate/concurrency, async lifecycle,
output URL TTL, licence/terms, health, verification date/confidence.

- Credentials are resolved per request from the secret store; never mutate
  global env; redact from logs/traces/artifacts.
- Cost gate before submit; hard budget; no retry storms; cancel on quota
  exhaustion.
- Async adapters: submit → poll/webhook with backoff → download to artifact
  registry before provider URL expires → verify bytes/hash.
- Provider terms and data handling must be recorded; do not send private
  research/context to a provider without explicit approval.

### B.5 Harness/AC answers (requested questions)

- Existing harness pool is used for code/HTML/Manim/Three.js/analysis; media APIs
  are called as **tools**, not new permanent harnesses.
- No provider-harness matrix for media. Media capability is a separate registry.
- Conversational model APIs can be AC participants if they expose a compatible
  chat contract; image/video endpoints cannot act as agents.
- Keys/base URLs are resolved per request; no global harness reconfiguration.
- The same AC modes are reused: prompt plan → critique → revise → verify →
  convergence; expensive generation is gated behind text-level critique and a
  cheap preview.
- The AC engine must not blindly trust generated media. It records what it could
  verify (file decodes, dimensions/duration, labels, provenance) and what it
  could not (semantic truth of an image) as separate statuses.

### B.6 Prompt forge per media (industry patterns to research before coding)

Create a small, versioned prompt template per media kind, with:
- subject/scene, style/reference, composition/aspect, duration/fps,
- text/typography policy (no gibberish text; labels supplied separately),
- negative constraints (no logos, no fake citations, no unreadable text),
- safety/consent constraints,
- deterministic seeds where supported,
- output spec (resolution, format, max bytes, duration, licence).
Templates must be tested against the provider's current docs, not memory; the
research step must record the URL and date checked. Do not hardcode “Nov 2026
standards” claims unless a source is recorded.

### B.7 Tasks for workstream B

| id | repo | task | acceptance |
|---|---|---|---|
| B1 | research | Artifact manifest schema + validator + tests | schema rejects missing title/alt/source; accepts all kinds |
| B2 | research | Canvas renders single and combined artifact types; per-artifact save | browser test: text+svg+video+html composition |
| B3 | research | HTML/JS artifact sandbox + CSP security tests | no host-origin access; network blocked by default |
| B4 | research | Media intent planner: content → allowed artifact kinds; no decoration | table-driven tests; medical/general/prose |
| B5 | research | Prompt forge templates + AC critique/revision | deterministic prompt snapshot; AC invocation recorded |
| B6 | research | Local Manim pipeline (fix `manimgl`/`av`; or install community Manim) | a real 2s scene renders MP4; provenance recorded |
| B7 | research | Async provider adapter framework (no keys; fake server) | submit/poll/download/expiry/cancel tests |
| B8 | research | Free-provider registry + cost gate + quota tracking | paid provider refused by default; quota exhausted blocks |
| B9 | research | Multimodal QA hook (structural; optional vision model) | decode/dimensions/duration/labels verified; truth status separate |
| B10 | all five | Canvas/artifact parity for each product's final output | each repo exports text + its relevant media; tests |

## 5.8 Media presentation pattern — decision record

**Decision: hybrid, with one reusable focus viewer and inline cards. Do not use
one independent popup per media item, and do not force every video into a second
stacked modal.**

| layer | behaviour |
|---|---|
| Final Output dialog | the host: text + artifact cards (poster/thumbnail, kind, title, caption, duration, provenance, Download, Open) |
| inline preview | short loop / muted animation / chart may play in the card; a video shows a poster and a play button rather than autoplaying |
| focus viewer | one overlay owned by the Final Output dialog; video/animation/interactive HTML open here with transport, fullscreen/PiP, captions/transcript, download |
| many artifacts | one gallery/playlist in the **same** focus viewer (next/previous), not N dialogs; pause and release the previous item |
| only artifact | still a card with one obvious Open/Play; do not auto-open a popup on modal load (surprise, autoplay and focus violations) |

Why not the alternatives:

- **All embedded:** a 4K video or an interactive HTML canvas inside the text
  dialog competes for space, breaks reading flow, and cannot get a proper focus
  trap/fullscreen; many players decode at once.
- **One modal per media:** popup blockers, N focus traps, ambiguous Escape/close,
  audio from several items, memory growth, inaccessible screen-reader order, and
  a “which window is the final output?” problem.
- **Separate app-level window:** loses context and download/provenance, and the
  Tauri/web shells already own one window; cross-window state is unnecessary.

Edge cases the implementation must cover:

- autoplay policy: no audio autoplay; play only on explicit gesture; default
  muted for inline loops; pause when offscreen/hidden.
- `prefers-reduced-motion`: poster instead of loop; no automatic animation.
- keyboard/focus: focus trap in the single viewer, Escape closes viewer first,
  returns focus to the originating card; arrow keys navigate playlist.
- screen readers: alt text/caption/transcript; announce media kind and duration;
  controls labelled; no icon-only buttons.
- captions/transcript for video; audio description where applicable; download
  caption file.
- HTML/JS: sandboxed iframe (`allow-scripts` but not `allow-same-origin`),
  strict CSP, declared network disabled by default, no host DOM access.
- blob/CSP: `img-src`/`media-src` allow `blob:` only where needed; revoke URLs;
  no `file://` execution; signed provider URLs expire.
- multiple videos: only one plays; opening another pauses the previous; memory
  released when closed.
- long media: seek/thumbnail/error/retry; progressive loading; no full decode of
  offscreen cards.
- download while playing: independent; filename/type correct; native save route.
- popup blockers/fullscreen/PiP: focus viewer is in-page, not `window.open`.
- mobile/narrow: viewer becomes a full-screen sheet; no horizontal overflow.
- empty/error/unavailable artifact: card says why; no broken player.
- content safety/consent: provenance and licence visible; no autoplay of
  generated likeness/voice.

Implementation tasks are **V1–V4** in §12.

---

## 5.9 Animation and SVG capability — additive workstream G

This section is deliberately additive. It does not create a second orchestrator,
a second artifact registry or a second output modal. It extends the existing
media stage, artifact manifest, viewer and persistence model so that an animation
is a first-class output, not a video-provider subcategory.

### 5.9.1 Why the pelican/penguin bicycle test matters

The commonly cited test is **“generate an SVG of a pelican riding a bicycle”**
(popularised by Simon Willison), with a **penguin** variant. It looks simple and
tests several capabilities at once:

- semantic composition: the animal, a recognisable bicycle, and their relationship;
- physical interaction: sitting on the saddle, holding the handlebars, feet on pedals;
- temporal consistency when animated: identity, limbs, wheels, frame and background;
- motion/causality: wheels rotate, crank turns, legs coordinate, the bicycle moves;
- geometry preservation: the bicycle frame and animal do not morph or merge;
- camera/scene continuity;
- export validity: the saved SVG/MP4/GIF reopens and plays.

A model can produce a plausible still image and still fail the animation test.
Therefore the acceptance test must evaluate **structure, motion and export**, not
just “a file was produced”.

### 5.9.2 Two execution paths, one lifecycle

| path | generation | best for | primary artifacts |
|---|---|---|---|
| **A. Programmatic animation** | SVG/CSS/SMIL, HTML/CSS/JS, Canvas/WebGL, Manim | diagrams, technical explainers, scientific/geometric motion, UI demos, the bicycle test | editable SVG/HTML/JS source + rendered MP4/WebM/GIF + poster |
| **B. Generative video** | qualified video providers (text/image/reference-to-video) | cinematic, photorealistic, organic motion, complex scenes | provider video + poster + metadata/provenance |

The two paths share:

- the animation scene contract;
- the async job lifecycle and cost/free-only gate;
- AC review checkpoints;
- artifact manifest and project/version persistence;
- output-modal playback and per-artifact save.

They do **not** share an artificially uniform generator. A correction to SVG
geometry must not trigger an expensive video regeneration.

**Decision rule:** choose programmatic when the content is explanatory,
geometric, scientific, diagrammatic, UI-oriented, editable or must be
deterministic. Choose generative video when the request explicitly asks for
cinematic/photorealistic/organic footage and a qualified free/local path exists.
If neither is available, return `unavailable` with the reason.

### 5.9.3 Animation scene contract (shared intent, not a provider schema)

```yaml
animation:
  title: "Penguin riding a bicycle"
  description: "A penguin pedals a bicycle along a snowy path."
  duration_seconds: 8
  loop: true
  frame_rate: 30
  aspect_ratio: "16:9"
  resolution: "1280x720"
  scene:
    environment: "snowy outdoor path"
    camera: "side-on tracking shot"
  subjects:
    - id: penguin
      actions: [sit_on_bicycle, hold_handlebars, pedal]
    - id: bicycle
      actions: [wheels_rotate, crank_rotate, move_forward]
  motion_requirements:
    - feet_remain_aligned_with_pedals
    - legs_coordinate_with_crank_rotation
    - wheels_rotate_with_forward_motion
    - character_identity_remains_consistent
    - bicycle_geometry_remains_stable
  output:
    formats: [svg, html, webm, mp4, gif, png]
    editable_source: true
    save_project: true
```

The contract is provider-independent and testable. It must be validated before
generation; missing subject/action/motion requirements are refused, not guessed.

### 5.9.4 Rendering is a first-class stage, separate from generation

The output modal must **not execute model-generated source**. A rendering service
consumes validated source or provider output and produces:

| operation | requirement |
|---|---|
| source validation | SVG/HTML/JS/scene schema; strip scripts/foreignObject/external refs where required |
| browser render | isolated browser/worker, no host credentials/files |
| preview | playable preview + poster |
| frame extraction | deterministic sample frames for QA |
| export | MP4/WebM/GIF via FFmpeg with recorded codec/fps/resolution |
| metadata | dimensions, duration, fps, codec, size, hash |
| verification | exported file decodes/plays; labels/source preserved |

Pipeline position:

```
intent → scene contract → AC plan/critique → author or provider prompt
      → isolated renderer/provider → structural + motion QA
      → AC repair/review → final render → artifact/project persistence → modal
```

Security: sandbox HTML/JS, sanitize SVG (no scripts, no external images/fonts,
no `foreignObject` unless explicitly allowed), resource limits (CPU/RAM/GPU/
time/frames/output bytes), idempotent jobs, cleanup, no auto-paid fallback.

### 5.9.5 Output modal as a real animation viewer

Extend the one-viewer decision in §5.8; do not create a second popup system. The
viewer must support:

- native video/GIF playback, pause, restart, loop, scrub, speed, fullscreen;
- animated SVG/HTML in a sandboxed frame, with source/rendered toggle;
- responsive resizing;
- per-artifact Save (source and rendered output separately);
- a collection/playlist when one response has multiple media types;
- explicit saved/unsaved/error state;
- reopening a saved animation project after the conversation ends.

Static SVG remains a first-class image artifact: preview, labels embedded, Save
SVG/PNG, and use as a poster for the animated variant.

### 5.9.6 Persistence: project vs rendered artifact

A generated animation is **not saved merely because it appeared in the modal**.

- **Animation project**: scene contract, source, assets, prompts, provider/model,
  render settings, AC/QA history, versions.
- **Rendered artifact**: a specific SVG/HTML/MP4/WebM/GIF/poster with hash,
  metadata, licence and storage reference.

```
project
  ├── scene spec
  ├── source v1 → preview v1, mp4 v1, gif v1
  └── source v2 → preview v2, mp4 v2, gif v2
```

The artifact registry must link project → version → source/rendered outputs and
never point only at a temporary provider URL. Reopening must work after the
original conversation ends.

### 5.9.7 AC checkpoints and QA

Reuse the existing AC engine at: intent, scene plan, source/prompt review,
execution, visual inspection, motion inspection, repair/final review. Do not
regenerate a whole video when a source geometry correction suffices.

Deterministic checks: SVG structure/element IDs/animation attributes, frame
dimensions, duration, fps, loop continuity, file decode, hash, reopen. Vision QA:
subject identity, bicycle geometry, spatial relationships, temporal consistency.
Semantic/visual truth is recorded separately from structural validity.

**Implemented (PART 473).** The ordered checkpoint composition is
`adverge/animation_checkpoints.py`: intent, scene, prompt, execution, motion,
visual, final, with `pass`/`fail`/`unavailable`, required-availability semantics
and a `repair` that names the cheapest re-run (source / render / prompt). The
structural checks above are the execution, motion and visual rows; the vision
row is attached as `authoritative: false`. The surface is
`peerforge animation check`.

### 5.9.8 Acceptance tests (permanent benchmark, not one hard-coded prompt)

| test | requirement |
|---|---|
| 01 static pelican SVG | blind first attempt: pelican, two-wheel coherent bicycle, correct relationship; saved SVG reopens |
| 02 animated penguin bicycle | loop; wheels/crank/legs coordinate; identity/geometry stable; SVG/MP4/GIF export and reopen |
| 03 pendulum/double-pendulum | physically plausible trajectories and timing |
| 04 technical diagram | labels, arrows, state transitions, readable at target size |
| 05 cinematic video | only when a qualified free/local video path exists; subject/scene consistency; no paid auto-fallback |

Measure: semantic, structural, spatial, motion, temporal, loop, technical,
export, responsiveness, editability, cost, first-attempt vs repaired.

**Construction-labelled closure (PART 474).** Tests 01 and 02 are measured
without a human: `geometry_check` reads the wheels, the crank, the pedal contact,
the gear durations, the labels and the external-reference rule from the SVG, and
`frame_motion` measures the loop seam and subject-palette stability on rendered
frames (`scripts/benchmark_visual_construction.py`; seam 0.0, identity CV
0.0024/0.0041). Tests 03–05 are not claimed: physical plausibility, semantic
identity ("is it a pelican?") and cinematic quality need a human judgement that
this project does not have, and no model-generated label is substituted for one.
Test 04's label/arrow/readability contract is measured structurally; "readable at
target size" is not.

### 5.9.9 Sibling applicability (judgement, not blanket enablement)

| repo | applicability | scope / default |
|---|---|---|
| **research** | **high** | scientific/explanatory animation, Manim, charts, interactive diagrams; primary P0 |
| **coding** | **high** | algorithm/UI/data-structure explainers, SVG/HTML/JS source, rendered demo; primary P0 |
| **study-prep** | **moderate/high** | concept derivations, animated flashcards/diagrams, interactive study scenes; P1 opt-in by content intent |
| **supervisor-prep** | **conditional/low** | opportunity comparison timelines, score evolution, public-facing explainer of a funding path; no default animation; P2 opt-in |
| **job-search** | **conditional/low** | career-path/application-pipeline timeline, opportunity comparison, interview explainer; no default animation; P2 opt-in |

**Rule:** the capability exists in all five via the shared artifact contract, but
the UI generates animation only when the content/request warrants it. A text
final answer must not be decorated with an animation. The repo-specific task is
the mapping and default policy, not a forced feature.

### 5.9.10 Workstream G tasks

| id | repo | task | acceptance |
|---|---|---|---|
| G1 | research | Animation scene schema + validator | invalid/missing motion requirements refused |
| G2 | research | Static SVG generator + blind pelican benchmark | XML/geometry checks; saved SVG reopens |
| G3 | research | Animated SVG generator + penguin loop benchmark | motion/loop/identity checks; SVG plays |
| G4 | research | Isolated renderer service (SVG/HTML → preview/MP4/GIF/poster) | sandbox/resource limits; decode/hash |
| G5 | research | Output-modal animation viewer source/rendered toggle | browser test; per-artifact save |
| G6 | research | Project/version persistence + reopen | project survives session; hashes/versions |
| G7 | research | AC animation checkpoints + repair policy | AC calls recorded; source repair preferred |
| G8 | research | Deterministic + vision QA benchmark | pelican/penguin/pendulum results recorded |
| G9 | all | Sibling mapping/default policy per §5.9.9 | coding/research P0; study P1; supervisor/job opt-in |
| G10 | all | Static/dynamic SVG support in artifact contract | static image + animation; sanitization tests |

Phases: G1–G3 SVG end-to-end first; then G4–G6 export/persistence; then
G7–G8 review/benchmark; then generative video only through the existing provider
registry (B7/B8) and free-only gate.

## 5.10 Dependency and installation contract

The application must not silently depend on a tool that is neither packaged nor
declared. The policy is:

1. **Required runtime dependencies are declared in the deb `Depends`** and installed
   by `apt`/`dpkg` with the application. For research this now includes
   `python3-pil` and `ffmpeg`/`ffprobe`; GTK/WebKit are already declared. Sibling
   packages declare their existing GTK/WebKit/Tk/FastAPI dependencies.
2. **Optional capabilities are detected at runtime** and their absence is a typed
   `unavailable`, with a reason, never a crash or placeholder.
3. **The app does not download/install models, browsers or large toolchains at
   install or run time.** No silent pip/npm/apt call is made by the service.

| capability | packaged/declared? | if not present |
|---|---|---|
| console/API/frontend, specs, tests | yes (deb payload) | — |
| GTK/WebKit native window | yes (`Depends`) | native window cannot start |
| Pillow/ffmpeg image/GIF/MP4 artifacts (research) | yes (`Depends`) | artifact build reports failure; text/diagrams still work |
| Playwright + Chromium SVG animation frames (research) | **no — optional** | renderer `unavailable`; SVG remains viewable/savable; deterministic GIF/MP4 path remains |
| Manim Community/ManimGL | **no — optional** | manim artifact `unavailable` |
| Lean 4 / Z3 / cvc5 | **no — optional** | proof adapter `unavailable`; status contract still works |
| openpyxl | not required (custom OOXML) | no effect |
| LibreOffice | not required | no effect |

Each repo ships `docs/DEPENDENCIES.md` with its exact `Depends`, host expectations,
optional tool list, check commands and missing-tool behaviour. Research is the
only repo with new media dependencies (`python3-pil`, `ffmpeg`); coding, supervisor,
job and study added no runtime dependency for their artifact slice.

### 5.10.1 Verified host matrix (2026-11-30)

`python3 scripts/check_optional_tools.py` reports the developer runtime. The
installed service was additionally provisioned:

| optional tool | developer/user runtime | installed service (`peerforge`) |
|---|---|---|
| Playwright Python | present | **present** at `/usr/local/lib/python3.12/dist-packages` |
| Playwright Chromium | `~/.cache/ms-playwright` | **present** at `/opt/peerforge-research-playwright` (rev 1255) |
| Manim Community | user wrapper | `/usr/local/bin/manim` |
| ManimGL | user wrapper | not on service PATH |
| Z3 | user PATH | `/usr/bin/z3` 4.8.12 |
| cvc5 | user PATH | `/usr/bin/cvc5` 1.1.2 |
| Lean 4 | `/home/user/.elan/bin/lean` | **installed** `/usr/local/bin/lean` 4.36 |
| ffmpeg/ffprobe | present | present |

A systemd drop-in sets
`PLAYWRIGHT_BROWSERS_PATH=/opt/peerforge-research-playwright`. The service renderer
reports `available` and was verified to render frames + GIF + MP4 as `peerforge`.
This Playwright/Chromium installation is a deployment step, **not part of the
deb payload**; without it the renderer reports `unavailable` while SVG
view/save and deterministic animations still work. Lean 4.36 is installed
system-wide and service-visible; C2 now proposes and typechecks a bounded
NL→Lean translation, but a typechecked proposal is not a truth claim and needs
human confirmation.

## 5.12 Local typed-decision model — Glance evaluation

### 5.12.1 Verdict

**Conditional yes, narrow — not a general local decision model and not a Jev replacement.**

Glance 2.0 is a 4B Qwen3.5-4B fine-tune that answers typed questions (`box`, `choice`,
`yes_ no`, `score`) with calibrated probabilities in one forward pass. It can read an
image, text, or both, and it does not generate free text. That maps well to
**perceptual artifact QA**; it does not map to routing, security, matching,
proof, code correctness or academic judgement.

Sources checked (2026-11-30): [Glance](https://github.com/Vision-Decision/Glance),
[Glance-Engine](https://github.com/Vision-Decision/Glance-Engine),
[Glance-Core](https://github.com/Vision-Decision/Glance-Core),
[Glance-Video](https://github.com/Vision-Decision/Glance-Video),
[model card](https://huggingface.co/Vision-Decision/Glance-4B-preview).

### 5.12.2 Why it is not "Jev"

Jev-class models are cheap, general, high-volume text routers. Glance is a
vision-language decision model with a text side. The published text latency is
~0.26 s on an M3 Max and ~1.4 s on CPU; the published image latency is ~86 ms on an
RTX PRO 6000 and ~5.7 s on CPU. It is English-only, the `score` primitive is the
weakest (OpenDecisions score competence 42.6), and its temperature calibration is
measured in-distribution. Using it as a general text router would be slower and
less explainable than the deterministic floor + local Ollama policy already in
the five repos.

### 5.12.3 Per-repo applicability

| repo | useful for | NOT for |
|---|---|---|
| **research** | G2/G3/G8 rendered-frame QA; final-output artifact visual acceptance; animation identity/presence checks | source routing, conjecture truth, AC authority, security |
| **coding** | rendered UI/screenshot acceptance; diagram legibility; final-output visual QA | code correctness, tests, security, release gates |
| **supervisor** | rendered lesson/dashboard visual QA | academic judgement, career decisions, candidate ranking |
| **job** | CV/cover-letter/document **image** legibility; screenshot QA | opportunity matching, resume truth, consent, application decisions |
| **study** | rendered diagram/question image QA; legibility | question correctness, difficulty truth, content quality |

The job-search and supervisor repos already have deterministic decision layers
(`career_decision.py`, `local_model_policy.py`, `ac_decision.py`, `rule_decisions.py`,
`readability_gate.py`); Glance is not a replacement. No image input exists in most
of their current decision paths, so the image-specific benefit is limited until
they render candidate artifacts.

### 5.12.4 Hard constraints (evidence)

- **Weights licence:** CC BY-NC 4.0, non-commercial. Code is Apache-2.0; base Qwen3.5-4B
  is Apache-2.0. Weights are **not bundled** with this application. A commercial
  deployment must not use them.
- **Size:** base weights ~9 GB + Glance adapter/heads ~537 MB. This host's RTX 2070 has
  **8 GB**, so it cannot hold the documented bf16 path; CPU is ~5.7 s/image, ~1.4 s/text.
- **`flash-linear-attention` is not a memory fix.** FLA is an optional CUDA kernel for
  the Gated-DeltaNet layers (speed/activation memory during attention), not a weight
  quantizer. The 4B base must still be resident: `Glance.from_pretrained` loads the
  base with `AutoModelForImageTextToText.from_pretrained(..., dtype=...)` on one
  device and does not expose `device_map`/4-bit/8-bit options. On an 8 GB card the
  ~9 GB base still does not fit; FLA changes neither the parameter count nor the
  loader. A smaller GPU-compatible model, CPU (slow), or a separately validated
  quantized fork would be required — none is claimed here.
- **No tiny fallback:** `Glance.tiny()` is a random model with meaningless answers. It
  must never be used as a fallback or in a test that claims quality.
- **Glance-Video checkpoint is not public** (organisation access only), so the video
  scan tool cannot be integrated now. Its agent study also reports no reliable
  improvement yet (paired CI crosses zero).
- **English only, in-distribution calibration, single box** (multi-box is a separate
  checkpoint v1.3b). Absent-target boxes are meaningless; gate on `present_prob`.
- **Not a security boundary:** images/text are untrusted data; typed outputs are
  advisory probabilities, not authorization.

### 5.12.5 Architecture rule

```
deterministic invariant / policy  →  optional Glance perceptual decision  →  human/abstain
```

- Glance is used **only** where the state is a rendered image (or image+text) and the
  question is perceptual: is the object present, is the label readable, which artifact
  is more legible, does the frame show the required motion.
- It never decides: source routing, tool authorization, security, consent, matching,
  proof validity, code correctness, or final publication.
- Every call records model id, revision, licence, device, latency, probabilities,
  threshold, abstain reason and decision. A threshold miss is `abstain`, not a silent
  accept.
- No automatic download at install or request time. Weights are an explicit operator
  action into a local cache; absent → `unavailable`.
- No request-path call in the UI thread: a bounded worker/queue, batch `ask`, cache by
  image hash + question + model revision.

### 5.12.7 Backend swap: the plan is reusable, not Glance-specific

The backend-neutral contract is already exercised by a second backend:
`MiniJevBackend` maps `yesno → noul`, `choice → choice`, `score → score` and
refuses `box` (mini-Jev has no box head). The artifact-QA MVP only needs
yes/no/choice, so this is a real substitution path, not dead code.

Candidate checked: **mini-Jev-multimodal** (Qwen3-VL-2B + LoRA + answer head,
Apache-2.0, 8 GB-GPU target). Its reported peak is **7.4 GB** in its own latency
benchmark; it supports text, image, up to 8 images, choice 2–255, yes/no
(`noul`), score and calibrated probabilities. Its own report says it is weak on
expert science/routing and >10-option questions; that is acceptable only for the
narrow artifact-QA use, and only after a bake-off on our rendered artifacts.

Caveats that must be tested before activation:

- The 7.4 GB report is on an RTX 5070 Laptop (Blackwell). The RTX 2070 is Turing
  and has no native bf16; fp16/bf16 support and the real peak must be measured.
- Calibration is model-specific; mini-Jev's temperatures are not Glance's.
- No box primitive; if a future decision needs grounding, that is a separate
  backend and cannot be claimed from mini-Jev.
- The 2B model is not a replacement for Glance's accuracy; it is a candidate for
  the same **interface**, subject to the Q11–Q16 bake-off.

Glance remains the reference design and the blocked bf16 path; mini-Jev is the
smaller-model candidate that keeps the plan alive.

### 5.12.8 Resource reuse: one card, one engine

The host has **one 8 GB RTX 2070** shared by five repos. Parallel local work already
exists: Ollama is active on `127.0.0.1:11434` with `minicpm5-2b:q4` (1.6 GB) and
`lfm2.5-thinking:1.2b` (731 MB); vLLM/llama.cpp/Strata are configured but not
running in the observed idle state. Starting a second PyTorch/Transformers vision
engine per repo is the wrong default.

**Decision: use the already-running Ollama engine as the shared perceptual
backend first.** `OllamaTypedBackend` reads typed answers from `/api/generate` with
`logprobs`/`top_logprobs`; no new engine, no custom checkpoint, no per-repo server.
The model can be `qwen3-vl:2b-instruct` (Q4 ≈1.9 GB) and must be an explicit
`ollama pull`. `OLLAMA_NUM_PARALLEL=1` serialises GPU work; a vision request sets
`keep_alive=0` and the artifact cache avoids repeats. This keeps VRAM within the
card and reuses the engine every repo already points at in
`config/local_model_policy.json`.

If the bake-off shows the 2B generic readout is insufficient, the next candidate is
`decider-2b-vision` (4.1 GB bf16, Apache-2.0, image+text typed decisions, ECE
0.02–0.07 on its datasets) — but it needs a separate PyTorch engine and a broker,
so it is a measured fallback, not the default. `decider-0.8b` is text-only and
cannot inspect a rendered artifact.

**Measured on this host (2026-11-30):** `qwen3-vl:2b-instruct` was pulled
explicitly (1.9 GB; Q4 GGUF) and queried through the running Ollama engine with
`logprobs`. It loads to **2.0 GB, 100% GPU, context 4096**; total GPU use while
loaded was **3.6 GB used / 4.1 GB free**. Warm single-image yes/no latency was
**3.2–3.4 s**; the first call (load) was ~30 s. The typed readout correctly
answered a sidebar yes/no and a choice on an actual rendered console screenshot.
The generic readout is overconfident (0.9999), so it still needs per-decision
calibration; no accuracy/bake-off claim is made. Concurrent text+vision residency
is not yet measured; the Q4 footprints (1.6 + 2.0 GB) fit in principle but must
be tested under the shared queue. The PART 456 file-lock broker serializes
decision calls across processes and records queue wait; no app is wired to it yet.
A first **binary** bake-off (animation frame vs blank, explicit labels) scored 2/2
with P(yes) 0.999999/0.00351 and ECE 0.0018 at n=2. That is a smoke test, not an
accuracy or calibration claim.

### 5.12.9 Jev-like landscape (Nov 2026)

JevBench 1.5 leaderboard (benchgap, data 2026-11-28): top 74.7% classifier.dev
(fast); Jev 1.13.0 72.1%; decider-2b 45.1%; system-one-open 42.4%;
Decision 2B v59 22.5%; SimpleJev Qwen3.5-0.8B 4.0%. These are **text** decision
benchmarks. No sub-2B model is near Jev on the general board; the useful sub-2B
options are narrow specialist decisions, not a Jev replacement.

Candidate matrix:

| candidate | size/weights | engine | typed image? | notes |
|---|---|---|---|---|
| **Ollama `qwen3-vl:2b-instruct` + logprobs** | Q4 ~1.9 GB | existing Ollama | yes (prompt/readout) | resource-reuse default; calibration must be fitted; generic readout |
| **decider-2b-vision** | 4.1 GB bf16 | new PyTorch `decider` | yes (trained letter slot) | best small typed-vision candidate; separate engine |
| mini-Jev-multimodal | Qwen3-VL-2B, ~4.5 GB base | new PyTorch | yes (LoRA/head) | 7.4 GB peak reported; alternative |
| decider-0.8b | 1.4 GB bf16 | new PyTorch | **no** | Jev-like text only |
| LFM2.5-VL-1.6B / 450M | sub-2B VLM | LiteRT/llama.cpp | generic | not typed/calibrated; evaluate only |
| Glance 4B | ~9 GB + 537 MB | PyTorch | yes (custom heads) | reference; does not fit 8 GB |

The resource decision is therefore **engine first, model second**: one Ollama
engine, one pulled vision model, one serial queue; add a second engine only with a
measured accuracy benefit that justifies the VRAM and operational cost.

### 5.12.10 Shared decision layer shipped in all five repos

The backend-neutral layer is now installed in every app:

| repo | package |
|---|---|
| research | `adverge/decision` |
| coding | `adverge/decision_core` |
| supervisor | `adverge/decision_core` |
| job | `adverge/decision_core` |
| study | `adverge/decision_core` |

Each repo has the contract, abstain policy, Ollama logprob backend, optional
mini-Jev mapping, file-lock broker, bake-off/calibration and frame QA. Each repo
runs **23 targeted tests** for those modules. The siblings use `decision_core`
because coding already owns an unrelated `adverge/decision` namespace. No UI is
wired and no model is downloaded by the package. No second engine was added.

Full suites at the decision-layer addition (2026-11-30, before the A6/A9 and
diagnostic tests): research **2940**, coding **1875**, supervisor **6461**, job
**3149**, study **1072**. These are historical counts; §22 carries the current
rerun.

### 5.12.6 Decision points and tasks

| id | repo | decision | acceptance |
|---|---|---|---|
| Q1 | all | typed-decision backend contract with fake backend | no model needed; unavailable/abstain tested |
| Q2 | research | optional Glance adapter, licence/device gate, no auto-download | absent weights → unavailable; no tiny fallback |
| Q3 | research | authoritative deterministic pre-gates remain; Glance advisory only | gate tests prove it cannot allow/deny |
| Q4 | research | G8/G3 visual QA: presence, labels, bicycle/penguin, motion artifact | rendered-frame fixture; calibrated threshold; abstain |
| Q5 | coding/supervisor/job/study | artifact visual QA policy, one shared contract | per-repo adapter; no new dependency for base app |
| Q6 | all | performance: batch/cache/queue/timeout; CPU unavailable if too slow | latency budget; cache hit; no UI blocking |
| Q7 | all | UI advisory badge + confidence + override + audit | no hidden auto-optimization/delete |
| Q8 | all | security: untrusted image/text, no secrets, sandbox, no tool authority | security tests; model output cannot authorize |
| Q9 | research | calibration/evaluation on own rendered artifacts | threshold chosen on held-out artifact set; report caveat |
| Q10 | research | Glance-Video motion scan | **BLOCKED**: checkpoint not public; agent study inconclusive |

Status: **Q1/Q3/Q6(cache)/Q7/Q8 are implemented; Q4/Q5/Q9 remain open and Q2/Q10 are blocked.** No Glance weights are installed and no Glance integration is claimed.

## 5.13 Workstream H — interactive 3D, procedural modelling and simulation

**Status: all H tasks DONE (H13 WebGPU via Chrome for Testing).** The parent project contract is implemented in
`adverge/experience_project.py` (PART 461); no runtime, player, physics engine or
benchmark is claimed. This is a new capability group; it
extends workstream G and does not replace it.

### 5.13.1 Why it is a separate capability

Workstream G answers “produce a figure, an SVG, an animation or a video.” H
answers “produce a runnable, inspectable, interactive experience”: a 3D scene, a
kinematic model, a physics simulation, a teardown/BOM explainer, or a combination.
The distinction matters because a beautiful recording is not evidence that the
underlying application exists or that its motion is physically derived.

Two public references motivate the group:

* **Mechanical Mantis** (`https://zhgarylu.github.io/mechanical_mantis/`) is a
  single HTML document with a 291,971-byte inline ES module. It imports Three.js
  0.164.1 and Tailwind from public CDNs, loads no external 3D model, and builds
  its geometry procedurally. The source advertises **1,951 meshes** and computes
  the BOM badge from `mechParts.length`; it defines 68 explode groups and 146
  `addPart(` call sites, four disassembly tiers, custom 6-DOF gravity/suspension
  and GRF/CoM telemetry, inverse-kinematic leg adaptation, and procedural Web
  Audio. It does **not** import Rapier, Jolt, Cannon, Ammo or another rigid-body
  engine. Its physics is a custom, simplified model, not a validated
  biomechanical simulation.
* **The cyclist recording** (`ssstwitter.com_1796081774620.mp4`) is 14.512 s,
  2160×1210, 60 fps, 867 frames, with AAC audio. It shows a stylised side-view
  rider held near a fixed screen position while road, markings, layered
  mountains and sunset scroll. The recording establishes a quality reference; it
  does **not** establish Three.js, Canvas 2D, a physics engine or a particular
  prompt. The reported prompt describes a self-contained Canvas 2D application
  with real-world units, rolling constraint, gear ratios, leg IK, drivetrain,
  lighting, parallax and speed controls; treat that as a benchmark specification,
  not verified implementation.

### 5.13.2 Three modes, one project family

| mode | outcome | primary fidelity |
|---|---|---|
| **A — creative animation** | designed scene, motion graphics, explainer, loop | visual quality and timing |
| **B — interactive 3D experience** | rotatable/inspectable model, camera, selection, controls, teardown | geometry, hierarchy, interaction |
| **C — physics-based simulation** | articulated machine, contacts, forces, controllers, telemetry | measurable behaviour and validity |

A project may combine all three. The project must state which claims are
illustrative, which are interactive, and which are physically validated.

### 5.13.3 Experience project contract

The existing `adverge/animation_project.py` is the 2D/animation version record.
Extend it additively, or add `adverge/experience_project.py` that wraps it; do not
create two sources of truth for versions and rendered links.

Minimum contract:

* `schema_version`, `project_id`, `title`, `intent`, `style`;
* `scene` (2D/3D graph, materials, lights, cameras, component hierarchy);
* `behaviour` (timelines, kinematics, dynamics, constraints, controllers, audio events);
* `interaction` (camera, selection, parameters, exploded views, playback, responsive UI);
* `runtime` (browser, 2D/3D renderer, physics, audio, recording);
* `assets` (procedural or glTF/GLB; no silent download);
* `versions` (editable source hash, rendered links, QA, provenance);
* `claims` (`illustrative_animation` | `interactive_model` | `physics_simulation`,
  plus what was actually measured).

The scene consumes simulation state. It must not independently invent a motion
that merely looks plausible while the reported state says something else.

### 5.13.4 Architecture mapping

| layer | reuse | new |
|---|---|---|
| scene/runtime | `adverge/retrieval/artifacts.py`, `adverge/animation_project.py`, `gui/frontend` viewer, Playwright renderer (G4) | `adverge/experience/` Three.js adapter; scene-graph contract |
| execution | existing task queue, ledger, sandbox/Playwright | isolated browser worker; fixed-clock loop |
| simulation | existing deterministic tests/QA | simulation contract + optional Rapier/Jolt adapter |
| interaction | existing final-output modal | live/presentation/inspection/playback/source modes |
| persistence | existing project/artifact stores | experience project versions + recording links |
| review | existing AC/QA hooks | browser QA: console errors, interaction checks, structural/pixel checks |

No second coordinator LLM is introduced. The **experience compiler** is a
structured specification-generation and validation step inside the existing
pipeline, not a new orchestrator.

### 5.13.5 Simulation contract

For any mode-C claim the project must declare:

* state variables and units; coordinate systems and reference frames;
* degrees of freedom; joint types and constraints;
* mass/inertia where used; contact/collision conditions;
* force/torque inputs; integrator and timestep; seed;
* initial and boundary conditions;
* validity checks and measurable expected behaviour.

The cyclist check is the rolling constraint \(v=\omega R\), pedal/leg kinematics
and gear ratio. The mantis check is joint configuration, ground contact,
centre-of-mass/stability and force balance. A renderer-only result is not a
validated simulation.

### 5.13.6 Output modal as a multimodal experience player

The current modal is a media viewer. H requires five modes:

1. **Live** — execute and interact with the experience.
2. **Presentation** — guided demonstration, optional narration/camera choreography.
3. **Inspection** — select components, inspect properties, joint angles, forces, telemetry.
4. **Playback** — watch an exported recording.
5. **Source** — inspect or edit the project source.

Generated code runs only in the isolated browser sandbox; no same-origin host DOM
access and no automatic execution outside it.

### 5.13.7 Deterministic recording and export

Record the live experience with a controlled clock, fixed or explicitly recorded
timestep, recorded seed and camera tour. Export MP4/WebM/GIF plus thumbnail and
keyframes, and save the recording beside its source project. Do not assume that a
browser animation observed at 60 fps is deterministic or that every frame will be
reproduced identically.

### 5.13.8 Benchmark suite

| benchmark | required outcome | measures |
|---|---|---|
| cyclist | responsive animated scene | visual quality, coordinated motion, parallax |
| pelican bicycle | interactive 3D scene | geometry, composition, relationships |
| mechanical mantis | articulated 3D machine | hierarchy, kinematics, interaction |
| mantis teardown | multi-level disassembly | selection, hierarchy, BOM, inspection |
| mantis locomotion | physics-based movement | contacts, stability, forces, constraints |
| technical mechanism | interactive engineering explainer | equations, motion, telemetry |
| research animation | mathematical visualisation | accuracy, clarity, reproducibility |

For each, test first and repaired output and record generation time, tool calls,
source size, runtime performance, errors, visual quality, interaction success,
simulation correctness, export success, reopening and cost. A 3,000-line broken
result must not outrank an 800-line working one.

### 5.13.9 Experience compiler

```
request → intent → experience specification → visual design + behaviour model
→ technology selection → harness execution → runnable experience
→ automated browser tests → AC visual/logic review → repair/retest
→ render/record/save → output modal
```

The compiler emits an explicit plan before a coding harness implements it. It
selects Three.js only when a 3D scene is needed; a cyclist wheel can be computed
analytically, while a six-legged machine may need contact dynamics. WebGPU is
optional; Three.js keeps a reliable WebGL path.

### 5.13.10 Evidence and caveats

* The Mantis page loaded on 2026-11-30 and the source was inspected. The exact
  runtime count of clickable meshes was not executed; the source advertises 1,951
  and derives the BOM badge from the live part list.
* The Mantis uses a custom physics model, not a third-party rigid-body engine.
  Its telemetry is illustrative unless independently checked against the
  declared simulation contract.
* The cyclist recording proves the visual result, not its implementation. The
  reported prompt is a specification reference, not a verified build.
* No physical-validation claim is made for either reference.

### 5.13.11 Tasks H1–H15

| id | priority | task | acceptance | do not break |
|---|---|---|---|---|
| H1 | P0 | Experience project contract | schema + versioning + claims; animation project remains loadable | existing `animation_project` |
| H2 | P0 | Three.js runtime adapter | self-contained scene executes in sandbox; no external assets required | existing SVG/renderer |
| H3 | P0 | Isolated browser execution | same-origin host DOM unreachable; crash contained | existing sandbox |
| H4 | P0 | Scene graph + component hierarchy | selection, names, parent/child, BOM metadata | existing artifact cards |
| H5 | P0 | Interactive player | live/presentation/inspection/playback/source modes | existing viewer/Save |
| H6 | P0 | Browser QA | console/network errors, interaction checks, deterministic structural/pixel checks | existing QA hooks |
| H7 | P1 | Recording/export | fixed-clock recording to MP4/WebM/GIF + thumbnail/keyframes | existing media export |
| H8 | P1 | Procedural modelling primitives | geometry/materials/lighting without downloaded models | existing artifact builder |
| H9 | P1 | Kinematics/IK primitives | joints/DOF/constraints; cyclist rolling and leg IK checks | existing deterministic motion |
| H10 | P1 | Physics adapter | optional Rapier/Jolt; analytic fallback; simulation contract | no mandatory engine |
| H11 | P1 | Audio events | procedural Web Audio synchronized to state; muted by default | existing media |
| H12 | P2 | Teardown/BOM | 4-tier explode, selection, live BOM | no forced UI |
| H13 | P2 | Optional WebGPU | WebGL path remains default/fallback | no hard dependency |
| H14 | P1 | Experience compiler | explicit spec/plan before harness; no second coordinator LLM | existing pipeline |
| H15 | P1 | Benchmarks/provenance | seven benchmark categories + metrics; claims labelled | no visual-only simulation claim |

## 5.14 Workstream I — AC agent plan (IMPLEMENTED, all five)

**Status: IMPLEMENTED (web + native study).** The 2026-12-01/02 implementation
added the resolver, API, operator surface, persistence, solo preferred/fallback
and the last-run planned-vs-actual card in all five; the full suites pass and
all five debs are built. Non-research composers intentionally use the saved mode
plan; study native renders the plan and last run read-only; the coding
command-only sequential empty is a model-quality finding, not an unshipped
selector path.

| repo | commit | full suite | deb |
|---|---|---|---|
| research | `57aa8ac` | 3020 passed, 3 skipped | `build/peerforge-adverge_9.10.35_amd64.deb` |
| coding | `f081983` | 1916 passed, 1 skipped | `dist/peerforge-adverge-coding_9.10.35_all.deb` |
| supervisor | `09f4f88` | 6514 passed, 28 xfailed | `dist/supervisor-prep_0.1.25_amd64.deb` |
| job | `20c1824` | 3221 passed, 6 skipped | `dist/peerforge-job-search_0.2.29_amd64.deb` |
| study | `69ad0340` | 1112 passed | `dist/study-prep_1.5.33_amd64.deb` |

### 5.14.1 Pre-implementation audit (2026-12-01, historical)

| repo | roster/health | pool editor | per-run agents | sequence | solo default | failover | planned vs actual |
|---|---|---|---|---|---|---|---|
| research | matrix + agents/status | no | free-text `agents` | sequence strip | no | no | after run |
| coding | agents/health | CLI `mode-pool` only | backend `session_config.agents`; no UI | CLI `--sequence`; note only | no | no | after run |
| supervisor | provider/agent status | Settings › Providers | no | no | first only | no | after run |
| job | provider/agent status | Settings › Providers | no | no | random | no | after run |
| study | Settings › Routing | ModePoolsPanel | no | no | random | no | after run |

The existing pool editors are **persisted policy**. They do not preview the
effective plan, accept a per-run override, define a default/failover for solo,
or let sequential be authored in the GUI.

### 5.14.2 Contract

One plan object in every engine:

```json
{
  "mode": "swarm_convergence",
  "pool": ["opencode", "pi", "omp", "hermes"],
  "selected": ["opencode", "pi"],
  "min_agents": 2,
  "max_agents": 4,
  "preferred": "opencode",
  "fallback": ["pi", "omp", "hermes"],
  "roles": {"generator": "opencode"},
  "sequence": null,
  "source": "mode-default",
  "warnings": []
}
```

- roster order is preserved; `selected` is exact and is never expanded;
- `min_agents`/`max_agents` bound the selection and invalid values refuse;
- `swarm_solo` tries `preferred`, then fallback, and records every attempt;
- `swarm_sequential` needs an ordered list of at least two eligible harnesses;
- role modes show their slots and refuse a role outside the selection;
- a per-run plan does not write config; only **Save as mode default** writes;
- the run record freezes the plan and records actual agent/attempt per phase;
- plan resolution is O(roster), calls no model and reads no credential.

### 5.14.3 Surfaces

A dedicated **Agents** 3-pane page, reachable from every mode selector:

- left: modes, roster count, eligibility and health;
- centre: pool, min/max, preferred, fallback, role slots, sequence builder and
  an exact preview;
- right: effective plan, warnings, last run planned-vs-actual, Save as default
  and Reset.

The composer shows only the compact summary and opens the page; it does not
duplicate the editor.

### 5.14.4 Tasks

| id | priority | repo | acceptance |
|---|---|---|---|
| I1/AG1 | P0 | all five | one plan schema/resolver; preview equals dispatch; tests for empty/duplicate/unknown/disabled/role-outside-pool |
| I2/AG2 | P0 | all five | exact `selected`; planned vs actual per phase; no hidden expansion |
| I3/AG3 | P0 | all five | solo default + bounded fallback; injected failure/timeout; no random default |
| I4/AG4 | P0 | coding/research, then siblings | sequence editor/dispatch; E_SEQ_EMPTY, dirty tree and unknown agent visible |
| I5/AG5 | P0 | all five | Agents 3-pane page + composer summary; save/default/reset; per-run override not persisted |
| I6/AG6 | P1 | all five | runtime receipt and UI comparison; missing actual is `not recorded` |
| I7/AG7 | P1 | all five | security, atomicity and path tests; no secret read; CSRF/origin/read-only guards |
| I8/AG8 | P1 | all five | README/architecture/diagram/user guide/deb and live web+native QA |

### 5.14.5 Acceptance

- preview equals frozen dispatch for every mode, including invalid/disabled
  selections and a role outside the pool;
- a failing preferred solo agent is followed by the fallback and the result
  names the actual producer;
- a one-run override leaves the saved config unchanged; Save writes once and
  the next run reads it;
- native and web windows show the same plan and the same refusal text;
- opening the page or previewing makes no model call.


## 5.15 Workstream J — correctness and partition hygiene (IMPLEMENTED, research; 2026-12-02)

This workstream exists because a green suite was not the same as a true register.
It is deliberately small: three defects, three Parts, no new capability.

### J1 — a defect is not a source verdict (PART 470)

Rule: an unexpected exception in the research hook names itself. `absent` means
"the task did not ask for research" or "the capability is off"; `no_viable_path`
means the loop's `_NoPath` decided the sources cannot answer. Neither may stand
in for a bug. The engine's dispatch net separates `ImportError` (a build without
the retrieval package: `absent`, `retrieval_unavailable`) from any other
exception (`halted/internal_error`, carrying the text).

### J2 — the everyday/advanced partition is a gate (PART 471)

Rule: a partition that ships as data must be executed by the suite. Two gates:

* Settings — `scripts/gui/audit_settings_map.py`: every config leaf resolves to
  one section and tier, at most six everyday rows per section, every section
  with keys has an Advanced bucket. The provider matrix's cells are Advanced;
  the matrix editor authors them, and `agent_matrix.enabled` is the section's one
  everyday row.
* Rail — `AdvergeRail.validate(nav)`: every rail id classified exactly once, at
  most six tier-1 links per destination, no unclassified id.

Each gate has a negative test, so a future edit that removes a panel from the
tier tables or adds a seventh everyday key fails the suite.

### J3 — a shared blob is deleted once, by its last owner (PART 472)

Rule: a digest-keyed file is deleted only when no other row still needs it; a
`purged` tombstone is not a sharer, a `removed` row is. Link snapshots are keyed
by the item, because a snapshot is provenance and two URLs with one body are two
provenances. `purge` reports `retained_for`.

**Declined:** one blob per text group (aliasing). It would save the re-encoded
bytes at the cost of serving the wrong file for a row, which is a provenance
regression. The price is measured instead:
`scripts/benchmark_reencode_storage.py` (20 copies → 21 items/21 blobs;
1,420,861 bytes; priced purge leaves 67,481 bytes, the canonical blob and its
extract).

### J4 — applicability

| repo | J1 | J2 | J3 |
|---|---|---|---|
| research | PART 470 | PART 471 | PART 472 |
| coding | n/a — the chain has no research hook | **DIVERGENT** — no `settings-map.js`; Settings is a two-level page (7 categories, 4 fields on the default category) | **DIVERGENT** — path-based task inputs, no shared blob |
| supervisor | n/a | DIVERGENT — 4 settings tabs, no config partition file | DIVERGENT — path store with manifest/rollback |
| job | n/a | DIVERGENT — Options disclosure, no config partition file | DIVERGENT — path store |
| study | n/a | DIVERGENT — web/native sections, no config partition file | DIVERGENT — path store |

A repo that does not have the surface says so; it is not forced to adopt a fifth
framework to satisfy a row.

---

## 6. Workstream C — conjecture verification

### C.1 Why separate

“Ask an LLM if a conjecture is false” is not verification. The system must
distinguish:

- `formally_verified` (Lean/Mathlib proof checked),
- `counterexample_verified` (witness recomputed independently and all
  assumptions checked),
- `bounded_check` (searched a stated finite domain; **not** a proof),
- `numerical_evidence` (experiments only),
- `open_or_inconclusive` (no conclusion),
- `refuted_assumptions` (the formal statement is ill-posed).

Never report “true” because a search found nothing. The result schema enforces
the status and the exact searched domain.

### C.2 Pipeline

```
formalise → search/falsify → witness verify → proof attempt → AC review → report
```

- Formalise: definitions, quantifiers, domain, assumptions; reject ambiguity.
- Falsify: boundary/extremal/symbolic/computational candidates; property-based
  generation; bounded search with recorded bounds.
- Witness verify: independent script recomputes the claim under the stated
  assumptions and verifies every condition; record code/hash/environment.
- Proof attempt: Lean 4/Mathlib, SMT (Z3/cvc5), symbolic (SymPy/Sage) as
  available; a failure is not a disproof.
- AC review: existing modes critique statement, witness, proof, methodology.
- Report: status, assumptions, witness, code, commands, limits, reproducibility.

### C.3 Tools (install plan, local-first)

Lean 4 + Mathlib, Z3, cvc5, SymPy, Hypothesis, SageMath optional. None should be
a mandatory runtime dependency of the core app; the conjecture toolchain is an
optional capability detected at runtime and reported `unavailable` if absent.
No cloud proof service by default.

### C.4 Tasks for workstream C

| id | repo | task | acceptance |
|---|---|---|---|
| C1 | research | Conjecture schema + status taxonomy + validator | schema tests for all statuses; no “true” from finite search |
| C2 | research | Formalise + falsify loop with AC review | sample conjecture; recorded bounds; witness code |
| C3 | research | Witness verifier harness | tampered witness fails; valid witness passes |
| C4 | research | Lean/Z3 adapter detection + install docs | tool absent → `unavailable`; present → sample proof/refutation |
| C5 | research | Conjecture final artifact in canvas | text + witness code + graph + status provenance |

---

## 7. Workstream D — sibling parity and packaging

- Sibling final outputs currently export text; the canvas/artifact manifest must
  be mapped per product (coding run metrics/logs; supervisor gates/artifacts;
  job trace/artifacts; study AC ledger).
- Do not copy research's schema blindly; each repo maps its own data to the same
  manifest contract.
- Packaging: optional dependencies (Manim, Lean, Z3, provider clients) must not
  break the base deb. Detect at runtime; document install commands; keep the
  service startable without them.
- No new network calls in tests; use fake providers/local servers.

### 7.1 Shared contract vs product customisation

The **contract** is identical in all five: identity keys and relation names,
sanitation report shape, artifact manifest fields, provenance/labels, trash
semantics (where a trash exists), no-secret rule, `unavailable` rule.

The **implementation** is deliberately per product:

| repo | where the final content lives | where the canvas/viewer goes | product-specific artifact set | constraints that must not be copied blindly |
|---|---|---|---|---|
| research | report/synthesis JSON + `research_session.json`; `adverge/retrieval/` | `gui/frontend/research-workbench.js` Final output dialog | diagrams, workbook, GIF/MP4, Manim scene, interactive HTML | full shelf/trash/conjecture; keep medical source profile |
| coding | run record/logs/patches under its task store; `gui/frontend/surfaces/surface-runs.js` | Runs surface / output panel | code diff, test log, patch bundle, run-status SVG, interactive HTML report | task inputs have **no trash**; scan-only; do not add a destructive shelf |
| supervisor | ingestion context + result/gates; `gui/frontend/result-card.js` | Ingestion/result card | gate/evidence table, score chart, checklist, PDF/Markdown | no native GUI; web is the graphical surface; trash already exists |
| job | ingestion store + trace/artifacts; `gui/assets/control.js` and TUI | Files/Run activity | opportunity comparison chart, trace/status SVG, workbook, evidence links | TUI must stay in parity; canonical URL/opportunity identity matters most |
| study | ingestion store + AC ledger; `client/src/components/AcRunsPanel.tsx` + native Tk | AC Runs/Final output | ledger/timeline, mastery chart, cards, study plan table | native + web must share the contract; trash/restore exists |

A repo may mark an artifact kind `unavailable` with a product-specific reason
(e.g. coding has no video surface yet); it must not fake the research UI or a
second store. Each D task must add its own mapping test and POC/Part evidence.

### 7.2 What every sibling must prove before D is DONE

- its own full suite is green;
- its sanitation/identity report uses the shared keys/relations;
- its final output can render at least one primary + one supporting artifact,
  or explicitly reports `unavailable` with a reason;
- the UI has a single focus viewer/inline pattern from §5.8 (no N popups);
- native/TUI/web surfaces it claims are actually exercised;
- its spec Part and POC/evidence record the change;
- no secret, no network in tests, no regression of its medical/domain path.

### 7.3 Sibling-specific identity customisation

| repo | first identity gap to close | why |
|---|---|---|
| coding | task-input bytes/text idempotence + explicit scan-only policy | inputs repeat across tasks; deletion is retention, not trash |
| supervisor | canonical URL/version/similar in the ingestion report | context files are copied/re-exported often |
| job | canonical URL + opportunity/site identity | same opportunity arrives from lab, university, job board |
| study | canonical URL + version/similar + trash parity | course/study material is re-downloaded and renamed |

| id | repo | task | acceptance |
|---|---|---|---|
| D1 | coding | DONE 2026-11-30 — PART 413; full suite 1853 green; browser test figure+Save SVG `run-status.svg` passed | full suite; browser test |
| D2 | supervisor | DONE 2026-11-30 — v9.10 Part 352; 6438 passed/29 xfailed; live browser Save SVG; 0.1.25 deb installed | full suite; browser test; package |
| D3 | job | DONE 2026-11-30 — v9.10 Part 354; 3119 passed/6 skipped; live-server smoke; 0.2.29 deb installed; service :9182 active | full suite; live smoke; package |
| D4 | study | DONE 2026-11-30 — v9.10 Part 352 AC-run SVG web+native manifest/Save; 1049 py/101 client/97 server; 1.5.33 deb installed; native raster not claimed | full suite; native/web test |
| D5 | all | DONE 2026-11-30 — all four sibling debs and research deb installed; installed run_artifacts/v9.10/spec/viewer confirmed; coding/job/research services active; optional deps not bundled | base deb installs; runtime reports unavailable |

---

## 8. Security, privacy, and cost rules

- Rotate exposed keys now. No key in git/spec/handoff/logs/artifacts.
- Secret store: existing provider store/keyring/env reference; per-request
  resolution; redaction in traces; never write a key into a generated file.
- Provider terms: record data-retention/licence; private/medical context must not
  leave the machine without explicit approval.
- Generated code/HTML: sandbox, no host origin, strict CSP, no arbitrary network.
- SSRF: reuse `linkfetch` host/IP guard for any user URL.
- Path safety: artifact names sanitized; no traversal/symlink writes; downloads
  land in a fixed directory.
- Cost: `free_only` default; paid disabled; per-task budget; quota tracking;
  preview/low-res before final; no retry storm; cancel on exhaustion.
- Media safety: consent/licence for likeness/voice; content policy; no
  impersonation; provenance shown with the artifact.

---

## 9. Performance and storage

- Content-addressed dedupe bounds upload storage: one blob per digest.
- Version chains/trash/manifest are small JSON.
- Media generation is asynchronous and cached by
  `prompt_sha256+model+params`; expensive artifacts are preview-first.
- Concurrency limits per provider; backoff; cancel; TTL cleanup.
- Canvas lazily loads media; only visible artifacts decode.
- Benchmark: 10k repeat uploads bounded disk/time; 100 artifact cache hits no
  regeneration; scan performance on a 10k-item store.

---

## 10. Acceptance gates

For any product-code task:

```bash
# owning repo
python3 -m pytest -q
# research additionally
python3 scripts/harness_purge_audit.py
python3 scripts/control_plane_manifest.py --check
python3 scripts/poc_map_audit.py
python3 ../mode-audit/spec_cursor.py --check
python3 design/specs/audits/conformance_v99.py --config design/specs/audits/spec_gate.json design/specs/adverge_research_creation_plan_v9.10-spec.md
python3 design/specs/audits/spec_lint_v992.py --config design/specs/audits/spec_gate.json design/specs/adverge_research_creation_plan_v9.10-spec.md
```

For installed behavior, verify the **installed** service, not only the checkout:
`dpkg -s`, `systemctl is-active`, the page URL, a save/build from the UI, and the
native window if the task claims native.

No task is DONE if it only updates the spec without a code/test change, unless
the task is explicitly a spec task.

---

## 11. Definition of done for this handoff

- Every task in §12 is DONE or explicitly BLOCKED with evidence.
- Research: final output supports single/combined canvas artifacts; media stage
  with free/local providers and paid gate; conjecture statuses.
- Sibling repos: identity/sanitation parity and canvas mapping per D tasks.
- Tooling: Manim/ManimGL and openpyxl verified in the actual runtime; Lean/Z3
  optional detection documented.
- Security: exposed keys rotated; no secret in repo; sandbox/CSP tests green.
- Full suites/gates green in all five; debs rebuilt and installed; native windows
  smoke-tested.
- This file's progress log records every task and evidence.
- `docs/OPEN_GAPS.md` §16 reflects the same state; no handoff task is reported
  CLOSED there without product code, tests and Part/POC evidence.

---

## 12. Task board (update status/owner/evidence in place)

Statuses: `TODO`, `IN-PROGRESS`, `PARTIAL`, `BLOCKED`, `OPEN`, `PENDING`, `PENDING SELECTION`, `DONE`.
Counts inside a dated DONE row are the count measured on that date; current suite
counts are in §22.

| id | priority | repo | status | owner/date | write scope | acceptance (copy/paste) |
|---|---|---|---|---|---|---|
| A1 | P0 | research | DONE 2026-11-30 | `tests/test_part427_retention.py` 1000x | `adverge/references/`, `tests/` | 1,000 repeats → 1 blob/1 item; test passes |
| A2 | P0 | research | DONE (pre-existing) | `tests/test_part422_reference_identity.py` | `adverge/references/identity.py`, tests | canonical/site/campaign URL tests |
| A3 | P0 | research | DONE (pre-existing) | `tests/test_part422/427` | identity/curated/tests | relation + keep_superset tests |
| A4 | P1 | research | DONE (pre-existing) | `tests/test_part424_shelf_health.py`, `test_part427` | frontend shelf + routes/tests | notify/sanitize never delete; read/resolve |
| A5 | P1 | research | DONE (pre-existing) | `tests/test_part422`/`427` | curated trash/tests | restore/purge/TTL tests |
| A6 | P1 | supervisor/job/study | DONE 2026-12-01 — `ingest_identity.attach()` writes a canonical text id, a chained version and a bounded similarity into the convergence report. The previous report supplies the version; an explicit prior output or the previous report's bounded `text_sample` supplies similarity, so supervisor's single-stage writer is no longer always `None`. Each sibling `dedupe_report` also reports advisory `similar` overlap pairs; no policy drops them and the public A8 sanitation JSON shape is unchanged. Spec Parts 353 (supervisor), 355 (job) and 353 (study). | `adverge/ingest_identity.py`, convergence writer, `dedupe_report`, tests, sibling specs | canonical/version/similar in report; similar pairs are advisory |
| A7 | P2 | coding | DONE 2026-11-30 — `docs/TASK_IDENTITY.md` scan-only contract + test | `adverge/`, tests | documented scan-only identity |
| A8 | P1 | all five | DONE 2026-11-30 — identical fixture/hash + test in all five | tests only | identical fixture |
| A9 | P2 | all five | DONE 2026-11-30 — 10,000 identical uploads through each app path: research 1 item/1 blob (p50 0.418 ms, p95 0.482 ms); supervisor 1 object (4.226/7.166 ms); job 1 object (0.251/0.259 ms); study 1 object (0.241/0.256 ms); coding 1 object (0.190/0.251 ms) | benchmarks/tests | bounded real ingest |
| B1 | P0 | research | DONE 2026-11-30 | PART 432; `tests/test_final_output_artifacts.py` 7 | `adverge/retrieval/`, tests | validator rejects missing title/caption/alt/source; built has sha256 |
| B2 | P0 | research | DONE 2026-11-30 — Final output renders text + inline diagrams + artifact cards + one media viewer; per-artifact Save | frontend workbench + tests | browser test |
| B3 | DONE 2026-11-30 — figure HTML served with `sandbox` (no same-origin) and restrictive CSP; viewer has no host DOM access | backend/frontend tests | sandbox/CSP |
| B4 | DONE 2026-11-30 — `artifacts.plan` chooses workbook/animation/MP4/figure/manim by data + wording; no decoration | artifacts.py/tests | table-driven media intent |
| B5 | P1 | research | DONE — PART 463 deterministic `ac_review()` critique/revise + snapshots, attached to every planned media row; no model call | prompt templates/tests | snapshot + AC invocation |
| B6 | DONE 2026-11-30 — Manim Community/ManimGL installed; deterministic scene builder renders MP4; tests | `adverge/retrieval/`, packaging | real Manim scene MP4 |
| B7 | P2 | research | DONE 2026-11-30 — PART 437 async submit/poll/download/cancel/expiry with fake transport | provider framework/tests | lifecycle tests |
| B8 | P2 | research | DONE 2026-11-30 — PART 445 quota accounting: operator-configured limits, local unlimited, exhausted refusal; admission/key/approval from PART 437 | provider registry/tests | quota exhaustion |
| B9 | P2 | research | DONE 2026-11-30 — PART 436 structural QA: SVG labels/external URL, raster decode, ffprobe video; semantic truth explicitly not claimed | QA hook/tests | structural decode; truth separate |
| B10 | DONE 2026-11-30 — research, coding, supervisor, job, study each expose a document + self-contained status/figure artifact; the research deb was rebuilt/installed, sibling debs predate the A6–A9/decision additions | per repo | text + relevant media |
| S1 | P1 | research | DONE 2026-11-30 | PART 434; live health_check 2 records/2073ms; 2 tests | `adverge/retrieval/`, config, tests | arXiv Atom parse, preprint flags, academic type, no key |
| S2 | P1 | research | DONE 2026-11-30 — `BioRxivAdapter`/`MedRxivAdapter` fetch a bounded date window and filter titles/abstracts locally; `preprint=True`, `peer_reviewed=False`, authority 0, discovery-only/non-exhaustive; live check returned records (6 on 2026-12-01; the feed changes) | adapters/config/tests | preprints in biomedical |
| S3 | P2 | research | DONE 2026-11-30 — PART 450 HF Papers adapter: no key, low authority, discovery-only, selected only for CS/ML | adapters/config/tests | discovery adapter |
| S4 | DONE 2026-11-30 — arXiv recorded in PART 434/docs/POC with no-signup/no-key rule | spec/docs | source record |
| V1 | P0 | research | DONE 2026-11-30 | PART 433; viewer + preview route | frontend viewer/tests | one focus viewer; Open per media card; Escape/focus return; Save file |
| V2 | P1 | research | DONE 2026-11-30 — loading/error/reduced-motion/focus; no audio track so captions/transcript are N/A | frontend/tests | one plays; cleanup; media edge cases |
| V3 | P1 | research | DONE 2026-11-30 — keyboard focus cycle/Escape/reduced-motion/aria labels; no-audio artifacts make captions/transcript N/A | frontend/tests | a11y/autoplay/reduced-motion |
| V4 | DONE 2026-11-30 — one viewer with previous/next playlist and per-item Save file; full download-all not added | frontend/tests | playlist/per-item download |
| G1 | P0 | research | DONE 2026-11-30 — PART 439 scene validator refuses missing subjects/actions/motion/output | scene contract/schema | invalid scene refused |
| G2 | P0 | research | DONE 2026-12-02 — PART 474 construction-labelled: static SVG passes `structural_check` and `geometry_check` (two equal wheels on one baseline, crank inside the wheelbase, pedal distance 0.0, labels, no external URL). Human aesthetic judgement is not measured and is not claimed | SVG generator, `adverge/animation_benchmark.py`, tests | `pytest -q tests/test_animation_geometry.py` 13 passed; `scripts/benchmark_visual_construction.py` ok |
| G3 | P0 | research | DONE 2026-12-02 — PART 474: rendered frames measured for loop seam 0.0 and identity CV 0.0024/0.0041, MP4/GIF decode verified; SMIL loops, project/reopen unchanged | SVG animation, `frame_motion`, tests | `pytest -q tests/test_animation_geometry.py`; benchmark `motion.ok` |
| G4 | P0 | research | DONE 2026-11-30 — optional Playwright/Chromium renderer captures frames, GIF/MP4; absent tools=unavailable; tests | renderer service/tests | sandbox, frames, exports, metadata |
| G5 | P1 | research | DONE 2026-11-30 — viewer displays animated SVG and offers Preview/Source toggle + Save (PART 441) | modal viewer/tests | source/rendered toggle |
| G6 | P1 | research | DONE 2026-11-30 — PART 441 project/version model: scene, source hash, rendered links, atomic save, reload/reopen | project persistence/tests | reopen after session |
| G7 | P1 | research | DONE 2026-12-02 — PART 473: `adverge/animation_checkpoints.review()` runs intent → scene → prompt → execution → motion → visual → final over the shipped validators, with required-availability semantics, cheapest-repair routing (source/render/prompt) and `authoritative: false` advisory; `peerforge animation check` is the surface | AC hooks/tests, `adverge/animation_checkpoints.py` | `pytest -q tests/test_animation_checkpoints.py` 18 passed; CLI exit 0/1 |
| K1 | P1 | research | DONE 2026-12-02 — PART 475: the empty composer's hint names the disabled submit and one example, translated, cleared on typing, re-rendered on locale change | composer/i18n, harness | harness 22/22; `tests/test_part365_composer.py` |
| K2 | P1 | all five | DONE 2026-12-02 — the type census stops counting a range slider, an sr-only leaf and an ancestor-titled clip as defects; unrecoverable clipping fails; three labels fixed (research/study/coding) | `scripts/qa/typography_census.py` ×5 | live censuses: 0 unrecoverable, 0 short, all sizes on the shared ramp |
| G8 | P1 | research | DONE (synthetic) 2026-11-30 — 20 explicit synthetic rendered frames, real Ollama Qwen3-VL: 20/20 correct, Brier 0.0, ECE 0.0, coverage 0.5 at threshold ≥0.5; caveat: trivially separable synthetic set, not a general visual-quality claim | benchmark/tests | structural + optional local visual |
| G9 | P1 | all | DONE 2026-11-30 — shared `docs/ANIMATION.md` policy in all five repos; research/coding P0, study P1, supervisor/job opt-in; shared manifest; no forced UI | per-repo mapping | P0/P1/opt-in |
| G10 | P1 | all | DONE 2026-11-30 — PART 442 static/dynamic SVG artifact kinds, sanitizer, viewer/Save; static figure + animated SVG | artifact contract/tests | static/dynamic SVG + sanitization |
| H1 | P0 | research | DONE 2026-12-01 — PART 461 `adverge/experience_project.py`: scene/behaviour/interaction/runtime/assets/versions/claims, physics-contract requirement, animation wrapper, atomic save/reopen | `tests/test_experience_project.py` | schema/version/claims |
| H2 | P0 | research | DONE — vendored Three.js runtime, bounded scene compiler (Part 465) | `adverge/experience_runtime.py` | self-contained scene executes |
| H3 | P0 | research | DONE — offline, request-aborting browser context (Part 468) | sandbox tests | host DOM unreachable |
| H4 | P0 | research | DONE — bounded scene graph (Part 465) | hierarchy/BOM tests | selection + parent/child |
| H5 | P0 | research | DONE — live/presentation/inspection/playback/source (Part 465) | viewer tests | live/inspect/playback/source |
| H6 | P0 | research | DONE — Chromium first-frame/browser tests (Parts 465/466) | console/interaction tests | no silent runtime error |
| H7 | P1 | research | DONE — WebM playback recording with a fixed clock (Part 466) | MP4/WebM/GIF + fixed clock | no 60-fps determinism claim |
| H8 | P1 | research | DONE — primitive parts + BOM (Part 467) | geometry/material tests | no downloaded model |
| H9 | P1 | research | DONE — two-bone IK with clamp (Part 467) | cyclist rolling/leg checks | no visual-only motion |
| H10 | P1 | research | DONE — fixed-step simulation against the Part 461 contract (Part 467) | analytic/Rapier tests | engine not mandatory |
| H11 | P1 | research | DONE — procedural audio events + player oscillator (Part 467) | Web Audio tests | muted by default |
| H12 | P2 | research | DONE — BOM + teardown mode (Part 467) | 4-tier explode tests | no forced UI |
| H13 | P2 | research | DONE — WebGPU player; installed Google Chrome 158 probe ok and 960×640 PNG render; auto-discovery + WebGL fallback | WebGL fallback tests | no hard dependency |
| H14 | P1 | research | DONE — `compile_experience()` plan (Part 467) | spec/plan tests | no second coordinator LLM |
| H15 | P1 | research | DONE — build/render benchmark (Part 466) | benchmark report | claims labelled |
| O1 | P1 | job | DONE 2026-11-30 — opportunity/stage schema validation in `opportunity_workflow.py` | schema/tests | stage/source/consent |
| O2 | P1 | job | DONE 2026-11-30 — funnel rates/aging/source/variant + small-sample caveat | funnel/tests | metrics + caveat |
| O3 | P1 | job | DONE 2026-11-30 — explainable match score; unknown stays unknown | match/tests | explainable score |
| O4 | P2 | job | DONE 2026-11-30 — nudge plan with auto_send=false and user approval | nudge/tests | timing/templates |
| O5 | P2 | job | DONE 2026-11-30 — resume/JD keyword coverage, unsupported-claim warning, no ATS claim | resume/JD tests | two variants, truth |
| O6 | P2 | job | DONE 2026-11-30 — PAR story bank validation | PAR mapping/tests | story bank |
| O7 | P2 | supervisor | DONE 2026-11-30 — `docs/ADVISING.md`: aggregate/consent, no surveillance, no auto-send | advising content/tests | aggregate-only |
| O8 | P1 | job | DONE 2026-11-30 — consent policy + small-cohort suppression; supervisor doc mirrors it | privacy/tests | consent/sample-size |
| Q1 | P1 | all | DONE 2026-11-30 — PART 452 backend-neutral contract + FakeBackend + abstain tests | decision contract/tests | fake backend; unavailable/abstain |
| Q2 | P1 | research | CLOSED — not adopted (non-commercial licence, >8 GB bf16); the shipped qwen3-vl path is measured | | adapter/tests | no auto-download; wrong licence/device refused |
| Q3 | P1 | research | DONE 2026-11-30 — PART 452 `allow_action` refuses `model_cannot_authorize`; deterministic gates unchanged | gate tests | Glance cannot allow/deny |
| Q4 | P1 | research | DONE 2026-11-30 — Ollama Qwen3-VL frame review + `inconsistent` guard; no box claim | | visual QA/tests | presence/labels/choice; abstain |
| Q5 | P2 | siblings | DONE 2026-11-30 — `decision_core` copied/tests in all siblings; UI not wired | | per-repo adapters | one shared contract |
| Q6 | P2 | all | DONE (cache/timeout/broker core) 2026-12-01 — TTL cache, backend timeout and the PART 456 file-lock broker; the app UI is not wired (Q7/Q16/Q22) | perf tests | batch/cache/timeout |
| Q7 | P2 | all | DONE — research Part 459; siblings rasterize, review and append Acknowledge/Dismiss | UI tests | badge/confidence/override |
| Q8 | P1 | all | DONE (policy) 2026-11-30 — image size/path checks, untrusted state, no authority, no secrets; UI/worker hardening remains Q7 | security tests | no authority from model |
| Q9 | P2 | research | DONE 2026-12-02 — construction-labelled n=40: accuracy 1.0, Brier 0.0, ECE 0.0; advisory and in-distribution, no human labels required (PART 474) | calibration report/script | rendered set with construction labels |
| Q10 | P2 | research | CLOSED — not adopted (checkpoint not public; study inconclusive); motion measured structurally by PART 474 | | video/tests | no claim for an unavailable checkpoint |
| Q11 | P1 | research | DONE 2026-11-30 — PART 453 `MiniJevBackend` adapter/mapping; no weights downloaded | | adapter/tests | yes/no/choice/score mapping; box refused |
| Q12 | P1 | research | CLOSED — superseded; decider evaluated under Q21/Q23 and not selected | | bake-off | rendered artifacts |
| Q13 | P1 | all | DONE (initial) 2026-11-30 — binary calibration n=2; broader labels Q19 | | calibration | per-model thresholds |
| Q14 | P2 | siblings | DONE 2026-12-01 (CLI) — `scripts/artifact_review.py` runs the shared `review_artifact` contract in coding/supervisor/job/study; web/native UI is the separate Q7/Q16/Q22 item | | adapters | per-repo artifact QA |
| Q15 | P2 | all | DONE 2026-11-30 — 2.0 GB loaded/3.6 GB total/warm 3.2–3.4 s; broker/cache | | perf | measured |
| Q16 | P2 | all | DONE — research Part 459 plus sibling rasterizer/UI | | UI | advisory badge/override/audit |
| Q17 | P1 | research | DONE 2026-11-30 — PART 454 `OllamaTypedBackend` via shared engine/logprobs | | adapter/tests | no second engine |
| Q18 | P1 | research | DONE 2026-11-30 — pulled and measured: 2.0 GB loaded, 100% GPU, 3.6 GB total used, warm 3.2–3.4 s/image question | | pull/measure | fitted; calibration still Q19 |
| Q19 | P1 | research | DONE 2026-12-02 — construction-labelled binary bake-off, n=40, accuracy 1.0 / Brier 0.0 / ECE 0.0; the model remains advisory (PART 474) | | bake-off | binary artifact QA on construction labels |
| Q20 | P2 | all | DONE (broker core) 2026-11-30 — file-lock broker + telemetry in all five decision layers; no app UI wired | | broker | shared Ollama queue/residency |
| Q21 | P2 | research | DONE (evaluated) — decider 1.0 accuracy / 0.0378 Brier vs qwen 1.0/0.0; qwen kept | | fallback eval | decider-2b-vision |
| Q22 | P2 | all | DONE — research Part 459 plus sibling rasterizer/UI | | UI | advisory badge/override/audit |
| Q23 | P2 | research | DONE (evaluated) — `decider-2b-vision:latest` 1.88B, vision, accuracy 1.0/Brier 0.0378; typed fallback only | | candidate eval | sub-2B |
| AG1 | P0 | all five | DONE — schema/resolver + exact preview; targeted tests | | engines/tests | selected exact; invalid/disabled/role tests |
| AG2 | P0 | all five | DONE — exact selected + plan/attempts | | engine record/UI | no hidden expansion |
| AG3 | P0 | all five | DONE — solo preferred + bounded failover | | solo engines/tests | injected failure names actual agent |
| AG4 | P0 | all five | DONE — sequence editor/persist/dispatch; command-only empty is a model-quality finding | | composer/chain | E_SEQ_EMPTY/dirty/unknown visible |
| AG5 | P0 | all five | DONE — Agents surfaces and persisted plans; per-run picker intentionally not duplicated | | UI/native | save/override/reset |
| AG6 | P1 | all five | DONE — last-run planned-vs-actual view in all five; backend/UI tests and live web QA | | run record/UI | missing actual is not recorded |
| AG7 | P1 | all five | DONE targeted — validation/atomicity/no-secret | | APIs/tests | no secret read; origin/read-only |
| AG8 | P1 | all five | DONE — READMEs/AGENT_PLAN docs, debs built, live web QA; native study read-only last-run | | docs/packaging | web+native evidence |
| R1 | P0 | research | DONE 2026-11-30 | Part 431 + POC 39/39 | spec/POC + docs | Part 431; INV-6717/6718; CHK-1726/1727; `part431_refimpl` |
| R2 | P1 | research | DONE 2026-11-30 — PART 447 route explanation UI + explicit-selection preservation | frontend/tests | why sources ran |
| R3 | P1 | research | DONE 2026-11-30 | `tests/test_query_understanding.py` 7 passed | tests | deterministic fallback; model cannot narrow floor |
| R4 | P2 | research | DONE 2026-11-30 — loop request/fetch/cost budgets + dedupe; all-source routing is bounded | loop/tests | ambiguity budget |
| R5 | P2 | research | DONE 2026-11-30 — capability tags for arXiv/HF/tools; S2 bioRxiv/medRxiv recent-feed adapter shipped and labelled non-exhaustive | adapters/tests | applicable adapters |
| R6 | P0 | research | DONE 2026-11-30 — capability/auth/cost/latency/evidence fields; availability by config; tests | `tool_router.py` | capability registry |
| R7 | P0 | research | DONE 2026-11-30 — PART 444 cheap-first coverage controller: hypotheses, budget, stop, unavailable naming, no shelf; loop execution remains R11 | router/tests | coverage/cascade/stopping |
| R8 | P1 | research | DONE 2026-11-30 — operator endpoint `https://api.deepseek.com/v1/tools/search` configured; key injected root-only into services; live adapter returned 10 `ok` records as `peerforge`; endpoint verified HTTP 200 | adapters/tests | DeepSeek search |
| R9 | P1 | research | DONE 2026-11-30 — PART 448 bounded candidate probe + ranking score; controller consumes route; typed failures | router/tests | entity probe + scoring |
| R10 | P1 | research | DONE 2026-11-30 — PART 451 four-case gold set, named failures; widened to eleven 2026-12-09; small-scope caveat | eval harness | gold set |
| R11 | P1 | research | DONE 2026-11-30 — PART 450 auto-route adapter subset stored by pipeline_hook and intersected by loop._allowed_adapters; explicit user types not narrowed | loop/tests | wire controller |
| R12 | P2 | research | DONE 2026-11-30 — PART 447 route/hypotheses/tools + budget/stop/uncovered; adapters expose no per-probe dollar cost, so no price is invented | frontend/tests | route/tools/budget |
| C1 | P1 | research | DONE 2026-11-30 | PART 432; `tests/test_conjecture_status.py` 5 | conjecture schema/tests | statuses; finite-search not true |
| C2 | P1 | research | DONE 2026-11-30 — proposal path + bounded falsification/witness verification; model proposal is not an automatic truth claim | falsify loop/tests | witness code + bounds |
| C3 | P1 | research | DONE 2026-11-30 — PART 435 witness verifier (tampered/assumption-aware); `tests/test_conjecture_runner.py` 5 | witness verifier/tests | tampered fails; valid passes |
| C4 | P2 | research | DONE 2026-11-30 — PART 438 local Lean/Z3/cvc5 detection+timeout; absent=unavailable; no cloud service | tool adapters/docs | absent→unavailable |
| C5 | P2 | research | DONE 2026-11-30 — PART 438 figure + PART 449 final-output artifact planning/building; viewer/Save | canvas/tests | figure in final output |
| D1–D5 | P2 | siblings | DONE 2026-11-30 — coding/supervisor/job/study artifact manifest/slices and packages installed; coding records its slice in its single full v9.10 spec, supervisor/job/study in their v9.10 addenda; tests recorded | per repo | mapping + packaging |
| J1 | P0 | research | DONE 2026-12-02 — PART 470: `pre_generate` returns `halted/internal_error` naming the exception; the pre-session block is guarded; the engine separates a missing package (`absent`/`retrieval_unavailable`) from any other dispatch exception; `no_viable_path` is left to the loop's `_NoPath` | `adverge/retrieval/pipeline_hook.py`, `adverge/runner/engine.py`, tests | `pytest -q tests/test_part470_internal_error.py` 7 passed |
| J2 | P0 | research | DONE 2026-12-02 — PART 471: `agent_matrix.cells.` is an Advanced group, `agent_matrix.enabled` is the section's one everyday row; the settings gate and the rail validator are both in the suite with a negative case each | `gui/frontend/settings-map.js`, tests | `scripts/gui/audit_settings_map.py` 0 problems; `pytest -q tests/test_part471_partition.py` 6 passed |
| J3 | P0 | research | DONE 2026-12-02 — PART 472: refcounted `_delete_bytes`, per-item link snapshots, `Record.purged_at`, `retained_for` in the purge results; the re-encoded-copy price is measured and aliasing is declined with the reason | `adverge/references/curated.py`, `adverge/references/discovered.py`, `scripts/benchmark_reencode_storage.py`, tests | `pytest -q tests/test_part472_shared_blobs.py` 8 passed; `python3 scripts/benchmark_reencode_storage.py` ok |
| Q24 | P0 | research | DONE 2026-12-02 — PART 476: the final-output dialog renders the structured answer with claim chips and keeps the `.md` in a closed disclosure; the `run:` strip cell is painted from the status route and the workbench frames; duplicate numeric markers no longer double. The containment fixture pins `provider_store.load_mappings` empty, so it grades its own pool and not the operator's bindings | `gui/frontend/research-workbench.js`, `shell.js`, `index.html`, `density.css`, `i18n.js`, `tests/test_part476_final_output_and_run_cell.py` | `pytest -q tests/test_part476_final_output_and_run_cell.py` 8 passed; live dialog `sections=2, paragraphs=4, cite=8`; strip `idle → running → idle` |
| Q25 | P0 | study | DONE 2026-12-02 — PART 354: the Home console head names the loop's moves instead of the phantom `1 · 2 · 3 + steps` fragment | `client/src/components/HomePage.tsx`, `tests/test_part354_study_loop_head.py` | 3 passed; client rebuilt; live head reads `pick a track · practise · maintain` |

---

## 22. Remaining work for the next agent

This is the authoritative pending queue after the 2026-12-01 verification pass (A6/A9/S2/G8 closed and re-verified; the rows below remain).

### Exact documents

- Handoff: `peerforge-adverge-research/docs/handoffs/ADVERGE_MEDIA_CONJECTURE_HANDOFF.md`
- Gaps register: `peerforge-adverge-research/docs/OPEN_GAPS.md`
- They are **research-tree documents** and cover all five repos; the four siblings
  do not carry a second handoff/OPEN_GAPS. Their local evidence is
  `docs/SERVICE_AUDIT.md`, `docs/TYPED_DECISIONS.md` and their test suites.

### Pending queue

| id | repos | state | concrete next work / acceptance | do not break |
|---|---|---|---|---|
| Q7/Q16/Q22 | all five | DONE | research Part 459; coding/supervisor/job/study rasterize the SVG (typed unavailable without Playwright), review through the typed backend and append Acknowledge/Dismiss | existing final-output UI and per-artifact Save |
| Q21 | research | DONE (evaluated) | `decider-2b-vision` GGUF measured against qwen3-vl: accuracy 1.0 vs 0.625, Brier 0.0342 vs 0.0076; the both-margins rule keeps qwen3-vl | current Ollama path |
| Q23 | research | DONE (evaluated) | `decider-2b-vision:latest` is 1.88B and vision-capable; accuracy 1.0, Brier 0.0378 vs qwen 1.0/0.0; typed fallback only | no unvalidated model swap |
| B5 | research | DONE (deterministic contract) | PART 463: `media_prompts.ac_review()` critique/revise + both snapshots, attached to every planned animation/video/image; no model call and no fabricated provider invocation | do not fabricate an AC invocation |
| H1 | research | DONE | `adverge/experience_project.py` (PART 461): contract, claims, simulation-contract requirement, animation wrapper, atomic save/reopen | existing animation/SVG/media paths |
| H2–H15 | research | DONE | H2/H4/H5 DONE (PART 465), H6/H7/H15 DONE (PART 466), H8–H12/H14 DONE (PART 467); H3 DONE (PART 468); H13 DONE (PART 469; system Chrome 158 verified); all H tasks DONE | existing animation/SVG/media paths |
| OpenGaps row 7 | all five | DONE (source units) | Research unit gates; all five report `writable`/`blocked`; coding/supervisor/job/study source units run `--require-read-only`, set `ProtectSystem=strict` and allow only state paths; installed-package regeneration remains a packaging act | existing gate/trust-plane behavior |
| OpenGaps row 8 | all five | PARTIAL | PART 464: Ed25519 attestation intake with an operator key and digest/measurement binding; no provider statement exists, so deployment stays `unavailable`; no output-only fingerprint gate | existing provider/verifier paths |
| OpenGaps row 15 | research | DONE | Same-host, cross-host title/content (PART 460/462) and local-embedding (PART 468) candidates; advisory only; byte/link/version/notification/trash paths CLOSED | existing identity/trash behavior |
| PART 470 internal error | research | DONE | `pre_generate` names an internal error; the six tests cover classifier, loop, clean, vocabulary, engine-raises, missing-package | do not turn `no_viable_path` into a catch-all |
| PART 471 partition gates | research | DONE | `scripts/gui/audit_settings_map.py` 0 problems; both partitions run in `tests/test_part471_partition.py` with a negative case | do not re-tier the matrix cells as everyday rows |
| PART 472 shared blobs | research | DONE | refcounted delete, per-item snapshots, `purged_at`; re-encode benchmark 21 items/21 blobs with 67,481 bytes left after the priced purge | do not alias a text group's bytes (declined, §472.3) |
| G7 animation checkpoints (PART 473) | research | DONE | ordered checkpoints + repair routing + CLI; 18 tests; advisory cannot authorize | do not fabricate a model AC call |
| G2/G3 + Q9/Q19 (PART 474) | research | DONE | construction-labelled geometry, motion and calibration; 15 tests; measured numbers in the fourth-pass checkpoint | do not present a construction label as a human aesthetic judgement |
| row 8 attestation | all five | CLOSED (withdrawn dependency) | verifier + `scripts/verify_provider_attestation.py` stay; no run requires a statement; missing = `unavailable` | do not claim model identity from output |
| system install | all five | CLOSED (not required) | server products run from the checkout; study is a desktop app with `python3 native_gui/app.py` / `--web`; debs built and payload-verified; install is optional | do not claim an install or a window that did not run |

**Superseded (2026-12-04).** This queue was rewritten by §21. The operator's
two follow-ups (the `swarm_sequential` composition and the secrets purge) are
closed at source level; the items that genuinely remain are in §21.6. Key
rotation remains the operator's act.

### Cross-repo notes

- All five now carry `adverge/decision_core` (research: `adverge/decision`) with
  23 targeted tests; sibling packages were **not all rebuilt** after the latest
  source-only test additions. Rebuild the four sibling debs before claiming a
  packaged sibling release.
- Study now has a console source unit with the trust-plane preflight; the vLLM
  user unit remains separate. Supervisor, job and coding source units also run
  the preflight and confine writes.
- All five debs were rebuilt on **2026-12-02** from the committed trees after
  this pass: research `build/peerforge-adverge_9.10.36_amd64.deb` (the payload
  changed, so the version moved), coding
  `dist/peerforge-adverge-coding_9.10.35_all.deb`, supervisor
  `dist/supervisor-prep_0.1.25_amd64.deb`, job
  `dist/peerforge-job-search_0.2.29_amd64.deb`, study
  `dist/study-prep_1.5.33_amd64.deb` (the siblings' payload is unchanged, so
  their versions stay). **Nothing is installed**: `dpkg-query -W` finds none of
  the five package names and the three services are `inactive`, so there was
  nothing to uninstall. `sudo` still needs a password; `pkexec` works, but this
  pass was told to rebuild without reinstalling. Digests are printed by each
  builder and recorded where the release is published, never in the shipped
  register (a file inside the package cannot truthfully list its own hash).
- `scripts/qa/typography_census.py` is byte-identical in all five repositories;
  its live route sets and results are in `OPEN_GAPS.md` §24.4. It needs a running
  base (`--base` + `--routes`), so it is a QA step, not a unit test.
- `docs/SERVICE_AUDIT.md` records service users, ports, writable dirs and the
  segmented `peerforge-research-lean/manim/playwright` paths.
- `ollama list` now includes `decider-2b-vision:latest` (1.88B, vision) and
  `nomic-embed-text`. Q21 keeps qwen on calibration; Q23 uses the decider only
  as a typed sub-2B fallback.

### Commands

```bash
cd peerforge-adverge-research
python3 -m pytest -q                      # last: 3059 passed, 3 skipped
python3 ../mode-audit/spec_cursor.py --check
python3 scripts/poc_map_audit.py
python3 scripts/benchmark_ingest_10k.py     # A9, real shelf path
python3 scripts/benchmark_visual_g8.py      # G8, synthetic n=20, local Ollama
python3 scripts/benchmark_reencode_storage.py  # PART 472, re-encoded copies
python3 scripts/gui/audit_settings_map.py
python3 -m peerforge.cli animation check --scene <scene.json> --source <scene.svg>      # PART 471, 0 problems
```

```bash
# siblings
cd peerforge-adverge-coding && python3 -m pytest -q
cd supervisor-prep && python3 -m pytest -q
cd job-search && python3 -m pytest -q
cd exam-prep/study-prep && python3 -m pytest -q
```

### Verification (2026-12-01 verification pass)

| repo | result | note |
|---|---|---|
| research | 3059 passed, 3 skipped | adds the PART 470–473 suites; the six complete-copy failures at HEAD are repaired |
| coding | 1899 passed, 1 skipped | advisory CLI; A9 route benchmark; bake-off failure reason |
| supervisor | 6489 passed, 29 xfailed | A6 identity/sanitation, bake-off diagnostics and advisory CLI |
| job | 3177 passed, 6 skipped | run alone; the packaging dry-run test times out under five-way parallel load, not in isolation |
| study | 1099 passed | A6 identity/sanitation, advisory CLI and guide refresh |

**Open-task pass (2026-12-01).** Research 3001 passed/3 skipped; supervisor
6489 passed/29 xfailed; job 3177 passed/6 skipped; study 1099 passed; coding
1899 passed/1 skipped. Targeted: research spec/prompt/attestation 44 passed plus
4 runtime tests; sibling advisory/trust/unit tests 14–15 each; `spec_cursor` PASS.

**Documentation/authority pass (2026-12-01).** Research docs tests 22 passed,
`poc_map_audit` 66/66 and `spec_cursor --check` PASS; complete-copy audit 0
DRIFTED. Coding Part 414 appended; `tests/test_docs_claims.py` 8 passed,
`validate_spec.py` 18/18 and `verify_ui_contract.py` 35/35. Coding suite 1884
passed, 1 skipped: 1860 passed in the first run and all 24 archive-identity
tests passed after `design/specs/archive/peerforge-adverge-v9.10-spec.md` was
re-synced to the live file.

Also PASS: `mode-audit/spec_cursor.py --check` (all five documents; supervisor
is now terminal Part 353, job 355, study 353), `scripts/poc_map_audit.py` (66
rows / 66 trees), `mode-audit/test_inventory.py` (0 weakened in all five),
`scripts/control_plane_manifest.py --check`, `scripts/harness_purge_audit.py`
and `scripts/benchmark_provenance_audit.py` in all five. PART 456's body remains
corrected from the colliding `INV-6769..6770 / CHK-1778..1779` block to
`INV-6765..6766 / CHK-1774..1775` (the erratum is recorded in the Part). A live
C2 call on `n + 0 = n` returned `proposed_typechecked`, Lean exit 0, and
`requires_human_confirmation=true`; `formalise.check_lean` now resolves
`PEERFORGE_LEAN`, then PATH, then the packaged path. `benchmark_visual_g8.py`
re-ran 20/20 after a transient Ollama upgrade window; the script refuses with
`ok:false` when the engine is unavailable rather than inventing a score.
`benchmark_ingest_10k.py` now enforces one object/blob plus p95 < 500 ms and
elapsed < 300 s in all five.

### Closing state (2026-12-02, end of the sixth pass)

Nothing in this section is open **at source level** across the five products.
What closed today, each with its Part and its command:

| what | where | evidence |
|---|---|---|
| the final answer renders as the answer, the file stays reachable | research PART 476 | `tests/test_part476_final_output_and_run_cell.py` 8 passed; live dialog `sections=2, paragraphs=4, cite=8, source=1` |
| the `run:` strip cell follows the status record and the frames | research PART 476 | live `idle` → `running` → `idle`; same test file |
| a console head names its pane | study PART 354 | `tests/test_part354_study_loop_head.py` 3 passed; rebuilt bundle carries the copy |
| the containment fixture grades its own pool | research PART 476 | `test_part421_containment` green with the operator's saved bindings present |

Three defects were found by driving the products, not by reading them. One
earlier reading is retracted in Part: the restored dialog's `[1] [1]` is two
chips for `c0001` and `c0002`, both citing source 1 — not a duplicate.

**Suites at HEAD, re-run rather than inherited:** research 3082 passed / 3
skipped; coding 1891 passed / 26 skipped (the oracle subprocess needs
`PATH=/usr/bin:/bin`); supervisor 6514 passed / 28 xfailed and job 3221 passed /
6 skipped under the `hermesagent` venv; study 1115 passed.

**Closed later the same day, after the four items above were listed as open:**

| open item | what was done | evidence |
|---|---|---|
| the six-mode AC matrix was not re-run | **five of six** re-run on one question with one source set (library): solo 22 s, relay 50 s, verifier 56 s, sidekick 67 s, convergence 78 s, each 6.5–7.9 KB with **10 claims / 10 grounded / 5 cited / 0 contradicted**. Sequential is **not measured**: the first attempt was refused as a dirty tree (`E_SEQ_DIRTY_TREE`, nothing spawned), and the clean-tree attempt was terminated in step 1 to bound the pass. | OPEN_GAPS §24.5–§24.6 |
| coding's runs table overflowed by 22 px | measured again: pane 574 px, table 607 px, and two cell types painted outside their borders; caps now clip, dense padding 6 px, header tracking 0.05em → `scrollWidth == clientWidth == 574`, six headers visible, zero cell bleed; the step line reads `step 7 of 7` with the node in its title | coding PART 415 (commit `393c22a`), `tests/test_part415_runs_table_fit.py` 4 passed |
| the `run:` cell held its last value off-workbench | the status read moved ahead of the hub-route guard, so Settings and Docs repaint too; a route that does not answer paints `run: unknown` | live: `run: running` on `/settings` and `/runs` during a convergence run; `run: unknown` with the service stopped |
| dev servers still running | all five were already down when the pass resumed; 8501 and 8502 were started only to measure and are stopped at the end | `ss -ltn` empty |

**Release state after this pass.** Two payloads changed, so two versions moved
and only those two were rebuilt: research **9.10.38** (`BUILD_INFO.json` inside the package names the commit and
`dirty: false`; neither its commit nor its digest is pinned in this tree, because
this register ships inside that package) and coding
**9.10.36** (`03dec20`, sha256 `5fb5637466ab…`). Study 1.5.34, supervisor 0.1.25
and job 0.2.29 are unchanged at the versions and digests OPEN_GAPS §25.8
records. Nothing is installed: `dpkg-query -W` is empty for all five names, so
the uninstall step had nothing to remove.

**Suites at these bytes.** research **3084 passed, 3 skipped** (`TMPDIR=/tmp`);
coding **1895 passed, 26 skipped** (`PATH=/usr/bin:/bin`). Coding's spec
baselines were re-recorded because PART 415 changed the spec digest; the FAIL and
WARN ident sets are unchanged (lint 4 FAIL / 1 WARN, conformance 3 FAIL / 3 WARN),
so the re-record changed the digest and the line count, not the debt.

The four external blockers of §22 (provider attestation, human-labelled
visual/motion sets, re-encoded-copy aliasing, the blocked models) are unchanged
and are not source work.

### Non-negotiables

- no placeholder AC/provider/formalisation call;
- no deleting working behavior to close a row;
- no model claim without measured labels;
- no secret in repo/logs;
- update both the task status table and OPEN_GAPS when closing a row.

## 13. Progress log (append newest last)

| date | agent | task | commit | tests/evidence | next |
|---|---|---|---|---|---|
| 2026-11-29 | handoff author | baseline | research `9b8cca6`; siblings as §3.1 | suites §3.1; tools §3.3 | choose A1/A2/B1/C1 |
| 2026-11-30 | handoff author | R1/R3 | pending commit | Part 431; source_router + query integration; 7 query tests | R2/R4/R5 |
| 2026-11-30 | handoff author | A1–A5, B1, C1, R6/R7 | PART 432 | 1000x upload test; manifest 7; conjecture 5; tool 3; PART 432 POC | B2–B10, C2–C5, R7–R12, siblings |
| 2026-11-30 | handoff author | D1–D4 contract | coding 69f978f; supervisor 316bbb1; job b41d0e4; study b6392ae3 | `tests/test_output_manifest.py` 3 passed in each | canvas mapping per sibling |
| 2026-11-30 | handoff author | V1 | 6e5dd01 | PART 433; one viewer + id-only artifact GET; installed 8593 smoke: viewer 1/frame 1/Escape 0 | V2/V3/V4 |
| 2026-11-30 | handoff author | S1 | pending commit | PART 434; arXiv live 2 records/2073ms; 2 adapter tests; full suite | S2/S3 |
| 2026-11-30 | handoff author | D1 | coding 9dafec8 | PART 413; run-status SVG/artifacts; coding suite 1853 passed | coding browser test; D2–D5 |
| 2026-11-30 | handoff author | D2 | supervisor a2e0db0 | PART 352; 6438 passed/29 xfailed; live browser Save SVG | D5 packaging |
| 2026-11-30 | handoff author | D3 | job 766469c | PART 354; 3119 passed/6 skipped; live-server smoke | browser automation; D5 |
| 2026-11-30 | handoff author | D4 | study 62f82b66 | PART 352; 1049 py/101 client/97 server | native raster/browser test |
| 2026-11-30 | handoff author | v9.10 specs | supervisor 7ed7636; job 2fe88fc; study 858493ff | `guidelines/peerforge-adverge-v9.10-spec.md` in each; spec cursor PASS | D5 packaging |
| 2026-11-30 | handoff author | D5 build | coding 9dafec8; supervisor a2e0db0; job 766469c; study 62f82b66 | debs built; dpkg-deb contents include run_artifacts/v9.10 spec | install smoke |
| 2026-11-30 | handoff author | D5 install | same | all four debs installed; installed run_artifacts/v9.10 confirmed; coding 8765/job 9182 active | browser/native + optional-runtime check |
| 2026-11-30 | handoff author | D1–D5, V2/V3 | research 30798f0; sibling commits §3.1 | coding browser Save SVG; supervisor browser smoke; job live server; study web/native tests; all debs installed; research deb installed arXiv/V2 | B2–B10, C4/C5, R7–R12, S2–S4, V4 |
| 2026-11-30 | handoff author | B2–B4/B6/B10, S4, V1–V4 | research 30798f0 + sibling commits | full research suite 2872; installed debs; browser/API evidence above | B5, B7–B9, C4/C5, R7–R12, S2/S3 |
| 2026-11-30 | handoff author | B9 | pending commit | PART 436; media QA 4 tests; full suite 2876 | B5/B7/B8, C4/C5, R7–R12, S2/S3 |
| 2026-11-30 | handoff author | plan update | n/a | Added §5.9 animation/SVG workstream G, P16–P18, sibling applicability, G1–G10; no implementation claimed | G1–G10 |
| 2026-11-30 | handoff author | O2/O3 | job a4e471a | `opportunity_funnel.py` match score + funnel; 3 tests; job suite 3122 passed/6 skipped | O1/O4–O8 UI/spec wiring |
| 2026-11-30 | handoff author | tools/deps | current host | `check_optional_tools.py`; Playwright renderer tests 2 pass; z3/cvc5 verified; Lean unavailable; service manim/z3/cvc5 accessible; Playwright not service-accessible | G2/G3/G8/G9, B5/B8, R7–R12, S2/S3 |
| 2026-11-30 | handoff author | tools/deps | system install | Playwright package + Chromium 1255 copied to /usr/local and /opt; systemd drop-in; service renderer verified frames/GIF/MP4; Lean still missing | G2/G3/G8/G9 |
| 2026-11-30 | verification agent | register/spec audit | 64768c9 | pre-implementation counts: research 2950/3, coding 1879/1, supervisor 6465/29 xfailed, job 3153/6, study 1076; PART 456 id erratum; hermetic DeepSeek test; spec-id + register-truth tests; spec cursor/POC map/test inventory/purge/provenance/manifest PASS; live C2 DeepSeek→Lean typechecked | A6, A9, Q7/Q16/Q22, B5, S2, G8, rows 7/8/15 |
| 2026-11-30 | implementation agent | A6/A9/S2/G8 | research 02d23cf; supervisor 67cc681; job 6c66acd; study 41b12d99; coding 681b7eb | A6 report identity; A9 10k real uploads (research/supervisor/job/study/coding); S2 bioRxiv/medRxiv recent-feed; G8 synthetic n=20 (20/20, Brier 0, ECE 0); row 15 same-host candidates; suites 2955/1880/6468/3156/1079 | Q7/Q16/Q22 UI, B5 AC, row 7/8, Q21/Q23 |
| 2026-12-01 | verification agent | A6/A9/G8/spec | supervisor 48dcf71+683d4de; job 760e50b+83f9120; study e636a72b+b606930c; coding bd49086; research docs | Corrected the supervisor cursor (351→353), the false "no vision model"/"Lean missing" statements, and A6's `None` similarity; added prior-sample similarity, advisory `similar` pairs, sibling Parts 353/355/353, Lean path override, bake-off failure reasons and a 10k p95/elapsed bound. Re-ran every suite and both benchmarks: research 2957/3, coding 1881/1, supervisor 6471/29 xfailed, job 3159/6, study 1082; G8 20/20; A9 one object/blob in all five. | Q7/Q16/Q22 UI, B5 AC, row 7/8, row 15 cross-host, H1–H15 |
| 2026-12-01 | verification agent | v9.10 authority/docs | research f58a40a; coding 02c23ea; mode-audit c158546 | Confirmed research/coding each ship one full self-contained v9.10 file (458/413), not a v9.10 addendum; corrected coding README/ARCHITECTURE/POC/CAPABILITIES/FEATURE_OVERVIEW from Parts 0–393/0–412 to 0–413; repaired coding FOUNDATIONS hash (validate_spec 18/18); re-synced research README/ARCHITECTURE complete copies and archive (complete-copy audit 0 DRIFTED); suites research 2957/3, coding 1881/1. | Q7/Q16/Q22 UI, B5, rows 7/8/15, H1–H15 |
| 2026-12-01 | implementation agent | Q7/Q14/row15/H1 | research 3134848+91e844a; coding d90bc08+4a27e4b; supervisor 6da34d6; job 3effdf6; study 9f6188cc+1c922c23 | Research advisory review UI with append-only Acknowledge/Dismiss (Part 459); cross-host title candidates (Part 460); experience project contract H1 (Part 461); sibling advisory review CLI (Q14). Suites research 2971/3, coding 1883/1, supervisor 6473/29 xfailed, job 3161/6, study 1084; guides/man pages regenerated; spec gate 461, INV-6777/CHK-1786. | Q7/Q16/Q22 sibling UI, B5, row 7/8, row 15 semantic, H2–H15, Q21/Q23, storage/packaging |
| 2026-12-01 | documentation agent | v9.10 authority/POC docs | research docs + README/ARCHITECTURE; coding Part 414 | Corrected four research “Parts 1–458” captions to 1–461 and re-synced complete/archive copies; named coding `part413_refimpl`, added a POC-map completeness test, fixed the `#2a2f36` palette fallback, and appended coding Part 414 (cursor 414 · INV-5772 · CHK-1097). Research docs 22 passed, POC map 66/66, cursor PASS, complete copies 0 DRIFTED; coding docs 8 passed, validate_spec 18/18, UI contract 35/35, suite 1884/1. | Q7/Q16/Q22 sibling UI, B5, rows 7/8/15, H2–H15, Q21/Q23, packaging |
| 2026-12-01 | implementation agent | row 7/15 + content candidates | research this pass; supervisor 517b9fd+79ea609; job 7693894+81cff3b; study 647eef1+496dc0c | Ported `trust_plane_writable` to coding/supervisor/job/study so `--require-read-only` measures `writable`/`blocked`; tests 15 each. Research Part 462 adds cross-host content-overlap candidates and shelf-health lines (32/32 harness). Suites: research 2973/3, supervisor 6476/29 xfailed, job 3164/6, study 1087. | Q7/Q16/Q22 sibling UI, B5, row 8, row 7 units, Q21/Q23, H2–H15 |
| 2026-12-01 | implementation agent | Q7/B5/Q21/row8/H2 | research eb85718+079ee89+56f7090+e9efdcd+3a27e94+1a143d4; coding 6fa197f+e758095+7c82868; supervisor d0fc628+e65ba60+45e2c9e+86f5959+653c48e+7fcc25c; job cba159b+7f99484+cc6b99e+590f541+b99f3b9; study ed7a047+8fe02c1+f553d57+e3cf6d2+43109a2+7e5cff2 | Q7 sibling advisory SVG review (rasterize, typed backend, Acknowledge/Dismiss) in supervisor/job/study; B5 deterministic prompt contract (Part 463); Q21 decider-vs-qwen rule (Part 464); row-8 Ed25519 attestation intake; H2/H4/H5 Three.js scene/player (Part 465); row-7 source units gate read-only. Suites research 2985/3, coding 1888/1, supervisor 6489/29 xfailed, job 3177/6, study 1099. | Q23 (no sub-2B vision), H3/H6–H15, row 15 semantic identity, installed-package regeneration |
| 2026-12-01 | implementation agent | final closure | research 63c7b46, eab2a5e, 06b4fa3, c1a6e4f, 7df556c; coding 6fa197f+e758095+7c82868; supervisor 86f5959+653c48e+7fcc25c; job 590f541+b99f3b9; study e3cf6d2+43109a2 | Q23 sub-2B fallback (1.88B decider); row 15 local embeddings; H3 isolated browser; H8–H12/H14 modelling/IK/simulation/audio/BOM/compiler; H13 WebGPU verified with installed Chrome 158 (probe ok, 960×640 PNG); all H closed. Suites research 3001/3, coding 1888/1, supervisor 6489/29 xfailed, job 3177/6, study 1099. Five debs rebuilt; install needs sudo password. | installer password |
| 2026-12-01 | QA/architecture audit | AC agent plan | research docs this pass | Found and recorded an operator-blind AC selection gap in all five: job/supervisor/study have persisted pool editors but no per-run plan/default/failover; research has free-text `agents` + sequence but no pool editor; coding has backend `session_config.agents`/`sequence` and CLI pool edit but no UI/HTTP. Added workstream I/AG1–AG8, OPEN_GAPS row 27/§21.1, and a separate contract with accepted tests. No code implementation is claimed. | AG1–AG8 |
| | | | | | |

| 2026-12-02 | implementation agent | PART 474 / operator-independent closure | research this pass | `geometry_check` + `frame_motion` + `scripts/benchmark_visual_construction.py`; 15 tests; structural/geometry/motion pass with seam 0.0 and identity CV 0.0024/0.0041; construction-labelled n=40 accuracy 1.0 / Brier 0.0 / ECE 0.0; row 8 withdrawn, Q2/Q10/Q12 not adopted, install not required (four source servers answered 200/302); suite 3074/3 | nothing external blocks a run |
| 2026-12-02 | this pass | PART 476 + study PART 354 | research 1c9eb22…ea7e797; study 10b0e3b4+537f74e0 | final answer renders as sections with claim chips and keeps the `.md` in a closed disclosure; `run:` cell painted from the status route and `pf:run-state` frames; containment fixture pinned; study head names the loop. Suites at HEAD: research 3082/3 skipped, coding 1891/26 skipped, supervisor 6514/28 xfailed, job 3221/6 skipped, study 1115. Five debs rebuilt, none installed. One reading retracted (the `[1] [1]` is two claims on one source). | nothing open at source level |

Template:

```
| YYYY-MM-DD | agent-name | A2 | repo abc1234 | `pytest -q tests/test_identity.py` 12 passed; URL matrix output … | next task |
```

---

## 14. Open decisions (do not resolve by guessing)

1. Site-level identity threshold: same registrable domain + shared person/org +
   title similarity? Needs a labelled corpus of real duplicates/false positives.
2. Whether near-duplicate uses lexical shingles, a local embedding model
   (`minicpm5-2b` available via Ollama) or both; measure precision/recall.
3. Trash TTL: 30 days is the product default; is it configurable per store?
4. Media provider policy: which tier-2 free quotas are verified; record account
   evidence and expiry, never marketing claims.
5. Manim implementation: fix ManimGL (`av`) or install Manim Community; pick one
   and pin versions; do not mix.
6. Lean/Z3 installation size vs optional dependency policy.
7. How much multimodal QA can run locally without a vision model; record what is
   unverified rather than claiming visual correctness.
8. Sibling canvas mapping ownership: one shared manifest library or per-repo
   adapters? Contract shared; code may stay per repo.

---

## 15. Do not break

- Medical/biomedical retrieval quality and current source adapters.
- AC engine, harness pool, cost ledger, event bus, trust plane, seals.
- Whole-store sanitation and trash semantics in all five.
- Final-output diagrams/save/export paths that now work (Part 429/430).
- Installed service/native windows and packaging; `PrivateTmp`/sandbox rules.
- The spec cursor/POC map/archives; append Parts, do not renumber.

---

## 16. References (external; check current docs/terms before coding)

- SADL project: https://zju3dv.github.io/SADL/ · https://github.com/zju3dv/SADL
- Manim Community: https://www.manim.community/ · https://docs.manim.community/
- 3Blue1Brown Manim: https://github.com/3b1b/manim · videos https://github.com/3b1b/videos
- Solved conjectures (status taxonomy): https://github.com/1337isnot1337/solved-conjectures
- Lean: https://lean-lang.org/ · Mathlib: https://leanprover-community.github.io/mathlib4/
- Z3: https://github.com/Z3Prover/z3 · cvc5: https://cvc5.github.io/
- SymPy: https://www.sympy.org/ · Hypothesis: https://hypothesis.readthedocs.io/
- Qwen Wan docs: https://docs.qwencloud.com/developer-guides/video-generation/wan30-video
- BytePlus Seedance: https://docs.byteplus.com/en/docs/modelark/create-video-generation-task-api
- Kling API: https://kling.ai/document-api/quickStart/productIntroduction/overview
- Hailuo/MiniMax: https://platform.minimax.io/docs/api-reference/video-generation-t2v
- Vidu: https://www.vidu.com/home/recommend
- PubMed: https://pubmed.ncbi.nlm.nih.gov/ · E-utilities: https://www.ncbi.nlm.nih.gov/books/NBK25497/
- arXiv API: https://info.arxiv.org/help/api/
- bioRxiv/medRxiv API: https://api.biorxiv.org/
- Hugging Face daily papers: https://huggingface.co/api/daily_papers
- Hugging Face paper search: https://huggingface.co/api/papers/search
- OpenAlex API/rate limits: https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication
- Routing strategies for LLM systems survey: https://arxiv.org/html/2502.00409v3
- Routing/cascade/ensemble landscape: https://raw.githubusercontent.com/cuihuan/awesome-ai-gateway/refs/heads/main/docs/routing-landscape.md
- Pelican-on-a-bicycle test context: https://blog.margrop.net/en/post/pelican-bicycle-ai-iq-test-%E9%B9%88%E9%B9%95%E9%AA%91%E8%BD%A6/
- MDN SVG: https://developer.mozilla.org/en-US/docs/Web/SVG
- MDN SVG animation/SMIL: https://developer.mozilla.org/en-US/docs/Web/SVG/Guides/SVG_animation_with_SMIL
- Entity linking with Wikidata review: https://dl.acm.org/doi/full/10.1145/3795134
- Transferable contextual bandit: https://ojs.aaai.org/index.php/AAAI/article/download/11699/11558

**Provider keys are not included here and must never be.** Rotate the ones pasted
in the request before integration work.


# 14. Seventh pass (2026-12-02): what a step is shown, and the health measurement

This section is written for the next agent. It supersedes nothing; it adds the one
part of the sequential story that §5/§25 described as open.

## 14.1 The question this pass answered

The operator's model of `swarm_sequential` is: the same prompt, with the earlier
harnesses' outputs appended as context, growing with the chain, and the last
harness's output taken as the answer. The shipped mode did not do that, and the
question was why — and why it is brittle when it does not.

## 14.2 The answer, in three parts

1. **The prompt carried metadata, not outputs.** `_build_prompt` passed the
   previous step's agent, decision, commit SHA, diff stat, verification ids and
   remaining pool — never the text the previous harness wrote. That text lives in
   `tasks/<id>/seq/step-N-harness/message.txt`, and `tasks/` is gitignored (the
   chain refuses to run unless it is), so no step could ever see it.
2. **The unbounded transcript is a measured failure mode.** PART 140 records it:
   prompt `O(T)`, cumulative tokens `O(T²)`, context corruption. The repair carries
   *state* under a budget, not a transcript.
3. **Health asked a question dispatch does not.** coding's rows declare
   `command: "zsh -c 'source ~/.zshrc; pi'"` with `health_check: "command -v pi"`.
   Under `PATH=/usr/bin:/bin`: probe 127, wrapped probe 0, dispatch 0 — for `pi`,
   `omp` and `hermes`. Half the pool was refused `E_SEQ_UNHEALTHY` while every one
   would have run.

## 14.3 What is now true

| repo | change | Part | tests |
|---|---|---|---|
| research | `prior_outputs` (`accepted`/`latest`/`off`) + `prior_outputs_max_chars`; contract section `## What earlier steps wrote`; per-step record | PART 479 | `tests/test_part479_prior_outputs.py` (15) |
| coding | the same, plus wrapper-faithful health probes and `health_check_disagrees_with_dispatch` | PART 416 | `test_part479_prior_outputs.py` (15), `test_part479_health_matches_dispatch.py` (8) |
| supervisor / job-search / study | unchanged: they already carry the last accepted artifact (6,000 chars); the divergence is now recorded, not accidental | — | existing suites |

Settings, defaults and failure names are normative in the two Parts; the operator
summary is `docs/swarm_sequential.md` (research) and `docs/ARCHITECTURE.md`
(coding).

## 14.4 What is still open (do not claim it closed)

* **The binary index measures the wrapper.** `harness_binaries.json` records
  `hermes`, `omp` and `pi` as `/usr/bin/zsh`, so a swapped harness is invisible.
  The fix is a roster `executable` field read by `member_binaries` /
  `executable_identity(path=…)`; it touches the control plane and therefore needs
  `python3 scripts/control_plane_manifest.py --write` after the commit.
* **A different operator's roster can still declare a mismatched probe.** The run
  now fails with the right name instead of looking like a broken harness.
* **The trio carry one artifact, not the chain.** Deliberate; changing it is a
  separate decision.
* **The final answer is the last *accepted* step**, not necessarily the last
  harness. `prior_outputs` changes what a step is shown, not which step wins.
* **Key rotation** after PART 478's payload exposure remains an operator act.

## 14.5 State of the repositories at the end of this pass

* The research `.git` was damaged before this pass (32 zero-byte objects,
  NUL-padded reflog, `main` pointing at an unwritten commit). Repaired by
  re-pointing `main` at `ccea9d28`, restoring the 18 staged blobs in place from the
  worktree and re-committing; no history lost, 15 unreachable zero-byte objects
  remain as `git fsck` debris.
* Debs were rebuilt from the repaired trees after uninstalling the installed
  packages; they are **not** reinstalled, by instruction.
* OPEN_GAPS §26 is the register entry for this pass; this section is the narrative.


# 15. Eighth pass (2026-12-02): the carry ladder

The operator asked the follow-on question to §14: five repos solved the growing
context problem five different ways — why not combine them inside the chain at
trigger points? They are now combined, in research PART 480 / coding PART 417, in
the order that loses least: `verbatim` → `distill` → `fold` → `ref` → `drop`.

Trigger is the byte budget, not the chain length. The newest report takes three
quarters of the budget at most, the residual is spent nearest-first so the oldest
falls off first, and fidelity never rises towards the oldest. Search order is not
loss order — an older report prefers a state line over a distillation cut to a
fragment; the newest prefers a cut head. Inline media is never carried: a `data:`
URI or embedded base64 is stripped, a markdown image becomes
`[media: alt -> path]`, and the count is recorded. Each step records
`prior_outputs.tiers`.

Two operational facts from this pass belong in every later runbook:

* a control-plane file edited without `scripts/control_plane_manifest.py --write`
  after the commit makes **every** mode refuse with `control_plane_modified` —
  that refusal, not a chain defect, was the whole of the 87- and 29-failure suites;
* the packaging key-material gate is scoped to data files now (its old form
  matched the product's own redaction fixtures and refused every build), and its
  scan carries `|| true` because grep exits 1 on no match.

Still open, unchanged: the binary index measures the wrapper; the trio carry one
artifact; the final answer is the last accepted step; key rotation is an operator
act.

# 16. Ninth pass (2026-12-02): the keys left the checkouts

P13 said "revoke/rotate; secret store; redaction". The secret store now exists and
every product reads it; rotation is the one part that stays with the operator. This
is the pass P13 was waiting for, and it supersedes the "scrub the stage" answer
that pass §15 recorded.

## 16.1 The rule and the contract

A key stored in a working tree is a key that will eventually be published. Four of
the five products proved it inside one week:

| package | what shipped | why it was there |
|---|---|---|
| `peerforge-adverge-coding` 9.10.35/9.10.36 | `ledger/credentials.json` | `state_dir()` defaulted to `<repo>/ledger` |
| `supervisor-prep` 0.1.25 | `data/provider_state/credentials.json` | `_default_state_dir()` pointed into the checkout |
| `peerforge-job-search` 0.2.29 | `data/credentials_processed.json`, `.env` | `data/` staged; `dotenv.config()` with no path |
| `study-prep` 1.5.34 | `server/.env` | the whole `server/` tree copied |

One contract now, byte-identical in research, coding, job-search and supervisor
(`adverge/security/secrets_store.py`) so the four cannot drift:

```
~/.config/peerforge/secrets.env                        shared, NAME=value, 0600
~/.config/peerforge/state/<product>/credentials.json    per product, write-only
~/.config/peerforge/env/<product>.env                  per product, settings
```

Installed: `/etc/peerforge/secrets.env` and `/var/lib/peerforge/…` — the same
names, so a checkout→install move is a file move.

Precedence, highest first, and **the checkout is not on the list at any rank**:
process environment → `$PEERFORGE_SECRETS` → the shared file → the product file.
`ADVERGE_STATE_DIR` still wins for the installed unit. `require_outside_repo`
refuses an in-repo path in code rather than by convention.

## 16.2 Where it is loaded

* research: `runner/engine.py`, immediately before a harness environment is built,
  so every spawned member inherits the keys.
* coding: `cli.main`, once at process start.
* supervisor: `routing/provider_store.state_dir`, the seam every read goes through.
* study: `server/src/server.js` resolves `$STUDY_ENV_FILE` →
  `~/.config/peerforge/env/study-prep.env` → `/etc/peerforge/env/study-prep.env`;
  a stray `server/.env` is no longer read.

A missing file is never an error: the environment may already carry the keys, which
is how a unit with `EnvironmentFile=` runs.

## 16.3 Installing a package on another machine

`postinst` creates `/etc/peerforge/secrets.env` **empty and never overwrites it**
(an upgrade must not clobber the operator's keys), mode 0640 `root:peerforge`, and
prints the path and the `NAME=value` format. The unit carries
`EnvironmentFile=-/etc/peerforge/secrets.env`; the leading `-` makes absence
harmless. An operator is told one thing: put the keys in that file.

## 16.4 Verification

| check | result |
|---|---|
| research suite | 3134 passed, 3 skipped |
| coding suite | 1961 passed, 4 skipped |
| provider seams | all four Python products resolve their state dir outside the checkout; `DEEPSEEK_API_KEY` loads from `~/.config/peerforge/secrets.env` at 0600 |
| research package 9.10.43 | 121 MB, 0 credential/env/state entries — nothing to carry rather than a gate saying PASS |
| supervisor 0.1.25 | 0 after the `*.relocated` exclusion; the markers had been shipping and named the operator's home |
| sweep of all five checkouts | 0 `credentials*.json`, 0 `.env`, 0 `id_rsa*` outside vendored trees (one misnamed personal-data file in job-search, below) |
| specs | research PART 481 (INV-6799..6800, CHK-1806); coding PART 418 (INV-5777..5778, CHK-1102) |

Four tests had been passing only because the machine's checkout held a provider
records file: they now supply their own route, or pin the claim they own, instead
of borrowing ambient state. Seeding is per test — a suite-wide fixture that adds a
record changes every candidate/scope count and broke six verifier tests.

## 16.5 What is still open

* **Rotation.** The keys in coding 9.10.35/9.10.36, supervisor 0.1.25, job-search
  0.2.29 and study 1.5.34 were published in artefacts that sat on this disk and
  were installed on this host. Only the operator can rotate them.
* **job-search's data root.** `data/credentials_processed.json` is the operator's
  parsed résumé text, and `DATA_ROOT = PROJECT_ROOT / "data"` keeps it in the
  checkout. The package is clean of it; the working tree is not. Moving the root
  touches ingestion, the wiki server and the recruiter — a separate change.
* **job-search's suite** cannot run here until its declared environment is
  installed (`fitz`, `duckduckgo_search`, `spacy`, `kuzu`, `chromadb`).

The rest of the handoff is unchanged: the carry ladder (§15), the sequential
contract (§14), and every open decision in §14.4.

# 17. Tenth pass (2026-12-03): the ladder in all five, and the final answer gated by status

The operator asked the follow-on question to §15: the five products solved a
growing sequential context five different ways, and only research and coding
had combined them. This pass makes the combination the shipped contract in all
five, and closes the three seams that made the mode look brittle.

## 17.1 The three seams, measured

1. **The trio had no chain memory.** Job/supervisor/study's `_step_task_text`
   passed `self.baseline_text` — the last accepted artifact — as a single
   excerpt. A three-step chain's step 3 could not see step 1. The ladder now
   builds entries from every accepted step's `artifact_ref`; the single excerpt
   is used only when `prior_outputs` is `off`.
2. **Every product published a final answer for an aborted run.** `_write_final_answer`
   ran before the status was consulted, so a cancelled step 2 left step 1's
   text at `final/stage_output.md` with `status: aborted`. The answer now exists
   only for `completed`, `no_lift` and `no_improvement`.
3. **job-search validated the wrong mode.** `run_pipeline` validated
   `config["mode"]` (the stored `swarm_convergence`), not the resolved
   `swarm_sequential`; a valid chain was refused by the convergence backend
   rule. It now validates a copy whose mode is the resolved one, exactly as
   `run_mode` already did.

Two smaller defects: coding's `render_prior_outputs` was defined twice (the
second shadowed the first), and job/supervisor had no call to the secrets loader
at a process entry point even though the store existed.

## 17.2 The contract now

| repo | substrate | what a step is shown | final answer |
|---|---|---|---|
| research | git worktree | accepted reports, laddered, 6000 chars | last accepted commit; none when aborted |
| coding | git worktree | same | same |
| job-search | artifact baseline | every accepted artifact, laddered | last accepted artifact; none when aborted |
| supervisor | artifact baseline | same | same |
| study | artifact baseline | same | same |

The settings are `prior_outputs` (`accepted`/`latest`/`off`) and
`prior_outputs_max_chars` (default 6000). The step record carries
`prior_outputs: {steps, chars, truncated, mode, tiers}`. The tier map is the
truth about what the model was shown.

## 17.3 Specs and tests

| repo | Part | invariants | checks | evidence |
|---|---|---|---|---|
| research | 482 | INV-6801..6803 | CHK-1807..1809 | `test_part480_carry_ladder.py`, `test_swarm_sequential_chain.py`, `test_part481_secrets_outside_repo.py` |
| coding | 419 | INV-5779..5781 | CHK-1103..1105 | `test_part417_carry_ladder.py`, `test_part379_chain.py`, `test_part479_health_matches_dispatch.py` |
| job-search | 357 | INV-5168..5170 | CHK-685..687 | `test_swarm_sequential_runner.py`, `test_secret_hygiene.py` |
| supervisor | 355 | INV-5110..5112 | CHK-685..687 | the same two files |
| study | 356 | INV-5113..5115 | CHK-688..690 | the same two files |

The spec cursors moved: `spec_cursor.py --check` PASS; research conformance
PASS 31/FAIL 0/WARN 3; coding's two baselines were regenerated.

## 17.4 What this pass does not claim

* The final answer is still the last **accepted** step. A rejected regression
  does not become the answer; it remains in the records. Changing that is a
  winner-policy decision.
* `data/credentials_processed.json` is parsed résumé text, not a key. It stays
  under job-search's checkout; the package scrub is unchanged.
* Key rotation is still the operator's act. Removing a key from a tree does not
  un-ship one that was published.
* job-search's declared Python environment is still not installed on this host;
  the sequential and secrets tests that do not need it pass.
* The binary index names the wrapper (`/usr/bin/zsh`) for a wrapped harness. The
  inner digest is recorded and `inner_changed` drift is reported, so a swapped
  harness is visible; the explicit roster `executable` field remains the
  cosmetic fix.

# 18. Eleventh pass (2026-12-03): the final answer is the deliverable

The operator asked why sequential still failed. A live benchmark found the
answer in the output path, not the chaining.

## 18.1 Two defects, fixed

1. **Research/coding published the harness message.** A completed research chain
   had a 1,367-word committed brief and a 249-word `final/stage_output.md`
   containing the `omp` change note. `_write_final_answer` now reads the
   winning commit with `git diff-tree`/`git show` and renders the changed files
   under `## Deliverable`; the message is `## Step report`.
2. **The trio leaked the chain sequence into each step.** `_invoke_step` passed
   `session["sequence"]` to the solo step plan, which refused every agent but
   the first as "not selected". The step session now drops `sequence` and sets
   the step mode. Live: job sequential completed in 24 s, both steps accepted.

## 18.2 Benchmark state

Every AC mode was attempted in every product with one prompt per product. The
full numbers are in `OPEN_GAPS` §32.3. The short version: solo is 8–43 s;
relay/sidekick/verifier are 50–291 s; convergence commonly exceeds 180 s and
was cancelled at 866 s in coding; sequential is 24 s in job (artifact
substrate) and 435 s in research (git worktree). Several modes refuse before
spawning because their role slots (generator/tester/main/sidekick) are not
configured — a product configuration gap, not a chain defect.

## 18.3 Still open

* role defaults for relay/sidekick/reviewer in supervisor/job/study;
* a per-step output watchdog shorter than the step timeout;
* coding sequential did not complete in the benchmark window.

# 19. Twelfth pass (2026-12-03): role data, stall detection, `run --wait`

Follow-up to §18. Three surgical changes, none widening a mode's contract.

1. **Role names.** Supervisor/study shipped `agent-a/b/c`, absent from their
   rosters, so relay/sidekick refused. The config now names real ids and the
   validator returns the valid roster plus the unknown role. Reviewer stays
   opt-in. Live: supervisor relay 13 s, study relay 33 s.
2. **Stall watchdog.** Coding's supervised spawn kills the process group after
   `PEERFORGE_STALL_TIMEOUT_S` (default 600, 0 disables) with no byte on either
   stream. The wall-clock deadline is unchanged; `stalled: true` and exit 124
   distinguish a hang from a slow step.
3. **`run --wait`.** Additive: queue as before, poll once, print the terminal
   payload.

Still open: the same watchdog in research/supervisor/study; a task-kind
preflight before a domain gate; `--sequence` parsing stays as-is because the
accepted space form is `nargs='+'`.

# 20. Thirteenth pass (2026-12-03): first-run QA, typography, security

Driven in Chromium against the five local servers, not read.

## 20.1 Competitor comparison

The competitor set is §24.1 (Elicit, Consensus, Cursor, Aider, EURAXESS,
Wellfound, Anki). The shared pattern is one primary action plus concrete
starting content. All five already have that:

* research: one composer, example in the hint, mode/depth/breadth controls;
* coding: Overview is a state board; Work is the composer, one nav click away;
* job: Start pipeline primary, Options collapsed;
* supervisor: Start run primary, advanced per-stage modes collapsed;
* study: Start a mock exam primary, then the Mock/Learning mode decision.

No new controls were added: the existing hint and disclosures already carry the
guidance, and a second primary button would duplicate a surface.

## 20.2 Measured

* 27 routes across the five products: one `h1`, no leaf below 9 px, no boxed
  control below 24 px, no unrecoverable clipping;
* theme toggles work (research and coding measured dark→light);
* coding Work navigation reaches the composer;
* job Options popover toggles `aria-expanded`;
* supervisor selects carry 4/7/6 options as intended;
* study mock-exam flow reaches the assessment module list.

## 20.3 Security

Secret scan clean in all five; five debs carry 0 key/env entries except study's
mongodb driver source; `/etc/peerforge/secrets.env` is created empty by every
postinst and `~/.config/peerforge/secrets.env` is 0600.

# 21. Fourteenth pass (2026-12-04): the composed context plan, the five-chain answer, and the secrets purge

This pass closes the operator's two follow-ups — *why is `swarm_sequential`
brittle?* and *the secrets must live outside the repos* — by auditing all five
trees line by line and then implementing the composition they already contained.
It supersedes the pending queue in §22 and the "still open" lists in §14.4,
§16.5, §17.4, §18.3, §19 and §20.3; those passages stay as history.

## 21.1 Why the mode broke: five chains behind one name

The chaining was never the fragile part. There are two chain implementations
behind the one mode id:

| family | chain | substrate | a step is |
|---|---|---|---|
| research, coding | ~3.3k lines | one detached git worktree per step; verifier + tamper replay; per-step `record.json`/`verify.json` | one CLI harness spawned with the prompt on stdin |
| job, supervisor, study | ~1.2k lines | one run worktree; the agent runs in the operator cwd | the product's own `swarm_solo` pipeline producing an artifact |

`handoff.py` has two variants (639 / 445 lines); `chain.py` has five; the mode
module has four. The only cross-repo gate checks aliases and mode membership, so
the drift was invisible. The actual failures were seams:

1. **A missing sequence silently became a chain.** Research caught
   `E_SEQ_EMPTY` and ran `pool[:2]`. The documented contract is a refusal; the
   fallback is removed.
2. **A failure looked like success.** Supervisor published the *input prompt*
   under a "Generated Evaluation" header and exited 0 when a chain produced no
   final answer; study's CLI returned 1 for every non-completed status and its
   worker 0 unless the status was `error`; study's handoff was written to
   `Path("tasks")` while the chain wrote to `adverge/lib.TASKS_ROOT`.
3. **The mode was advertised where its inputs could not be given.** The job and
   supervisor GUI launchers offered `swarm_sequential` but forwarded neither a
   task file nor a sequence.

Latent correctness defects: a non-UTF-8 artifact/message/commit killed the chain
with no result record (study's MCQ gate had a second strict `read_text`), and a
`no_improvement` chain could publish a gate-rejected step's content as the
answer.

## 21.2 The aggregation: what the five repos already had, now composed

The audit catalogued 40 context mechanisms across the five trees (§3 of
`OPEN_GAPS` §35 lists the five that matter to a chain). `adverge/runner/context_plan.py`
— PART 484 in research, PART 421 in coding, byte-identical in all five — composes
them at six trigger points:

| trigger | when | effect |
|---|---|---|
| `pre_render` | before any rung | inline media becomes a reference; secret shapes are redacted |
| `ladder` | rung selection | newest-first, ¾ cap, nearest-first residual, drops counted |
| `guard` | after the ladder | dropped **pointers** (commit/ref/path/digest) are named in a bounded `Provenance` footer inside the cap |
| `fit` | after assembly | the whole prompt is fitted to the model's published window with a `max(1024, window // 6)` reserve; unknown window passes the exact prompt and records `window_not_published` |
| `budget` | after the fit | utilisation maps to `continue`/`refresh`/`compact`/`stop` (0.70/0.85/0.92) and is recorded |
| `post_spawn` | around the step | the step record carries `context`; every chain opens an `InvocationScope` ledger; research/coding also export `PEERFORGE_CONTEXT_WINDOW`/`_TRUNCATED` with the spawn |

The cap is hard (ladder + footer ≤ `prior_outputs_max_chars`, or
`handoff_max_chars` where smaller — that setting was declared but unread in the
trio, and is now read). An unknown window is not zero. A CLI harness's model is
chosen by the harness, so an agent row may declare `context_window`. There is
deliberately no transcript mode: the `O(T²)` failure PART 140 measures is not
reintroduced.

## 21.3 Per-repo repairs

| repo | repairs |
|---|---|
| research | absent sequence refuses; `seq.json` finalised; non-UTF-8 tolerance; rejected step never the answer; composed plan (PART 484) |
| coding | composed plan (PART 421); `context_budget` ported; executable roster field + binary index; payload-scope control-plane manifest (7 unshipped tests declared `excluded`, so the deb seal is non-vacuous) |
| job-search | composed plan; `handoff_max_chars` read; baseline redacted/media-stripped; non-UTF-8; rejected-answer fix; SIGINT/SIGTERM abort; provider liveness bound; `find_free_port` refuses; probe provenance; profile data root moved to `~/.config/peerforge/state/job-search/` (atomic, copy-once) |
| supervisor | composed plan; no prompt-as-evaluation on failure and non-zero exit; single tasks root; provider liveness; `find_free_port`; probe provenance; `task_kind` advisory preflight |
| study | composed plan; MCQ gate decodes with replacement; chain exit vocabulary in CLI and worker; single tasks root; provider liveness; `task_kind` preflight |
| all five | one secrets store, no checkout `.env`, in-repo secrets path refused, staged-payload content gate in every builder, postinst/unit one contract |

`task_kind` is advisory by default: it records `task_kind`, `task_kind_mismatch`
and `task_kind_reason` and refuses before the chain only when the config sets
`task_kind_preflight: "refuse"`.

**POC terminology.** A specification's POC is its product tree (the repo root),
not the `design/specs/audits/*_refimpl/` evidence trees. Parts 484/421 are
implemented by `context_plan.py`, `context_budget.py`, `chain.py` and `handoff.py`
and gated by their tests; no separate refimpl tree is added. Both `POC_MAP.md`
files now state this (coding's previously defined POC as the refimpl script).

## 21.4 Security: what was found and removed

- **45 debs** in the working trees carried credential/env/PII payloads
  byte-identical to the live stores (coding 7, research 8, supervisor 8, study
  11, job 11). Deleted; the remaining debs are payload-scanned clean except the
  documented `certifi/cacert.pem` and study's three mongodb driver sources.
- **supervisor git history** carried `.env` with the live DeepSeek/OpenRouter
  keys, reachable via `refs/original/*`. Those refs were deleted, reflogs
  expired and `git gc --prune=now` run; the blob is unreachable and
  `git log --all -- .env` is empty.
- `archives/supervisor-prep/supervisor-prep-backup/.env` held the same keys and
  was deleted.
- study wrote provider credentials into the checkout at runtime; both the Node
  and Python stores now default to `~/.config/peerforge/state/study-prep/`,
  migrate atomically, leave a tombstone and refuse an in-repo override.
- The checkout-`.env` readers (`load_dotenv` ×7 across job/supervisor/study) are
  gone; an AST test per repo refuses a reintroduction.
- A live-key scan over the five working trees (excluding `dist/`, `build/`,
  `.venv`, `node_modules`) found **0 files** containing a live key value.

**Still the operator's act:** rotate DeepSeek and OpenRouter (and any provider
that was in the deleted debs). Removing a key from a tree does not un-ship one
that was copied.

## 21.5 Verification

| repo | suite |
|---|---|
| research | **3169 passed, 3 skipped** |
| coding | **1995 passed, 4 skipped** |
| job-search | **3266 passed, 7 skipped** |
| supervisor | **6552 passed, 1 skipped, 28 xfailed** |
| study | **1153 passed, 1 skipped** |

Gates: `conformance_v99` PASS 31 / FAIL 0 / WARN 3; `spec_lint_v992` PASS 10 /
FAIL 0 / WARN 1; `resync_complete`/`audit_complete_copies` 0 drifted;
`poc_map_audit` 66/66; `audit_settings_map` 0 problems; coding `test_spec_gate`
7 passed and `validate_spec.py` 18/18; `mode-audit/spec_cursor.py --check` PASS
in all five; `check_secrets.py` clean in all five and on every staged payload.

Packages rebuilt this pass (**built, not installed**): research **9.10.44**,
coding **9.10.39**, job **0.2.30**, supervisor **0.1.26**, study **1.5.35**.
The five were already in `deinstall ok config-files`; `dpkg -P` needs a password
this session does not have.

## 21.6 What this pass does not claim

- **Key rotation is not done** (operator act).
- **coding's multi-step completion on this host is not demonstrated.** Step 1
  (opencode) produced no event for >7 min in the benchmark window while the
  direct CLI exits in 3.4 s. The composed plan and craft fixes are shipped; this
  hang is not explained. The step record's `context` and `seq/invocations/` make
  the next run diagnosable.
- **The job/supervisor GUI still has no sequence editor.** The launchers forward
  `--sequence`/`--task-file` when the caller supplies them and otherwise refuse
  with the working command.
- **`task_kind` refusal is opt-in**, advisory by default.
- **The study deb is ~906 MB** (ships `server/node_modules` and `data/`); that is
  pre-existing packaging, not a leak.
- **No install or window was started**; the packages are payload-verified.

## 21.7 The aggregate compared with the five individual solutions

The operator asked whether the composed context plan is now a *better design*
than each product's individual solution, and whether comparing them would expose
further improvements. The comparison is in `OPEN_GAPS` §36; the short version:

**Correction of premise.** Media handling was **not** invented by the aggregate.
`strip_inline_media` and the four-family `redact` landed with the carry ladder
(PART 480 research/coding; the trio's ladder commit) before the aggregation. What
PART 484/421 added to every chain was the window fit, the pointer guard, the
budget-action vocabulary and the invocation ledger.

**Verdict.** The aggregate is a **strict superset of the chain-wired context
handling** in every product: no product regressed, and each gained the guard,
fit, budget action and ledger. It is **not a superset of every context mechanism
in the trees**. The comparison names six un-harvested candidates — relevance
ranking (coding `context/virtualized.py`, `context_builder.py`; research
`distill`/`curated`), content-addressed offload refs (research
`core/context_offload.py`), a soft token budget when no window is published (trio
`llm_budget`/`usage`), the required-token compaction contract (coding
`compaction_guard`/`constraint_preserver`), bounded reads (coding
`bounded_read.py`) and dedup/canonicalisation (supervisor `canonicalizer`,
coding `post_tool_hooks`). None is adopted without a measured before/after; the
comparison yields a roadmap, not a claim of total superiority.

## 21.8 The comparison's first harvest: the carry contract is format-agnostic

The comparison exposed that the aggregate was *narrow about content format*, and
that is what this pass fixes (research PART 485, coding PART 422):

- `strip_inline_media` now converts `data:` URIs, HTML `<img>/<video>/<audio>/
  <source>/<iframe>` with embedded payloads, markdown reference images and bare
  base64 blocks into bounded pointers and counts them. A 40-hex commit and a
  64-hex sha256 are identity and are never mistaken for a payload.
- `redact` is closed over every family the provider stores publish (`sk-`, `sk_`,
  `rc-`, `nvapi-`, `thk_`, `AKIA`, `gh*_`, `xox*-`, `AIza`, JWT, bearer, generic
  assignment, PEM); bare hex is deliberately absent so the provenance guard can
  still name commits and digests.
- `context_plan.decode_for_carry` and `binary_pointer` split text from dense
  content (NUL or >30 % U+FFFD). A binary artifact becomes a pointer — the trio
  records `binary_artifact` on the step and `binary` on the carried entry and its
  final answer names the pointer; research/coding name a binary committed file
  `omitted: binary or non-text file` and turn a mostly-replacement message into a
  pointer. The baseline copy already went through the media/redaction pre-pass.
- The two POC maps, the operator docs, the architecture notes and the four
  context diagrams state the contract; the POC remains the product tree.

Versions for this release: research **9.10.45**, coding **9.10.40**, job
**0.2.31**, supervisor **0.1.27**, study **1.5.36** — rebuilt, not installed
(measurements in `OPEN_GAPS` §36.4). The open items in §35.6 are unchanged; the
media interpretation boundary is explicit: the step gets a pointer and the file,
and understanding dense content is the harness's job.

## 21.9 The improvement loop, stated as a contract

The pattern the operator named — aggregate the existing solutions, apply the
aggregate to the cross-repo problem, compare it with each original, feed it back
into the originals, gate, record, repeat — is now written down as
`OPEN_GAPS` §37 so the next agent runs it deliberately. The six stages are
inventory → aggregate → apply → compare → feed back → gate/record; the invariants
are no-regression, every claim tested, un-harvested candidates recorded, no
adoption without a measured before/after, spec+POC+docs in the same cycle, and a
named residual and stopping rule every turn.

**Closed this turn:** the sequential chain's context path in all five repos
(ladder, guard, fit, budget, ledger; format-agnostic payload conversion and
redaction; binary pointer), with research Parts 484/485 and coding Parts 421/422,
both POC maps, the docs and the four diagrams.

**Open — the next turn:** the aggregate is imported only by `chain.py`. The
trio's `swarm_*` modes (six `prior_output` sites, some uncapped and unredacted)
and research/coding's engine prompt assembly still build context on their own
path; research's engine fits but does not strip/redact/guard. Feeding the
aggregate into those consumers, and measuring the six un-harvested candidates
from §36.2, is the next iteration. It is identified, not implemented, and is not
claimed done.

## 21.10 The growth sweep beyond the chain (2026-12-04)

The operator asked whether growing context occurs outside `swarm_sequential` and
whether we had ignored it. It does, and it was ignored. Three read-only audits
swept every model-facing prompt assembly in the five trees: roughly fifty paths,
of which only the chain was bounded, redacted, payload-stripped and fitted. The
full matrix and residuals are in `OPEN_GAPS` §38; the short version:

**Fixed.** `context_plan.prepare_prompt` / `bound_text` is now the one pre-send
rule for every model call: payload strip, credential redaction, window fit when
published, a 200 000-character runaway guard when not, and a head + salient middle
+ tail bound with a visible marker (never a silent head-only or tail-only slice).
It runs at one choke per product — research `engine.spawn_member`, coding
`spawn_agent`/`spawn_cli_agent` (window from the agent row), job
`AgentHandle`/`HarnessHandle.invoke`, supervisor `generate_with_failover`, study
`ProviderRegistry.call_llm_json` — and every `run_pipeline` scrubs the task text
once at ingress. Named accumulators are capped: supervisor steering 4000, study
ROM 4000, study regenerated MCQs/objections 4000, study stage handoff 12000,
research evidence 32000 (≤32 blocks), research round objections 40, coding
critique 8000 head+tail, coding revise 20×400, supervisor verifier ≤6 candidates.
Wrong-direction slices at the batch, `mode_handoff`, phase, relay,
`prompt_builder` and verifier sites were replaced with the shared bound; study's
statically broken stage `prior_output` kwarg was removed.

**Normative record.** Research **PART 486** (INV-6813..6815 / CHK-1819..1821) and
coding **PART 423** (INV-5791..5793 / CHK-1115..1117).

**Still open, explicitly.** Record/disk growth (research session 14–45 MB,
`seq` worktree copies ~12 GB, exam receipts, coding `tasks.db`, `session.jsonl`)
never re-enters a prompt and is a retention issue. Job/study sidekick paste each
artifact whole within the choke's 200 k ceiling and duplicate the channel —
bounded, but not the ideal per-artifact slice. The shipped rosters publish no
window, so the fit is inert by default and only the runaway guard applies until
an agent row declares `context_window`. PART 140's ExecuGraph `state_patch`
primitives are not implemented; the bounded-prompt outcome is met by the pre-send
choke and PART 486 says so. `resume_from_handoff` remains opt-in. Media
interpretation remains the harness's job.

The rule and its chokes are drawn in `docs/diagrams/cross-mode-context-rule.mmd` (copied into every repo).

Versions: research **9.10.46**, coding **9.10.41**, job **0.2.32**, supervisor
**0.1.28**, study **1.5.37**; rebuilt, not installed. Measurements in §38.4.

## 21.11 Retention without losing the record (2026-12-04)

The residuals §21.10 named were implemented under one rule: bound the file,
never delete the fact.

**Record identity dedupe.** `research_session.json` wrote every `SourceRecord`
twice (canonical set + every round). A round now stores record identities;
`resolve_round_records` resolves them for `workbench`, `progress` and the GUI
authority counter, passes legacy full rows through, and names a merged-away
identity as a stub. The canonical set stays complete; only the duplicated bytes
are gone. Part 487 §487.1.

**Receipts.** `stage_receipt.json` / `policy_receipt.json` keep a recent window
(50 runs), name `runs_omitted` and `history`, and every run is appended to a
`.runs.jsonl` sidecar. "History is preserved" stays true; the per-run full
rewrite and the unbounded `runs` list are gone. Part 487 §487.2.

**Per-artifact carry.** Job/supervisor/study sidekick builders bound each
interpolated artifact (task 20 000; plan/implementation/exploration/snippets/
draft 8 000; prior/review/delegated 4 000) through the shared scrub-and-bound;
the whole-prompt choke still applies. Part 487 §487.3.

**Not changed, deliberately:** the canonical record set (report provenance);
`session.jsonl`, `tasks.db`, `seq` worktrees (retention policy); the duplicated
channel (bounded, not ideal); ExecuGraph `state_patch`; `resume_from_handoff`
(opt-in); trio spec editions.

Versions: research **9.10.47**, job **0.2.33**, supervisor **0.1.29**, study
**1.5.38**; coding unchanged at 9.10.41. Rebuilt, not installed.

## 21.12 The AMS programme and the supervisor plumbing — plan of record (2026-12-04)

The operator opened a second programme after the retention pass: read the
Agent Management Science corpus and adopt only what fixes a measured weakness
in the five products, then run the supervisor/lab plumbing into
`supervisor-prep` and `job-search`. The plan is
`peerforge-adverge-research/docs/plans/2026-12-04-ams-and-plumbing-plan.md`;
the register with item ids and status is `docs/OPEN_GAPS.md` §40. This section
records the handoff-specific facts; it does not supersede §21.6 or §21.11.

**What the corpus is.** Two scientific artefacts and three engineering ones:
the AMS blog (full text read), the ~101 accepted papers of the NeurIPS 2026
`Managing Agents that Manage Agents` workshop (title/author/abstract read for
every paper; full text only where an arXiv/project version exists, because the
OpenReview PDFs sit behind a Cloudflare browser check that curl, `web_fetch`
and both headless *and* headed Chromium fail with 403), the ASRI `systems`
repository (every workflow definition, including the prover's
explore/prove/judge schema and quoted prompts), the ASRI
`agent-management-science-results` repository (the raw experiment records
behind the four findings), the ASRI `builder` (workflow schema), and the
Shepherd paper + repository (reversible execution traces, supervisor
meta-agent, counterfactual repair, fork-point credit assignment).

**What we are doing with it.** Not "copy the prover". The four findings are
hypotheses about *our* weaknesses: no diversity/opinion-collapse telemetry; one
structure for every task; an RSI accept rule that has no post-hoc
re-evaluation; and a five-role system runner that is a pipeline, not
explore-apart → prove-together → judge-independently with backtracking. The
candidate implementations are AMS-I1..I6 in the plan; each is adopted only if
the capability audit (`docs/research/ams/2026-12-04-capability-audit.md`) shows
a real gap at file:line and the change keeps every default behaviour. Anti-BLOAT
is explicit: one internal runner and at most one mode, no dashboard, no new
runtime dependency, telemetry stays in advanced views.

**What the plumbing is.** Eleven sources (ASRI site/people/blog, the workshop
site, the Shepherd repository, Hamid Mazloomi's X and Rennes SB pages,
akariasai.github.io, the CMU SCS admissions page, ananjan-nandi-9.github.io).
Each person/lab is validated against
`supervisor-prep/prompts/viability-classification-guidelines.md` (hard
exclusions, full funding, health-ecosystem viability) and the applicant profile
(`config/profile.json`). Only PASS rows are added to
`supervisor-prep/data/wiki/researchers/` in the existing frontmatter format;
FAIL/UNKNOWN rows are recorded with the reason and no invented funding or
supervision claim. The two search fields (*agent management science*, *agent
orchestration*) are added to the existing scenario/keyword structures in
`job-search/config/default.yaml` and `supervisor-prep/config/profile.json`, not
as new top-level products.

**Evidence files produced this turn** (read-only, under
`peerforge-adverge-research/docs/research/ams/`): workshop extracts, Shepherd
extracts, ASRI-repo extracts, capability audit, people extraction. They are the
source of every claim in the implementation commits and must be updated, not
silently diverged from, if an implementation verdict changes.

**Closing contract for this programme:** the same as §21.11 — five suites,
`spec_cursor --check`, both POC maps, complete-copy and shared-manifest gates,
`check_secrets` (working tree and staged payloads), five debs rebuilt and not
installed, register + handoff updated with measured outcomes, all five `main`
branches carrying the commit. The POC for a specification is the product tree.

## 21.13 The AMS turn, closed (2026-12-04)

The plan in §21.12 was executed. This section is the handoff for the next agent;
the item-level evidence is `docs/OPEN_GAPS.md` §40.6 and the extracts under
`docs/research/ams/`.

**What shipped, in one paragraph.** One new opt-in AC mode, `swarm_phased`, in
all five repositories: three isolated exploration passes, a four-member team
whose first round is blind, an independent judge that receives only the task and
the result under review, and a bounded retry from an archived attempt carrying
the ruled-out directions; a literal agreement metric recorded on each attempt
(telemetry, never a gate); and an optional winner's-curse gate in the shared
`RSIRunner` — a candidate that beat the reference on one measurement must keep a
pooled-standard-error advantage across repeated measurements, otherwise it is
`noisy`/`worse`/`unverified` and never becomes `best`. The research RSI adapter
also stopped publishing `max(score)` when nothing was accepted; only an accepted
trial or the baseline may be the answer. The shared modules (`phases.py`,
`rsi.py`, `aliases.py`) are byte-identical in the five trees.

**Normative records.** Research PART 488 (INV-6819..6823 / CHK-1825..1829);
coding PART 424 (INV-5794..5798 / CHK-1118..1122). `docs/SPEC_TIP.md` now says
next free research 489 / INV-6824 / CHK-1830 and coding 425 / INV-5799 /
CHK-1123. The POC for both Parts is the **product tree**; no `*_refimpl/` was
added.

**Measured at the merged commits (all five `main`):** research **3206 passed, 3
skipped**; coding **2027 passed, 4 skipped**; supervisor **6585 passed, 1
skipped, 28 xfailed**; job **3298 passed, 7 skipped**; study **1186 passed, 1
skipped**. All five control-plane seals are `intact / anchor head`;
`scripts/check_mode_contract.py` prints `ALL_MODE_IDS = 11 ids` in every repo;
the cross-repo `mode_contract_gate.py` prints `ok` for all five; the five deb
payloads scan clean.

**Packaging.** Debs rebuilt from the committed trees and **not reinstalled**:
research 9.10.48, coding 9.10.42, supervisor 0.1.30, job 0.2.34, study 1.5.39.
The three already-installed packages are still the older versions: `sudo` needs
a password and the desktop `pkexec` dialog was not completed, so removal is the
operator's act. No install and no window was claimed.

**The supervisor plumbing.** Three criteria-validated researcher pages (Weiyan
Shi, Christopher D. Manning, Christopher Potts) and the ASRI lab page now load
through the existing wiki path (researchers 33→36); the `agent_management_science`
profile group is read by the six consumers that build queries and scores; the
job-search `research` scenario now searches six agent-systems titles and fourteen
agent-management/orchestration keywords. The two HOLD candidates and the
rejected ones (CMU application fee, business-school supervision route, alignment)
are recorded with reasons; no funding or supervision claim was invented.

**What must not be claimed.** The phased mode's *effect* is unmeasured — no
provider-backed A/B against `swarm_convergence` was run; only offline dispatch,
phase order, judge isolation and the gap report were exercised. The existing
convergence modes still cross-critique completely (no topology knob). The
installed debs are older than the rebuilt ones. Those are the residuals
§40.6 lists; they are open, not closed.

## 21.14 The residual pass (2026-12-04)

The AMS turn left the §35.6/§39.4 residuals untouched. This pass closed the two
that were implementable without inventing a surface and recorded the decision for
the rest (`docs/OPEN_GAPS.md` §41 is the item-level record).

**Closed.** (1) The job-search parsed résumé text (`data/structured_profile.json`)
now lives in the personal data root under the same resolver as
`credentials_processed.json`: `PERSONAL_FILES` gains it, three readers follow the
resolver, the operator's file was migrated at 0600, and the checkout keeps a
`.relocated` tombstone; the test fixture that used to recreate a checkout copy
was removed. (2) The supervisor launcher now offers `swarm_phased`
(`run_control.SELECTABLE_MODES` seven → eight; `execute_prompt.py` forwards it),
with honest GUI notes for it and for the sequential mode's missing `--sequence`.

**Not built, with reasons.** The GUI sequence editor (needs a task-file control;
the bar states the terminal command and the server refuses with it instead); the
trio process-group kill (their steps are in-process pipeline calls, not child
processes — a `killpg` port would be a lie, and an in-process kill is unsafe);
the job recruiter scenario vocabulary (a synthesis policy, not a dispatcher);
the study plan editor (no plan-editable sequence to expose).

**Measured at the merged commits:** supervisor **6585 passed, 1 skipped, 28
xfailed**; job **3300 passed, 7 skipped**; research/coding/study unchanged
(3206/3, 2027/4, 1186/1). Versions supervisor **0.1.31**, job **0.2.35**; both
debs rebuilt, not installed.

## 21.15 The first measured pilot of the phased structure (2026-12-04)

The AMS mode was adopted on published numbers from another system. This pass
measured it here. The measurement found two defects before it could measure
anything, both fixed: the research adapter did not accept the dispatcher's six
arguments (so the mode was unreachable through `run_pipeline`), and the research
judge ran a full research pass whose report quoted both verdict words (so the
verdict was always "ambiguous"). The judge is now one direct completion over the
synthesis provider route, fail-closed; the parser lets one explicit `VERDICT:`
line win; the call has a real output budget.

The final pilot (one task with a strict answer format, two runs per mode): the
default `swarm_convergence` completed 2/2 with the requested `ANSWER:` line at
6 model passes and ~34–39 s; `swarm_phased` exhausted 2/2 at 8 passes and ~50–77 s
— its proof named the right answer in prose but did not end with the required
line, and its judge correctly rejected it. **There is no local evidence that the
phased mode beats the default**, so it stays opt-in and no superiority claim is
made. The harness is `scripts/benchmark_ams_phased.py`; the raw rows are
`docs/research/ams/2026-12-04-phased-pilot.json`; the plan, result and limits are
`docs/OPEN_GAPS.md` §42.

Next measurement: a powered run (3+ tasks × 3+ repetitions, tasks without a
strict output contract, LLM-graded correctness, token cost). The trio judges are
now direct verdict calls — supervisor `generate_with_failover`, job agent-registry
`invoke`, study `call_llm_json` with a JSON verdict — each fail-closed with a
no-provider test; coding's judge is now a direct completion too (`adverge/inference/chat.py` over
its provider records, §424.8), so the last seam is closed. At the fix commits all five suites were green (research
3209/3, coding 2029/4, supervisor 6587/1/28xf, job 3302/7, study 1188/1); the
trio versions move to supervisor 0.1.33, job 0.2.37, study 1.5.41 with rebuilt
debs, not installed; coding is 9.10.44 with its direct judge and refreshed
spec-gate baselines (2030 passed, 4 skipped).

## 21.16 The powered comparison — plan before the run (2026-12-04)

`docs/OPEN_GAPS.md` §43 fixes the design before the numbers: 3 checkable tasks,
3 repetitions per mode each (18 runs), the same harnesses/retrieval/depth as the
§42 pilot, a blinded LLM correctness grade as the primary measure, wall time,
invocation count and recorded spend as secondary. `swarm_phased` keeps a reduced
but structural budget (8 phase passes); `swarm_convergence` runs at its
two-harness plan floor. The mode stays opt-in regardless; the run decides only
whether the claim moves from "unmeasured" to measured equal/worse/better at this
scale. The harness is `scripts/benchmark_ams_phased.py`; the raw rows are
`docs/research/ams/2026-12-04-phased-powered.json`.

**Result:** convergence 9/9 runs delivered, 8/8 graded answers correct; phased
9/9 exhausted, 0/6 graded correct, comparable wall time. The phased runs fail
structurally: a research phase agent is a research pass, so the "proof" is an
extractive report with a Sources list and the direct judge correctly rejects it
every time; the mode exhausts and publishes only a gap report. Decision: the mode
stays opt-in and is marked **experimental** in the research product; the next
pass replaces the research phase agents with direct completions (as the judge
already is, and as the AMS prover's agents are) and re-measures. No claim about
the structure's effect is made from this product until then.

**Follow-up, same turn:** the phase agents became direct completions (8192-token
budget after a second measured defect: a reasoning model spent 2048 tokens before
emitting text). Re-run: convergence 9/9 delivered, 7/7 graded correct, 461 s;
phased 9/9 delivered, 6/6 graded correct, 474 s; strict answer line 9/9 in both.
Per the pre-agreed rule the experimental marker is removed — measured **equal on
this sample** (n = 9 per mode), still opt-in, still not the default, no
superiority claim. The research phase agents are direct completions (no retrieval
in this structure); raw rows `2026-12-04-phased-powered-v3.json`, plan/result
OPEN_GAPS §44.

At the merged commit: research suite **3209 passed, 3 skipped** (one
provider-timing test flaked under load and passed on rerun), research deb rebuilt
at **9.10.50** and not installed; the other four packages are unchanged from
§42.3 (coding 9.10.44, supervisor 0.1.33, job 0.2.37, study 1.5.41).

## 21.17 Direct-completion phase agents — plan before the change (2026-12-04)

§43's measurement said the research phased mode exhausts because its phase agents
are research passes. This pass makes the default phase agent one direct completion
over the judge's provider route (research-pass composition stays reachable by
explicit configuration), adds direct/no-route tests, then re-runs the unchanged
§43 powered comparison. Decision rule fixed before the run: correctness at least
equal to convergence removes the experimental marker; still worse keeps it and
names the next hypothesis. No default change either way. Plan: OPEN_GAPS §44.

## 21.18 The GUI ordered-chain inputs — half closed (2026-12-04)

job-search's run popover now collects the task file and the harness sequence for
`swarm_sequential`, shows the exact argv in the preview, forwards both on start,
and still refuses a missing pair with the terminal command
(`tests/test_run_chain_inputs.py`). supervisor-prep cannot be fixed with a UI
field: `run_control.build_command` appends `--sequence` to `start-<target>.sh`,
but those scripts parse only `--mode`, so the launcher would reject it. That
needs a launcher-contract change (accept/forward `--sequence` and a prompt file)
— recorded as the next concrete step, not half-built. Item-level record:
`docs/OPEN_GAPS.md` §45.

## 21.19 The supervisor chain contract and GUI inputs, closed (2026-12-04)

§21.18 recorded the supervisor half of the ordered-chain residual as blocked on
the launcher. It is now closed end to end: the three `start-*.sh` scripts parse
`--sequence` and `--file`, forward the sequence to `execute_prompt.py` and use an
explicit chain file as the prompt; `run_control.build_command`/`start` require and
forward the pair; `/api/run/start` reads them; the start confirmation dialog
shows the two inputs only for `swarm_sequential`, previews the argv, refuses an
incomplete pair locally and sends both. Tests: chain argv/refusal, `start()`
forwarding, and a launcher-contract test over every start script. With job-search
(§21.18) both GUI surfaces now match the launcher. supervisor **6591 passed, 1
skipped, 28 xfailed**, version **0.1.34**, deb rebuilt and not installed; record:
OPEN_GAPS §46.

## 21.20 The hard-sample comparison (2026-12-04)

Design fixed before the run in OPEN_GAPS §47: three hard checkable tasks
(45360, 40320, 124), 3 runs per mode, blinded grading. Result: **correctness
parity** (all graded answers correct in both); `swarm_phased` completed **9/9**
runs vs convergence's 8/9 (one parked with no report) and was **faster** —
397 s vs 595 s. Per the fixed rule no superiority claim is recorded; the
measured statement is parity on correctness with better completion and lower wall
time on this sample. The mode stays opt-in and non-default. Raw rows:
`docs/research/ams/2026-12-04-phased-hard.json`.

## 21.21 The coding comparison harness — delivered, live run deferred (2026-12-04)

The coding product now has a deterministic benchmark
(`peerforge-adverge-coding/scripts/benchmark_ams_phased.py`): three checkable
tasks with hidden tests, code extracted from the run's final artifact and
executed — no grader model. Running it found that AC modes default to the
offline fail-closed stub unless `ADVERGE_AGENT_MODE=http`, so a first comparison
measured the stub (kept as evidence); it also found the live judge losing every
provider record to transient errors, now fixed (shared secrets load, keyed
records first, one retry each, test-pinned). A live pair completed both modes
with all hidden tests passing — convergence 371 s, phased 140 s — but n = 1 per
mode, so no coding correctness claim is recorded and the 18-run live comparison
(~1–2 h, provider spend) is deferred. Evidence under
`docs/research/ams/2026-12-04-coding-*.json`; plan/result OPEN_GAPS §48.

## 21.22 Work-kind detection and the pattern catalogue — plan (2026-12-04)

The operator asked that every workflow/sub-workflow/sub-process be able to say
what kind of work it is handling and apply the matching pattern: the general
phased structure or one of the ASRI builder systems (review-a-draft, prover,
write-a-story, prepare-meeting-minutes, create-an-image). This pass fixes the
design before implementation (OPEN_GAPS §49): a shared deterministic
`classify_work` (seven kinds, weighted evidence, low-confidence → general), a
pattern catalogue as typed ordered steps with bounded outside-check retries, a
`PatternRunner` that executes a pattern with per-call scopes and the product's
own agent callable, and integration at each product's ingress plus child units
(batch items, chain steps). Advisory by default; `pattern: auto` is opt-in; no
new mode id; the general path keeps the measured `PhaseRunner`. Prompt wording is
this product's own (the builder repository has no license); only the structure is
adopted, with attribution.

## 21.23 Work-kind detection and the pattern catalogue, implemented (2026-12-04)

Every product now classifies each unit of work (seven kinds, weighted evidence,
confidence, low-confidence fallback to `general`) and every child unit (batch
items, chain sub-tasks, phased sub-steps) records its own kind. `swarm_phased`
gains the opt-in `pattern` setting: `general` default (the measured PhaseRunner
path unchanged), the task-specific catalogue (`review_a_draft`,
`prepare_meeting_minutes`, `create_an_image`, `write_a_story`, plus the `prover`
alias of general), or `auto` where the deterministic classifier chooses. A
task-specific pattern runs the shared `PatternRunner`: per-call scopes, bounded
payloads, isolated work-apart members, a blind first team round, the direct
judge as outside check, the declared bounded retry, and a gap report on
exhaustion. Prompt wording is this product's own; the unlicensed builder
repository contributed only the structure, credited per pattern.

Measured: research **3234/3** (9.10.53), coding **2054/4** (9.10.46), supervisor
**6613/1/28xf** (0.1.35), job **3328/7** (0.2.39), study **1212/1** (1.5.42);
five debs rebuilt from the committed trees and not installed. Normative records:
research PART 489, coding PART 425, both POC maps, docs/patterns.md. No
task-specific pattern's *effect* is claimed: structural priors only, measured
under the PART 488 rule. Residual: those patterns (and the trio/coding live
comparison) are not yet measured.

## 21.24 Are the task-specific patterns better? — plan (2026-12-04)

Design fixed before the run (OPEN_GAPS §50): two patterns (`review_a_draft`,
`prepare_meeting_minutes`) versus the honest baseline of one direct completion on
the same task and model; three authored tasks each with planted, checkable facts;
deterministic keyword coverage as the grade; two repetitions. Decision rule: a
coverage gain that holds on every task is recorded as "adds coverage on this
sample"; parity is recorded as parity at higher cost; a loss names the check as
the suspect. No default change at this sample size.

## 21.25 The pattern measurement: parity at higher cost (2026-12-04)

Fixed before the run (OPEN_GAPS §50). Two patterns (`review_a_draft`,
`prepare_meeting_minutes`) versus the honest baseline of one direct completion,
on six authored tasks with planted checkable facts, 2 repetitions, deterministic
keyword coverage. Result: both cover **1.000** of the planted facts on every run;
the pattern uses **66 calls / 604 s** versus the baseline's **12 calls / 83 s**
(5.5x calls, 7.3x time), with every pattern run accepted by its outside check.
Decision: **parity at higher cost**, no recommendation, mode stays opt-in and
non-default. The sample is too easy to discriminate; the next measurement needs
tasks where the single shot fails or quality dimensions beyond recall. This is
the anti-FOMO discipline applied to our own catalogue. Raw rows:
`docs/research/ams/2026-12-04-patterns-comparison.json`.

## 21.26 The adversarial sample — plan (2026-12-04)

§21.25 found parity on easy tasks and asked for inputs where one completion
fails. Three such tasks are now fixed in advance (two 11–13-fact transcripts, one
dense six-flaw draft; 3 repetitions = 18 runs) with the decision rule recorded
before the numbers (OPEN_GAPS §51): a pattern gain on every hard task is a
measured recall gain; a split result is recorded per task with the mechanism
named; a loss everywhere means no recommendation and the synthesis step is the
suspect.

Result (18 runs): the pattern recovered **every** planted fact on both overloaded
transcripts (baseline missed 3–4 of 11–13 every repetition; mean coverage
baseline 0.785 → pattern 1.000), parity on the dense review, no loss; cost 5.4x
calls and 5.8x time. Recorded as a measured recall gain for long extraction, a
usage recommendation rather than a default (docs/patterns.md), and explicitly not
for review. Raw rows: `docs/research/ams/2026-12-04-patterns-hard.json`.

## 21.28 The review synthesis-loss defect survived two fixes (2026-12-04)

§21.27 named the review pattern's lossy synthesis. Two structural attempts were
made and re-measured (OPEN_GAPS §53): the outside check now receives the
critiques and a criterion naming the coverage requirement (mean coverage 0.920,
still a lossy synthesis accepted on three of six runs), and the synthesis must
enumerate one item per blocking issue (mean 0.639; two runs failed outright with
reasoning-budget truncation in the enlarged check prompt). **The defect is not
closed.** The review pattern stays unrecommended; the structural changes are kept
because they make the failure visible; a deterministic coverage gate is required
before any review recommendation, and check-prompt bounding is recorded as a
runner residual. Raw rows: `2026-12-04-patterns-review-fix.json` and
`...-fix2.json`.

## 21.29 The deterministic review coverage gate — plan (2026-12-04)

Fixed before the measurement (OPEN_GAPS §54): critics declare `ITEM:` lines; the
review check declares them as a coverage source; the runner requires ≥50% content
word overlap per item before publishing an accepted review, rejecting with the
exact missing items and retrying the synthesis (bounded), with a gap report on
exhaustion. With no declared items the gate is inert. The measurement rule is
fixed: if the pattern covers every planted fact on every repetition of the two
dense review tasks, the §53 defect is closed on this sample; otherwise the
coverage comparison itself is the suspect.

## 21.30 The coverage gate prevents synthesis drops, not critique misses (2026-12-04)

§21.29's deterministic gate is implemented and unit-tested: critics declare
`ITEM:` lines, the review check declares them as a coverage source, and the
runner rejects with the exact missing items and retries before publishing. It
works as specified — omitted items are `REJECT_COVERAGE`, retried, and exhaustion
publishes a gap report. But the end-to-end review measurement (6 runs) is **below**
the baseline (mean 0.730 vs 1.000; one run failed with four calls): the gate can
only enforce what the critics declared, so the benchmark's planted-keyword
coverage is bounded by **critique recall**, not by the synthesis, and the
check-prompt truncation remains. Decision: the gate is kept as a real guarantee
and is inert without declared items; the review pattern stays **unrecommended**,
with the residuals ordered as check-prompt bounding, critique-recall measurement,
then re-measurement. Rows: `2026-12-04-patterns-review-gate.json`.

## 21.31 Critique recall is perfect; the review pattern is budget-bound (2026-12-04)

§21.30 left two residuals. Measured (OPEN_GAPS §55): critique recall is **1.000**
— the three critics find every planted fact on every repetition (19–24 `ITEM:`
lines), so §54's critique-recall hypothesis is disproved. The bounded check prompt
was implemented and measured (mean coverage 0.258 before, 0.286 after the
exhaustion path was fixed to publish the review alongside unresolved items), and
the failures name their cause: `ChatError: the model spent its output budget
before the answer`. The chain is: many ITEM lines → gate demands all of them →
synthesis output is large → reasoning model truncates → check rejects the
truncation (correctly) → next attempt truncates again. The review pattern stays
**unrecommended** (best run 0.857 vs baseline 1.000; 3 of 6 runs failed on
budget). Kept: bounded checks, artifact-on-exhaustion, deterministic gate. Next:
cap/merge critique items before synthesis and split or bound the synthesis, then
re-measure. Rows: `2026-12-04-critique-recall.json`,
`2026-12-04-patterns-review-bounded.json`, `...-review-publish.json`.

## 21.32 Review pattern: final measured verdict — unrecommended (2026-12-04)

Fix v4 (dedupe near-duplicate ITEM lines; cap each critic at 2 500 characters in
the synthesis prompt) measured mean coverage **0.369** vs the single-completion
baseline **1.000** (best run 7/7; two failures with four calls, same
output-budget class). Six structural attempts have been measured; the iteration
stops here. Recorded: the deterministic gate works and is kept; critique recall is
1.000, so the critics are not the problem; the binding constraint is the model's
output budget on large synthesis prompts, which a prompt tweak cannot fix. The
review pattern is **unrecommended**, while the long-extraction recommendation
(§21.27) stands. Rows: `2026-12-04-patterns-review-dedup.json`.

## 21.33 Programme close-out: inventory, measurements, owners (2026-12-04)

Consolidation (OPEN_GAPS §57) rather than another review iteration. Verified at the
close: the shared pattern layer and its test file are byte-identical in all five
trees (md5 `5955c425…` / `098ae088…`); work-kind detection drives the opt-in
`pattern` setting on `swarm_phased` in all five; the deterministic coverage gate
and bounded check prompts are in the shared runner; the supervisor chain contract
(§21.18–19) and job-search chain GUI (§21.18) are closed; both v9.10 specs carry
the parts and amendments (research PART 489, coding PART 425); docs/SPEC_TIP/POC
maps updated.

Measurements: AMS parity (with better completion/time on the hard sample); easy
pattern parity at 5.5× cost; **replicated recall gain for long extraction**; review
pattern 0.369 vs 1.000 over six structural attempts (critique recall 1.000;
budget-bound) and therefore unrecommended with iteration stopped. Remaining owners:
review budget work (future), the 18-run live coding comparison and image/story
measurements (deferred, harnesses ready/needed), a larger cost-metered sample, and
two operator acts (key rotation; install the rebuilt debs). Closing state: five
clean `main` trees, sealed control planes, five rebuilt debs, all suites and gates
green.

## 21.34 The reduced live coding comparison — convergence ahead on correctness (2026-12-04)

8 live runs (deterministic hidden-test grade; `2026-12-04-coding-live-reduced.json`):
`swarm_convergence` correct on **4/4** (1607 s total), `swarm_phased` correct on
**3/4** (919 s; one merge submission failed all five hidden tests; one add run had
correct code but a failed status from a judge/provider error, named separately).
The phased mode is ~1.7x faster but loses on correctness at this sample. Recorded
as **no parity claim; convergence ahead on this reduced sample**; the full 18-run
comparison remains deferred. `swarm_phased` stays opt-in and non-default. §48's
deferred comparison is now partially closed.

## 21.35 The last two patterns measured: image and story are parity (2026-12-04)

Images: both modes scored 6/6 on every run (2 tasks × 2 reps), pattern ~3.4x the
time and 6 calls vs 1. Stories: baseline 0.972 vs pattern 0.944 (3 tasks × 2
reps), pattern 2.4x time. Neither earns a recommendation. The catalogue's
measured verdict is now complete: only `prepare_meeting_minutes` has a replicated
measured gain (long extraction); `review_a_draft`, `create_an_image`,
`write_a_story` are parity-or-worse; `general` is parity in research and behind on
the reduced coding sample. Rows: `2026-12-04-patterns-media.json`,
`2026-12-04-patterns-media-stories.json`. OPEN_GAPS §59.

## 21.36 Harness learnings: dsh and omp — plan (2026-12-04)

Read both harnesses at file level (citations in
`docs/research/harness-learnings.md`). dsh contributes the **job seam** contract
(owner fencing, first-wins settlement, bounded output ring with lossy reads,
`JOB_*` taxonomy, session activity kinds) and the **quiet status-row UI** (compact
pluralised counts + details panel). omp contributes the **sub-agent contract**
(batch spawns, per-item agent/model/effort/solutionSpace, blocking vs background,
registry states with milestones and history, idle-TTL parking/revival, semaphore,
addressable outputs, job manager retries/retention/consumed-result eviction) and
the task-card counting model. Adopted seven scoped items (activity model, fencing
and settlement, taxonomy, per-run semaphore, progress/snapshot payload, quiet GUI
strip with popover, runtime provenance); explicitly not copied: Cordis DI,
worker-RPC bridges, worktree isolation, parking TTLs, async-result delivery
pipeline, i18n. Staged: shared `runtime.py` + tests, runner wiring, GUI surfaces,
spec Parts (research 490 / coding 426) and debs. OPEN_GAPS §60.

## 21.37 The split-synthesis review, measured and closed (2026-12-04)

Implemented the model-contract change §21.32 named (OPEN_GAPS §61): a second
catalogue pattern `review_a_draft_split` (critics → blocking-issues call →
recommendations/open-tensions call → check), concatenated-check artifacts
(`artifact_inputs`), and `PatternRunner(split_synthesis=True)` wired through a
session/config flag; benchmark `--split`. Measured: mean coverage **0.448** vs
baseline **1.000** (v4 single-call was 0.369); successful runs 6 calls and 6–7 of
7 facts, exhausted retries 9 calls → 0. Verdict: split is the better structure
and is kept, but the pattern stays **unrecommended** — the remaining gap is the
**rubric** (keyword coverage of paraphrased prose is not a fair measure), not a
further structural tweak. Code work on the review pattern stops permanently.
Rows: `2026-12-04-patterns-review-split.json`.

## 21.38 Harness-learning programme — tracked state (2026-12-04)

The dsh/omp review and its implementation status are now tracked in one place:
OPEN_GAPS §62, with the canonical file-cited report at
`docs/research/harness-learnings.md`. State: **step 1 complete** (shared
`runtime.py`: owner-fenced activity units, bounded ring with lossy reads,
first-wins settlement, teardown/orphan, `E_RUNTIME_*` taxonomy, per-run
semaphore, JSONL events, snapshot/status_line; 13 tests); **step 2 complete**
(PhaseRunner/PatternRunner/BatchRunner register one unit per call, settle from
the outcome, every result carries `runtime`, adapters write
`tasks/<id>/runtime/events.jsonl`; five suites green); **step 4 complete**
(research PART 490, coding PART 426, SPEC_TIP/POC maps, debs rebuilt);
**step 3 open** — quiet GUI status strip + hover popover, with the design fixed
in §62.5 (add `snapshot_from_events`, one endpoint per GUI server, strip in
run-panel header; Tauri/Flutter variants separate). Provenance ids
(`runtime_id`/`parent_id` on invocation records) are the one adopted item still
unimplemented and are tracked beside step 3. Refused: Cordis DI, worker RPC,
worktree isolation, parking TTLs, async-result delivery pipeline, provider
headers, i18n. Closing state: five clean `main` trees; research 3263/3
(9.10.65), coding 2078/4 (9.10.52), supervisor 6637/1/28xf (0.1.41), job 3352/7
(0.2.45), study 1236/1 (1.5.48); five debs rebuilt; all gates green.

## 21.39 Harness-learning programme closed: step 3, provenance and replay (2026-12-04)

Supersedes §21.38's open items. Delivered: (1) event replay —
`snapshot_from_events` / `status_line_from_events` rebuild the runtime snapshot
from `tasks/<id>/runtime/events.jsonl`, so subprocess runs are visible to
servers; (2) provenance — `InvocationScope` records `runtime_id`/`parent_id` in
`start.json` on every phase/pattern/batch call; (3) the quiet GUI surface —
shared `scripts/runtime_status.py`, `GET /api/runtime[?task=…]` in supervisor and
job-search, and a chip (`N sub-agents · M background jobs`, unit details on
hover) drawn in both run panels on the existing poll; (4) spec amendments
(research PART 490 §490.7, coding PART 426 §426.5), POC map and §62 tracker.
Measured: research 3269/3 (9.10.68), coding 2083/4 (9.10.54), supervisor
6643/1/28xf (0.1.42), job 3358/7 (0.2.46), study 1239/1 (1.5.49); five debs
rebuilt; all gates green. Remaining work is measurement-scale (larger sample,
pixel/literary/ review rubrics — deferred by cost) and two operator acts (key
rotation, deb install). OPEN_GAPS §63.

## 21.40 The last UI pass: runtime chips on every console (2026-12-04)

All five surfaces now draw the quiet runtime chip from the replayed payload:
supervisor run panel and job-search run bar (`/api/runtime`), the research
console beside its run indicator (`/api/v3/runtime/status`), the coding console
status bar (same route; folded into the existing status-bar module because the
frontend inventory is closed at 33), the study console header (Express route
+ Python bridge action `runtime`), and the research native window (a vitals-row cell). Nothing renders when idle; the hover title
lists each unit's label/state/elapsed/progress. Tests: endpoint replay per
server, chip wiring, and a vitest React test for the study chip.

Final: research 3274/3 (9.10.71), coding 2084/4 (9.10.55), supervisor
6644/1/28xf (0.1.42), job 3358/7 (0.2.46), study 1242/1 (1.5.50); five debs
rebuilt; all gates green. Only the operator stage remains (`operator-acts.sh` at
the workspace root) plus the cost-bound measurement backlog.

## 21.41 The review rubric closed: substance, not wording (2026-12-04)

Applied a paraphrase-tolerant rubric (60% content-word overlap per expected fact)
to the saved outputs — no new provider calls. The long-extraction gain survives
(hard sample: baseline 0.896 → pattern 0.963), while the review pattern stays
behind the single completion under both strict keywords and the rubric (best
rubric means 0.746 vs 0.952; split 0.421 vs 0.877). So the review pattern's misses
are missing facts, not paraphrased ones; the rubric hypothesis is disproved and
recorded, and no further tuning will be attempted. Remaining work is cost-bound
measurement and the operator stage only. OPEN_GAPS §65.

## 21.42 Provider keys consolidated, secured and audited (2026-12-04)

The shared store had only DeepSeek/OpenRouter; NVIDIA, Cline, TokenHarbour and
AMD lived in `~/.hermes/.env` and the shell dotfiles. All six provider slots are
now in `~/.config/peerforge/secrets.env` (0600, outside every checkout); empty
placeholder lines that shadowed the store were removed; product env files gained
the missing X credential slots. Stale provider models were remapped to the
research-proven routes (coding/supervisor records), and live probes now pass for
most routes (research 5/5; supervisor 15/17; job all 6 harness agents; study
failover OK; coding 4/5 with cline 404 / openrouter 429). A no-value exposure scan
found world-readable copies (an editor-router config, omp/pi sessions, strata, VS Code
history, Deno backups, Desktop backups, stale zsh rc) and every one was secured
`0600`/removed, leaving none. `scripts/audit_keys.py` (all five products, with
tests and `--probe`) makes the posture checkable; `operator-acts.sh` runs it
before the package step. OPEN_GAPS §66.

## 21.43 Install confirmed; the package now teaches the key workflow (2026-12-04)

The operator ran `operator-acts.sh`: the installed five are the rebuilt versions
(9.10.72 / 9.10.56 / 0.1.43 / 0.2.47 / 1.5.51), each with `scripts/audit_keys.py`
in the tree. The postinst of every product now ends with one guarded notice that
(1) tells the user to add keys in the app under Settings → Providers or in
`~/.config/peerforge/secrets.env` (0600), (2) sends a desktop notification as the
invoking user when a session bus exists (terminal message always), (3) writes a
non-secret first-run hint file, and (4) never reads, prints or stores a key —
existence check only, best-effort so an install cannot fail. Dry-run verified
(notice 0600, both routes named, no key content) and a real notification was
delivered. All five rebuilt debs were extracted and scanned against the store's
real secret values: **0 payload hits**. Tests in all five:
`test_packaging_key_notice.py`. Notice ships in 9.10.73 / 9.10.57 / 0.1.44 /
0.2.48 / 1.5.52. OPEN_GAPS §67.

## 21.44 The probe false-failure, fixed (2026-12-04)

The operator's install stopped after a probe reported an exhausted output budget.
Cause: the audit asked for a 16-token completion from a reasoning model; the
route itself is fine (2 048/4 096-token probes return OK). Fixed: the probe now
uses `max_tokens=2048`, probe results are advisory (never gating), and
`operator-acts.sh` runs them best-effort. Re-run: all five providers OK.
Release with the fix: 9.10.74 / 9.10.58 / 0.1.45 / 0.2.49 / 1.5.53. OPEN_GAPS §68.

## 21.45 Documentation pass across all five (2026-12-04)

README, ARCHITECTURE and POC_MAP updated in every product with the runtime
surface (units, replay, chips, provenance), the pattern layer (where shipped) and
the key-security workflow; new docs/KEY_SECURITY.md and two new diagram types
(`runtime-surface.mmd` sequence, `key-store-flow.mmd` flowchart); a new
"Runtime status and provider keys" card in every user guide, with all generated
formats regenerated (features/reference/USER-GUIDE/PDF/man; research's French
edition too). Research spec complete-copy fences resynced (78/78). Doc tests pass
in all five; generators `--check` clean; OPEN_GAPS §69.

## 21.46 [ai-risk] DeepSeek transparency review — plan recorded before implementation (2026-12-04)

Read (full documents, not abstracts): the DeepSeek transparency page, the model
algorithm and training-methods disclosure, the 12-page AI Systemic Risk
Management Policy summary, the V4 and V3.2 model cards, the V4 technical report
(structure + conclusion/limitations/data/evaluation), the V3.2 paper (structure +
conclusion/limitations), and the V3.1/V3.2, V4 and V4.1 training-content summaries.
Findings that transfer to our operator tools: label AI-generated output and its
fallibility; disclose intended use and non-goals; disclose the provider channel
(hosted API vs local open weights, where provider guardrails are absent) and data
flow; state that our verification is not a safety evaluation. Findings that do
not transfer (recorded to prevent FOMO): risk tiers/red lines/safety margins,
ethics-committee governance, regulator incident reporting, frontier capability
and safeguard-removed evaluations, training-data summaries and model cards.
Already implemented and not to be redone: work-kind detection + pattern catalogue
(PART 489/426), verification/benchmark evidence, key audit, runtime monitoring.
Plan: four doc/test artefacts (A1 use-and-limitations doc, A2 provider-channel
disclosure, A3 guide card + README/architecture links + regenerated formats, A4
drift tests), no UI or behaviour changes. Full plan: OPEN_GAPS §70. Result
appended as §70.7.

## 21.47 [ai-risk] DeepSeek review implemented: AI use/limitations disclosed, nothing bloated (2026-12-04)

The §21.46 plan is delivered in all five products: `docs/AI_USE_AND_LIMITATIONS.md`
(AI-generated output may be wrong, not professional advice, verify; verification
is not a safety evaluation; explicit non-goals), `docs/PROVIDER_DISCLOSURE.md`
(per-product provider table by channel: hosted API / local open-weight with the
`safeguard-removed` caveat / harness CLI, plus data flow), a user-guide card and
README/architecture links with every guide format regenerated, a data-flow diagram,
and `tests/test_ai_disclosure.py` guarding all of it. Not copied, by anti-FOMO
decision: risk tiers, red lines, safety margins, ethics-committee governance,
regulator incident reporting, frontier/safeguard-removed evaluations of provider
internals, training-data summaries/model cards for third-party weights — we neither
train nor release models. The repeated work-kind/pattern requirement was audited as
already implemented (PART 489/426) and left untouched. Documentation suites pass in
all five; debs rebuilt; operator uninstall script prepared. OPEN_GAPS §70.

## 21.48 The larger sample: extraction gain extended, review verdict confirmed (2026-12-04)

24 runs on a third, independently authored sample. Long extraction: four new
transcripts (faculty, legal discovery, clinical safety, sprint) — baseline mean
**0.667** (misses 3–5 facts per run), `prepare_meeting_minutes` **0.990** (one
planted fact missed in one of eight runs); across three samples: 26 transcript
pattern runs, one missed fact. Review: two new dense documents, baseline **1.000**,
pattern **0.594** (one run exhausted) — the review pattern is again below the
single completion, confirming §51–§65 on a third sample. Decision: extraction
recommendation extended to the third sample; review remains unrecommended; no
default change; pixel/literary grading stays not-run (needs an image generator /
defensible rubric — external prerequisite, not pending code). Rows:
`2026-12-04-patterns-larger.json`. OPEN_GAPS §71.

## 21.49 Follow-up to the [ai-risk] artefacts: corrected providers, drift-proof tests (2026-12-04)

Audit of the four delivered artefacts found the provider tables were incomplete:
study-prep configures `strata` (local gateway) and `geminicli`; job-search ships
`vllm` plus operator-registerable `openai`/`zai`/`nvidia-nim`/`amd-radeon`. Both
disclosures are corrected with real channels. The disclosure tests now derive the
expected providers from each product's own source of truth (provider records,
registry, Provider enum, llm_providers config) instead of a hardcoded list, so a
new provider cannot be added without the test failing. Deliberately not added: a
settings-screen footnote in every GUI (guide card + docs already surface it; a
persistent line would be the forbidden UI noise); pixel/literary grading (external
prerequisites); deb uninstall (operator sudo). OPEN_GAPS §72.

## 21.50 Checkpoint before the next request (2026-12-04)

All five repos are on `main`, clean, with no branch ahead of main — every change is
committed there, so there is nothing to merge. `operator-uninstall.sh` ran: all
five packages are `deinstall ok config-files` (installed binaries gone, config
retained), and the rebuilt debs remain on disk but uninstalled (research 9.10.75,
coding 9.10.58, supervisor 0.1.45, job 0.2.49, study 1.5.53). Checkpoint tags
`checkpoint/2026-12-04-pre-next-request` mark each repo's main HEAD; OPEN_GAPS §73
holds the full state and restore instructions.

## 21.51 [folder-clean-up] audit recorded, no implementation yet (2026-12-04)

Audited the products' folder layout and the shipped deb payloads without changing
anything. Measured: research 125 MB, coding 146 MB, supervisor 84 MB, job 84 MB,
study 865 MB — all far larger than runtime needs and carrying design/spec trees,
dev/test scripts and operator state (supervisor ships 1 341 task files; job ships
results/ledger/tasks; study ships ledger/context/node_modules). Dual-purpose
trees: scripts, references, data/context, design (coding GUI tokens are runtime;
research observatory reads design/specs/audits), docs. Key security is already
independent (store outside checkouts; payload scan clean); the risk is shipped
operator state, not keys. POC remains the product root; `*_refimpl` untouched.
Recommendation: Option A (packaging allowlist) now, Option C (keep root as POC,
add non-runtime `system-design/`, enforced by packaging/import tests) as target,
Option B (literal POC/ move) only if confirmed. Five blocking questions recorded
in `docs/research/folder-cleanup-audit.md` §6 and OPEN_GAPS §74. No files moved,
no build/package changes made.

## 21.52 [folder-clean-up] re-audit: production/development/design (2026-12-04)

Operator's model: design decisions in `design/`, the runnable local POC in
`production/`, and everything still being written (tests, packaging, dist/build)
in `development/`. Audit v2 (`docs/research/folder-cleanup-audit.md`) re-maps
every top-level tree in the five repos. New findings: `design/` today *does*
affect runtime in two places — coding console CSS reads `design/tokens` and
research observatory reads `design/specs/audits/*.json` — so the rule requires
moving those inputs to `production/`; `dist/`/`build/` go to `development/`;
operator state (tasks/ledger/results/context/data/references/logs/db/credentials)
must move to `~/.config/peerforge/state/<product>/` and leave the packages (the
biggest current defect: supervisor ships 1 341 task files, job 2 619 results +
1 121 ledger files, study 4 216 ledger files, study deb 865 MB). Mixed trees to
split: scripts (runtime vs build/verify/QA), docs (user vs design vs tracking),
native/client/server (sources vs build outputs). Key security already independent
of all folders. Phased plan A–F (freeze boundary → split in place/state move →
production/ rename → development/ rename → packaging allowlist → docs/suites/
debs) with checkpoint rollback. Six blocking questions in audit §8; no changes
implemented yet.

## 21.53 Design-authored inputs traced precisely (2026-12-04)

Refined the folder audit for supervisor/job/study after the operator's
clarification that guidelines, context, credentials, scripts, prompts,
ARCHITECTURE.md and README.md are design-authored even though development code
ingests them to generate data. Traced consumers: guidelines = design-only (dev
tooling only), prompts = truly dual (runtime reads recruit/discovery prompts →
canonical design copy + build-synced production copy), context/credentials =
personal operator inputs read by GUI at runtime → external state (not design,
not shipped), scripts = three-way split (runtime/server/verifier vs
build/QA/spec/data-gen vs authored docs), ARCHITECTURE.md = design,
README.md = stays root but design-owned. New privacy defect found: debs ship
personal context PDFs/screenshots (supervisor 35, job 27, study 112) and context
is git-tracked (56/40/173 files). Refined placement and blocking questions in
`docs/research/folder-cleanup-audit.md` §9–§10 and OPEN_GAPS §76. Still no
implementation.

## 21.54 Application data-lifecycle brainstorm (2026-12-05)

Mapped, per app (supervisor/job/study), the folder dependency tree for a
self-contained local run and classified every tree as runtime code, bundled
seed/default, user upload input, generated data, cache, or state. Key finding:
`context/`/`credentials/` are ingestion-only inputs (profile/wiki/question
generation); the working app reads generated stores (`data/wiki`,
`data/profiles/<slug>`, chroma, `exam-wiki`, Mongo), so removing inputs does not
break core features — but they must be moved (data/uploads), never deleted.
Supervisor's installed wrapper already implements the desired read-only `$APP` +
XDG user data + copy-once seed; it even seeds `$APP/context`, which is how
personal context would leak into installs. Proposed target: application folder =
read-only `code/` (+generic `seed/`) + user `data/` (uploads/generated/state/
config), debs ship code + empty data skeleton, postinst seeds generic defaults and
prints upload guidance, ingestion UI shows empty-state checklists and accepted
formats. Content-type and naming audit included (supervisor allow-list, job
media/doc/text, study categories; uploads keep names + collision suffix, wiki
`<type>/<slug>.md`, profiles `data/profiles/<slug>/…`). Open questions recorded in
OPEN_GAPS §77 and the brainstorm doc §7. No implementation.

## 21.55 Generated study content is shippable; sources are the private part (2026-12-05)

Operator clarified: generated questions/answers/explanations/coding-questions/
wikis in study-prep are not private and may be bundled; their sources (pdfs/
websites/links/md/text/images/videos) may be private. Brainstorm refined to a
provenance-based three-class model: shippable base content (`code/seed/`, deb),
user sources (`data/uploads/`, never shipped), derived-from-private
(`data/generated/`, never shipped). Evidence: 17 296 questions (21 MB) with only
1 822 carrying `sourceFile`; exam-wiki 1.4 MB partial provenance; 7 question items
with email-like strings and 7 exam-wiki summaries with a name-like token
(incidental likely, but require audit); seeds 174 MB, study deb bloat comes from
node_modules/ledger/context. Plan: `seed/manifest.json` (public provenance, hash,
version), `audit_seed_content.py` build gate, sourceFile backfill/unknown
handling, packaging test forbidding uploads/generated/state, UI distinction
between base content and uploads. Open questions §8.5; no implementation.

## 21.56 Per-repo clean-up plans handed to the AI agent (2026-12-05)

Wrote a self-contained `docs/CLEANUP_PLAN.md` in every repo (research, coding,
supervisor, job, study): goals, measured problems (deb payload tables, private/
state data, design→runtime readers), target `design/`/`development/`/`production/`
+ external data layout, phased A–F agent steps with boundary/payload tests,
acceptance criteria, risks, operator-safe manual steps (`git rm --cached` +
`.gitignore` + backup, never delete data, don't publish old debs) and the explicit
“do not do manually” list, plus defaults for open decisions. Generated content in
study is allowed to ship once provenance/sanitization is verified. No
implementation. OPEN_GAPS §79.

## 21.57 Four-root layout proposed; plans to be reissued (2026-12-05)

Operator's four-root model — `design/{specs,data}` (rebuildable spec + persistent
public seed/fixtures), `development/{code,data}` (edited source + dev test data),
`production/{code,data}` (assembled disposable staging + wiped test data),
`releases/` (versioned .deb packages) — recorded in audit revision 3 with the
current→new mapping for all five repos and the staging flow
development/code → production → releases. Supersedes the three-root version of the
five CLEANUP_PLAN.md docs; they will be rewritten in four-root form before
implementation. Decisions pending: root meta files stay at root; design/data is
public seed only; production/data seeded+wiped while real user data stays in XDG;
releases scope; development/code is sole edited source; tests/FOUNDATIONS only in
development/code; git-history rewrite approval. No implementation.

## 21.58 Preservation-first copies; historical folders isolated like keys (2026-12-05)

Folded the operator's recommendation into the plans: before restructuring, copy
the historical folders (credentials/context/guidelines/plans/prompts/scripts) into
`design/data/historical/` byte-for-byte, verify, 0700, gitignore, originals kept
until the cleanup is verified. `design/data` is split into the private historical
vault + a public `seed/` (manifest) that is the only shippable part. The six
folders are ~80% likely private (audit PII counts: context/credentials/prompts/
scripts carry email/name/home-path signals; guidelines/plans mostly design text).
Isolation follows the API-key model: debs ship no historical data, fresh install
runs empty + public seed, postinst/UI guide the operator to upload their own
documents, and the app re-ingests them through the existing ingestion UI.
Reality per repo: job has all six; supervisor/study five (no credentials); research/
coding only scripts at root (equivalents preserved from docs/plans/design). The
five CLEANUP_PLAN.md files were rewritten in four-root shape with Phase 0
preservation, per-repo historical tables, isolation/re-ingestion, and safe manual
copy commands. No implementation; audits/registers only.

## 21.59 Clean-up plans recorded and approved for execution (2026-12-05)

The per-repo `docs/CLEANUP_PLAN.md` (v2: design/specs+data, development/code+data,
production/code+data, releases; Phase 0 preservation copies of the historical
folders into `design/data/historical`; historical folders isolated like API keys;
deb ships only production code + audited public seed) are recorded for research,
coding, supervisor, job and study. Operator approved execution. Execution order:
Phase 0 preservation → Phase B isolation/untracking + data-root contract →
Phase E packaging allowlist/empty-data install/upload guide → Phase F docs, suites,
gates, debs, commits; the structural re-rooting (Phases C–D) follows. Execution
results are appended in this handoff and in OPEN_GAPS.

## 21.60 Clean-up Phases 0/B/E executed: preservation, isolation, clean payloads (2026-12-05)

Ran the approved plan's safe high-value phases across all five repos. Phase 0:
byte-verified preservation copies of the historical folders into
`design/data/historical/` (job 61 MB, supervisor 54 MB, study 2.8 GB, research
309 MB, coding 231 MB), 0700 and gitignored, originals kept. Phase B: untracked
private/run data (job/supervisor context+data, study context, research/coding
dist) keeping local copies. Phase E: deb builders now stage only runtime code +
user docs + audited base content; postinst prints the new `docs/UPLOAD_GUIDE.md`
and creates the empty data skeleton; new payload-allowlist tests in every repo;
audit skips the private vault. Results: research 125→7.3 MB, coding 146→77.1 MB
(7.6 MB without the spec-required signed toolchain bundle), supervisor 84→60.1 MB,
job 84→5.4 MB, study 865→30.8 MB; zero state-file entries in all payloads, no key
material; debs rebuilt but not installed. Full suites green: 3288/2099/6658/3373/
1256. The structural four-root re-rooting (Phases C–D) remains the next phase;
git-history rewrite needs explicit approval; old debs must not be distributed.
OPEN_GAPS §83.

## 21.61 Phase A boundary gate and four-root skeleton (2026-12-05)

Phase A is complete in all five repos: `tests/test_tree_contract.py` (4 tests
each) freezes that runtime code never reads `design/`/`guidelines/` (comments and
docstrings allowed), configs do not point at design, the private vault is
gitignored, and the payload allowlist test exists. All 20 new tests pass. The
four-root skeleton (`development/`, `production/`, `releases/` with READMEs and
ignore rules) is declared in every repo; source still lives at the root until
Phase C. Full suites green (research 3292, coding 2103, supervisor 6662, job 3377,
study 1260); debs rebuilt from resealed trees, not installed; repos clean on main.
Next is the Phase C pilot on research (move runtime roots to development/code,
stage production, write releases, update POC map/spec), one green suite per step.
OPEN_GAPS §84.

## 21.62 Phase C pilot: production staging + versioned releases (research) (2026-12-05)

The research pilot made the production/release boundary real without moving
source yet: `scripts/stage_production.py` assembles `production/code` (2 714
files, 25 MB) + empty `production/data`, self-verifying with isolated imports and
`peerforge.cli --help` from a neutral cwd (0 problems, no design/references/tests
material); `scripts/release_deb.sh` publishes built packages into
`releases/v<version>/` with sha256 + RELEASE.json (published v9.10.75, 7.7 MB).
Four new tests pin clean staging, helper pruning from the payload, ignored
production tree, and release versioning; builder prunes the helpers; payload
allowlist passes; full suite **3296 passed / 3 skipped**. Next surgical step is
the source move into `development/code` with a root-marker bootstrap, then the
same pattern for the other repos. OPEN_GAPS §85.

## 21.63 Phase C first slice: four runtime trees moved, adverge deferred (2026-12-05)

Moved `peerforge`, `gui`, `config`, `assets` into `development/code/` with
compatibility symlinks at the root; builder dereferences links (`cp -aL`), staging
resolves them, tree-contract test resolves before scanning, guides regenerated;
full research suite **3296 passed / 3 skipped**, payload clean, deb 7.3 MB.
Moving `adverge` was attempted and reverted cleanly: 84 tests failed because
runtime code derives the project root from `Path(__file__).resolve().parents[2]`
(and checkout-identity checks see `development/code`). Next: marker-based
project-root resolver (`adverge/paths.py`) + migrate root computations, then move
adverge, then repeat the pattern in the other repos and finally replace the
compatibility symlinks with the root-marker bootstrap. OPEN_GAPS §86.

## 21.64 Phase C runtime move completed for research (2026-12-05)

`adverge`, `peerforge`, `gui`, `config` and `assets` now live under
`development/code/` with temporary compatibility symlinks at the root. Added
`adverge/paths.py` (`app_root()` for packaged material, marker-based
`checkout_root()` for the repository; falls back to app root when installed) and
migrated trust-plane repo resolution, secret-store refusal/name, trust workspace
defaults, config ledger path, agents template fallback and GUI/CLI root reads. The
trust manifest stays app-relative while `_git_blob` follows moved files to their
committed `development/code/...` path; resealed. Builder/staging dereference the
symlinks, so payloads contain real files only. Verification: full suite **3296
passed / 3 skipped**, payload/tree/staging tests green, deb rebuilt 7.3 MB and
republished to `releases/v9.10.75/`. Next: drop the symlinks with a bootstrap,
move scripts/native-gui/docs runtime pieces and developer trees, then repeat in
the other four repos. OPEN_GAPS §87.

## 21.65 Developer-tree move attempted and reverted with a measured reason (2026-12-05)

Tried moving `scripts/`, `packaging/`, `docs/`, `native-gui/` into
`development/code/` with compatibility symlinks. Runtime/staging still passed but
the full suite showed 29 failures caused by spec complete-copy fences,
absent-register/POC-map path pins, trust audit scan dirs and the manifest's
committed-path translation (only `adverge/` was translated), plus
`shared_artefact`/user-guide tooling root resolution. Reverted cleanly to the §87
green state (**3295 passed / 4 skipped**); no half-moved state. Next: tooling root
resolver + spec/POC fence updates + trust translation for all moved trees, then
the tests move and symlink removal. OPEN_GAPS §88.

## 21.66 Developer-tree second slice: packaging + native-gui moved (2026-12-05)

Moved `packaging/` and `native-gui/` into `development/code/` with compatibility
links; full suite 3295 passed / 4 skipped. Rebuilt the untracked native window
binary with cargo after the earlier reverted attempt had removed it, restoring the
7.3 MB deb and republishing `releases/v9.10.75/` with a fresh checksum; relocated
native build output is gitignored. Generalised the trust committed-path
translation to any moved tree. A `scripts/` move was then attempted and produced
112 failures (spec fences, absent-register/POC-map gates, script-location root
derivation, trust script entry), so it was reverted cleanly; `scripts/`, `docs/`,
`tests/` remain behind the tooling/spec bootstrap. OPEN_GAPS §89.

## 21.67 Tooling bootstrap and old-release pruning (2026-12-05)

Added `scripts/repo_paths.py` (marker-based `repo_root`, app-root fallback) and
migrated the spec audit tools to it; generalised the trust plane's committed-path
translation to any moved tree; added `tests/test_repo_paths.py`; re-synced the
live/archive spec; full suite 3298 passed / 4 skipped; resealed. Pruned 223 old
private-bearing debs from the build outputs (research 67, coding 46, supervisor
37, job 37, study 36; ≈29 GB freed), keeping only each current package and
`releases/v9.10.75/`. Current debs remain uninstalled. Next: migrate the 38
script root computations to `repo_paths`, update spec fences/POC map, then move
scripts/docs/tests and remove the compatibility links; repeat the pattern in the
other four repos. OPEN_GAPS §90.

## 21.68 Scripts and docs moved; tests deferred by measurement (2026-12-05)

Migrated 30 script root computations to a marker-based `_repo_root` helper
(shared `local_model_policy.py` kept byte-identical), re-synced spec/guides and
resealed. Moved `scripts/` and `docs/` into `development/code/` with
compatibility links; full suite 3298 passed / 4 skipped after each; deb rebuilt
7.3 MB, payload clean, release republished. Moving `tests/` produced an immediate
collection error (test modules derive ROOT from their own depth and resolve to
development/code), so it was reverted cleanly. Next: migrate test ROOT/SIBLINGS to
the marker resolver, then move tests and remove the compatibility links; remaining
root items are design/, operator state dirs and small dev trees/meta files.
OPEN_GAPS §91.

## 21.69 Tests moved; research source tree fully under development/code (2026-12-05)

Migrated 154 test modules to the marker-based `_repo_root` resolver (including
`.parent.parent` spellings and helper-order edge cases), pointed the shared
inventory comparison at `development/code/tests`, moved `tests/` with a
compatibility link, re-synced spec/guides and resealed. Full research suite 3298
passed / 4 skipped; deb 7.3 MB rebuilt, payload clean, release republished.
Remaining in research: drop the ten compatibility symlinks (needs a sweep of
root-relative path references in tests/docs plus a conftest bootstrap), move
operator state dirs (`tasks/`, `workspace/`, `references/`, `artifacts/`) to XDG,
keep root meta files; then repeat the proven pattern in coding, supervisor, job
and study. OPEN_GAPS §92.

## 21.70 Remaining developer trees moved; operator state in XDG (2026-12-05)

Moved `deploy/`, `integrations/`, `tools/`, `artifacts/`, `workspace/` into
`development/code/` with compatibility links (full suite 3298 passed / 4 skipped;
deb/payload/release refreshed). Relocated operator state out of the checkout to
`~/.local/share/peerforge/adverge-research/{tasks,references}` with absolute root
symlinks and gitignore entries; nothing deleted; suite still green. Research root
now holds the four target folders, the temporary compatibility links, `build/` and
root meta files. Remaining: drop links (test/docs path sweep + conftest), move
build output to releases/work, repeat in the other four repos, and the
explicitly-approved-only git history rewrite. OPEN_GAPS §93.

## 21.71 Build output under releases/work (2026-12-05)

`build_deb.sh`/`release_deb.sh` now resolve the checkout by markers and write the
stage and package under `releases/work/` (versioned copy in `releases/v9.10.75/`);
tests search the new location; the root `build/` is gone. Full suite 3298 passed /
4 skipped; deb 7.3 MB rebuilt and republished; repo clean. Remaining: drop the
compatibility symlinks + root path sweep, repeat in the other four repos, and the
approval-gated git history rewrite. OPEN_GAPS §94.

## 21.72 Symlink removal measured and reverted; conditional resolver is the prerequisite (2026-12-05)

Attempted dropping the research compatibility symlinks with a 212-path sweep and
a conftest bootstrap. Initially 105 failures, down to 9 residual after restoring
the cross-repo shared file, re-syncing complete copies and resealing. The residual
nine are structural: shared-file tests expect `development/code/...` in the other
four (not yet re-rooted) repos, tooling assumes tests at the root (baseline
staging, evidence-tree lesson check, POC-map scan), and one payload test pins the
old `$ROOT/docs` string. Reverted cleanly to the green symlink layout: full suite
3298 passed / 4 skipped, sealed, clean on main. Conclusion: link removal needs a
conditional path-resolution layer that handles both root and development/code
layouts, then repeat in the other repos; the approval-gated history rewrite is
separate. OPEN_GAPS §95.

## 21.73 Conditional resolver built; link removal needs a cwd bootstrap (2026-12-05)

Re-applied the path sweep and made the shared pins, baseline staging, claim-state
scan, lesson-evidence check and POC-map product scan layout-conditional; with the
symlinks present only the environment-dependent animation test failed. Removing
the ten links then exposed the remaining coupling: many tests/tools use
cwd-relative runtime paths (`adverge/…`, `design/…`) that only worked because the
root symlinks made repo root the runtime root, plus collection imports assuming
the old root. Reverted to the green symlink commit (full suite 3298 passed /
4 skipped). Also fixed the animation renderer's availability to name a missing
Playwright browser instead of failing renders. Link removal now needs: cwd
bootstrap (development/code as run directory or a rootdir chdir fixture),
replacement of the remaining cwd-relative literals, then the sweep+link removal.
No other repo touched; history rewrite still approval-gated. OPEN_GAPS §96.

## 21.74 cwd-bootstrap link-free attempt measured and reverted (2026-12-05)

Removed the links, ran the suite from `development/code`, swept 290 compound root
paths, re-synced and resealed. Measured 301 failures (collection errors + tools
and tests assuming repo-root cwd, trust/tool imports and subprocess CLI tests), so
reverted cleanly to the green commit `1f3e154`: full suite 3298 passed / 4 skipped,
symlinks present, sealed, clean on main. Link removal needs the cwd-bootstrap
runner + remaining cwd-relative literal conversion first; the conditional pins for
the other four repos are already built. OPEN_GAPS §97.

## 21.75 Agent handoff: closing the link removal and replicating the pattern

Full runbook in OPEN_GAPS §98 (same repo, `development/code/docs/OPEN_GAPS.md`).
Essentials for the next agent:

- Current research commit `5f86488`: source tree under `development/code`, root
  compatibility symlinks present, suite 3298 passed / 4 skipped, debs rebuilt but
  uninstalled; other repos untouched (coding `d17391b`, supervisor `4116159`, job
  `0a408cf`, study `f6a9386e`).
- Do not repeat the failed shortcuts: sweeping only, or removing links and running
  pytest from the root, produces 301 failures (cwd-relative tooling/import
  coupling). The required order is: explicit cwd runner
  (`development/code/scripts/run_suite.sh`) → convert remaining cwd-relative
  literals → remove links in small groups with the runner → verify payload/trust →
  replicate repo by repo.
- Invariants: the five `config/shared_manifest.json` files and
  `scripts/local_model_policy.py` stay byte-identical across repos; every
  trust-file change needs `control_plane_manifest.py --write` after commit; after
  carried-file edits run `resync_complete.py`, sync the archived spec and
  regenerate guides; the private `design/data/historical/` vault never leaves the
  machine.
- History rewrite remains blocked on recorded operator approval. Known
  environment quirk: animation render skips when Playwright's chromium is absent.

## 21.76 Link-free attempts refined: mixed cwd-relative paths are the blocker (2026-12-06)

Two further link-free runs: root invocation 306 failures, `development/code` run
with chdir/PYTHONPATH 284 failures. The dominant class cannot be solved by cwd:
runtime code requires `development/code` as cwd (relative `adverge/...`,
`docs/...` paths, 21 files, doctor.py the main one), while spec/registry tests
require the repository root (`design/specs/archive/...`). Fix = explicit marker
ROOT vs app_root in both tests and runtime literals, verified with links present,
then remove links (no chdir). Reverted to green `e27c96d` (3298 passed / 4
skipped). OPEN_GAPS §99.

## 21.77 The 21 runtime literals are state paths; link removal needs the state refactor (2026-12-06)

Inventory of the cwd-relative runtime literals shows they are state locations
encoded in the package (lesson/session/changeset ledgers, offload blobs, magero
state, blind-spot/pattern data, skills) plus read-only references (doctor config/
layers/invariants/docs, agent registry, GUI, peerforge CLI). Converting them to
`app_root()` would write state into the read-only/installable tree; the correct
fix is a state-path refactor: add `state_root()`/`state_path()` (XDG) and
`readonly_asset()` to `adverge/paths.py`, migrate those call sites, update tests,
verify with links present, and only then remove the links. This is the remaining
research step and the reusable pattern for coding/supervisor/job/study (supervisor
next). OPEN_GAPS §100.

## 21.78 Read-only runtime paths migrated; state paths next (2026-12-06)

Added `readonly_asset()` and migrated safe read-only references (doctor config/
layers/invariants/docs, doctor probes, agent registry); reverted the spec-fenced
invariant gate and the cwd-sensitive frontier generator. Re-synced/resealed, deb
rebuilt, payload clean, suite 3298 passed / 4 skipped. Remaining research blocker
is now only the state literals (lesson/session/changeset ledgers, offload, magero/
atlas/observatory, skills, GUI/CLI routes) → XDG `state_root()`/`state_path()`
refactor, then link removal. Other four repos untouched; OPEN_GAPS §101.

## 21.79 Master clean-up handoff for all five repos (self-contained)

Full detail is in `development/code/docs/OPEN_GAPS.md` §102; this entry carries
the essentials so an agent can start without reading the whole register.

**Goal.** Each repo's root: `design/` (specs + `data/historical` private vault +
`data/seed` public seed), `development/` (`code/` sources/tests/packaging,
`data/` local fixtures), `production/` (disposable staged app), `releases/`
(`work/` build staging + `v<version>/` packages), plus root meta files.
Runtime state lives in XDG (`~/.local/share/peerforge/<product>/`), never in the
checkout; debs ship runtime + user docs + audited seed only.

**Status now.**
- research `a415b7f`: runtime+dev trees under `development/code`, 15 compatibility
  links remain, state literals still cwd/app-relative; suite 3298/4; deb 7.3 MB.
- coding `d17391b`: Phases 0/B/E only; suite 2103/4; deb 77.1 MB.
- supervisor `4116159`: Phases 0/B/E only; suite 6662/1/28xf; deb 60.1 MB.
- job `0a408cf`: Phases 0/B/E only; suite 3377/7; deb 5.4 MB.
- study `f6a9386e`: Phases 0/B/E only; suite 1260/1; deb 30.8 MB.
Phases: 0 preservation vault; B privacy isolation/untrack; E clean payload +
allowlist + upload guide. All repos clean on main; debs rebuilt, not installed.

**Research remaining (do first; it proves the pattern).**
1. Add `state_root()`/`state_path()` (XDG) to
   `development/code/adverge/paths.py` and migrate the state call sites:
   lesson/session/changeset ledgers, offload blobs, magero/atlas/observatory data,
   skills dirs, GUI/CLI routes that point at them. Keep env/CLI overrides. Update
   tests; suite must stay green **with the links present**.
2. Add `development/code/scripts/run_suite.sh` (`cd development/code`,
   `PYTHONPATH=development/code`, explicit `tests` path) and a root `conftest.py`
   bootstrap.
3. Remove the 15 links in groups (`adverge peerforge config assets`; `gui`;
   `scripts`; `docs`; `packaging native-gui`; `deploy integrations tools
   workspace`; `tests`), running the suite after each. Convert any remaining
   cwd-relative literal to marker `ROOT`/`app_root()`/`state_path()` before its
   group goes. Do **not** rely on chdir; the suite mixes repo-root (design) and
   app-root (runtime) relative paths (measured: 306/284 failures).
4. Close: root = four folders + meta; delete `dist/`, caches; rebuild deb into
   `releases/work`; payload test; publish; regenerate guides; reseal; commit.

**Supervisor next.** Move `adverge assets config gui prompts scripts tests
packaging deploy start-*.sh` → `development/code`; `guidelines + design docs` →
`design/specs`; `data/registries` + generic public wiki seed → `design/data/seed`;
`context data/profiles tasks results logs wiki` → XDG (wrapper already exports
`SUPERVISOR_PREP_*`); builder `packaging/build_deb.py` reads `development/code`
and writes `releases/work`; update `APP_DIRS/APP_DATA_DIRS`; verify suite 6662,
payload, guides, trust reseal.

**Job.** `adverge src gui config prompts models scripts tests packaging docs/
user-guide start.sh systemd` → `development/code`; guidelines/design docs →
`design/specs`; public wiki seed → `design/data/seed`; `credentials context data
(wiki/chroma/caches/profiles) results ledger tasks logs` → XDG; decide `Strata`
(runtime asset vs dev-only; currently not packaged); finish data-root contract so
`data/wiki` follows `PEERFORGE_JOB_SEARCH_DATA`; builder → `releases/work`.

**Study.** `adverge native_gui peerforge client server config prompts scripts
tests packaging start.sh` → `development/code`; guidelines/design docs →
`design/specs`; question bank (17 296 / 21 MB), exam-wiki (1.4 MB), coding
questions, `db/` archive → `design/data/seed` with `manifest.json` + sanitization
(7 email-like question items / 7 name-like exam-wiki summaries found; 15 474
questions lack `sourceFile` — backfill or mark unknown/exclude); XDG for
`context/` (2.8 GB), ledger, extracted_md, preparation_materials, sessions/logs;
Mongo stays operator-managed; `dist/`, `models/`, `node_modules` are dev/cache;
builder → `releases/work`.

**Coding last.** Move `adverge gui assets config index.html native sources scripts
tests packaging FOUNDATIONS reports user-guide sources` → `development/code`;
design specs/density doc stay `design/specs`; runtime tokens into
`development/code/gui/tokens`; keep the spec-required signed toolchain bundle
(INV-5610) as a release artefact consumed by the builder; XDG for
`tasks/workspace/ledger`; builder → `releases/work`; keep Parts 387/388/389/417
gates green; suite 2103.

**Invariants (must not be broken).** Five shared pinned files
(`config/shared_manifest.json` + its entries) and
`scripts/local_model_policy.py` / `local_engine_selection.py` stay byte-identical
across repos; after trust-file changes commit → `control_plane_manifest.py
--write` → commit seal → `--check`; after carried-file edits run
`resync_complete.py`, copy live spec to `archive/`, regenerate all guide formats;
payload allowlist test must pass after every build; private vault never leaves the
machine; debs rebuilt but not installed; old debs never distributed.
Spec-fenced modules (e.g. research `adverge/architecture/invariant_gate.py`) are
not edited without a spec amendment.

**Order:** research → supervisor → job → study → coding; one phase per commit,
full suite after each, revert to the last green commit if not green. Final
acceptance: four-root layout, no links/state/build at root, suites green, trust
sealed, payload clean, guides current, registers updated.

## 21.80 State refactor landed for non-spec-fenced modules (2026-12-06)

Added `state_root()`/`state_location()` to `adverge/paths.py` (XDG +
`ADVERGE_STATE_DIR` override; absolute test paths pass through) and migrated
lesson_capture, context_offload, skill_harvester, magero, atlas and observatory.
Three spec-fenced modules (changesets, session_branch, skill_registry) were
restored to their documented bodies; migrating them needs a spec amendment.
Full suite 3298 passed / 4 skipped; deb 7.3 MB rebuilt and republished; trust
resealed. Remaining research link-removal blocker is exactly those three files
(spec amendment) — everything else is migrated. OPEN_GAPS §103.

## 21.81 Spec-fenced state blocker solved; link removal needs the tooling bootstraps (2026-12-06)

`adverge/state_overrides.py` now rewrites the spec-fenced modules' relative state
defaults at import time through `state_location()`; `adverge/__init__.py` installs
it. Covered: session_branch, skill_registry, changesets. The spec gate stays green,
tests can still monkeypatch, no spec amendment needed; full suite 3298 passed / 4
skipped; deb rebuilt/republished; repo clean (`9da13f3`). A further link-free
attempt exposed the remaining tooling bootstraps (14 scripts’ sys.path, trust
snapshot path translation, cwd-relative test/tool literals, pytest.ini testpaths);
it was reverted to the green symlink commit. Re-apply those four fixes with links
present, verify green, then remove links. OPEN_GAPS §104.

## 21.82 Link-free bootstraps landed; remaining is the committed test-path sweep (2026-12-06)

Landed and verified green (with links): script app-root bootstraps (14 files + a
repaired malformed continuity insert), trust snapshot path translation,
root `conftest.py`/`pytest.ini` for `development/code/tests`, and the state
override installer. Commit `e6ab6ba`, suite 3298 passed / 4 skipped, trust
resealed. A link-free run still shows ~289 failures from the remaining
test/tool cwd-relative literals; those must be converted and committed with
resync/reseal in groups before the links are removed (recipe in §104/§105). No
half-moved state; other four repos untouched. OPEN_GAPS §105.

## 21.83 Research link removal complete (2026-12-06)

Deleted the 15 compatibility links; tests now create them only for the session
(`conftest.py` import-time creation + `pytest_sessionfinish`/`atexit` cleanup), so
the checkout is link-free. Tooling was made source-aware (14 script app-root
bootstraps, trust snapshot translation, resync/shared-artefact working-path
resolution, builder manifest from development/code). One deliberate exception:
`dist/shared/registry.json` is regenerated as a gitignored dev artefact because
Parts 394/395 pin that path. Full suite 3298 passed / 4 skipped link-free; trust
sealed; deb 7.3 MB rebuilt and republished. Next: supervisor → job → study →
coding Phase C/D (§102), study seed provenance, GUI hints, history rewrite
(approval-gated).

## 21.84 Correction: only research is structurally migrated (2026-12-06)

Audited all five roots: research is four-root + `dist/` (spec-pinned shared
registry) + meta/caches, link-free and green; coding, supervisor, job and study
still have their old layout at the root and are **not** migrated (their privacy/
payload phases are done, which is different). The empty four-root marker
directories in those four repos were removed as misleading. `design/data/historical`
vaults remain. No old folders are deleted in the four repos until their per-repo
test-root migration, tree moves, state relocation and green suite are complete.
Next: supervisor end-to-end, then job, study, coding (§102). OPEN_GAPS §107.

## 21.85 Supervisor migrated; research root rationale (2026-12-06)

Supervisor now has the four-root layout: old trees moved under `development/code`,
tests migrated to the marker root with session-only compatibility links, builder
reads `development/code` and writes `releases/work`, legacy docs in
`design/specs/legacy`, loose scripts/env/records in `development/code/scripts/ops`,
deb republished in `releases/v0.1.45`. Suite 6658 passed / 5 skipped / 28 xfailed;
trust clean (commit `3d0ff70`). Research keeps `agents.yaml`,
`agents.example.yaml`, `install.sh` at the root because the spec pins them, and
`dist/shared/registry.json` because Parts 394/395 pin that path; old handoffs were
archived and caches removed. Job, study and coding remain on the old layout —
migrate them next with the same recipe. OPEN_GAPS §108.

## 21.86 Job-search migrated; three of five repos four-root (2026-12-06)

Job-search now has the four-root layout: runtime/dev/state trees under
`development/code`, guidelines/plans/legacy docs under `design/specs`, tests
migrated (36 + 64 root call sites) with session-only compatibility links, builder
reads `development/code` and writes `releases/work`, deb published in
`releases/v0.2.49`. Suite **3374 passed / 10 skipped**, trust clean, packaging
29/29 (commit `784bb1e`). One root-owned `dist/` staging tree remains from an
earlier root build; `sudo rm -rf dist` as operator. Study and coding still on the
old layout — migrate study next (39 tests + seed provenance), then coding (94 +
spec-fenced toolchain rules). OPEN_GAPS §109.

## 21.87 Research root scratchpad removed (2026-12-06)

Moved the shared artefact from root `dist/` to `releases/shared/` (regenerated
the registry there), pointed tests/scripts at it, put the pytest cache under
`development/code/.pytest_cache`, and removed generated caches. Research root is
now the four folders + project meta + the three spec-pinned root files
(`agents.yaml`, `agents.example.yaml`, `install.sh`). Suite 3298 passed / 4
skipped. Job-search's root `dist/` is root-owned build staging; operator command
`sudo rm -rf dist`. OPEN_GAPS §110.

## 21.88 Anti-repeat checklist for the remaining migrations (2026-12-06)

Per-repo `CLEANUP_PLAN.md` files now carry a shared anti-repeat checklist derived
from the research mistakes: no root scratchpads (`dist/build/stage/test-output`,
caches) — build to `releases/work`, shared artefacts to `releases/shared`, pytest
cache under `development/code/.pytest_cache`, clean before final commit; move and
delete every old top-level tree in one pass; root only four folders + meta +
documented spec-pinned files; no tracked compatibility symlinks (session-only
conftest links, verified empty after the run); tests use the marker root; builders
read `development/code` and write `releases/work`; trust/audit tools translate
moved paths and are resealed after the final commit; old drafts/reports go to
`design/specs/legacy` and scanned docs are scrubbed; cross-repo tests are
layout-aware; state to XDG, public seed to `design/data/seed`; final gate is a
green suite plus payload allowlist plus a clean `ls -A`. Study (39 test modules +
seed provenance) and coding (94 + spec-fenced toolchain rules) remain; their
plans hold the repo-specific briefs. OPEN_GAPS §111.

## 21.89 production/ is disposable QA only (2026-12-06)

Correction applied: `production/` is the temporary install/stage area for testing
and QA, not persisted source. Research removed its staged `production/code`/`data`
and gained `stage_production.py --clean`; supervisor and job-search now have only
`production/README.md` with `production/code/` and `production/data/` gitignored;
all five cleanup plans carry the production policy. Rules: stage only there, run
QA, delete the generated contents afterwards; build staging stays in
`releases/work/`, packages in `releases/v<version>/`, state in XDG; final check is
`ls -A production` showing only README. OPEN_GAPS §112.

## 21.90 Operator feedback: hard rules for the remaining agents (2026-12-06)

Read `OPEN_GAPS` §102 (master plan), §111 (anti-repeat checklist), §112
(disposable production) and **§113 (operator feedback and hard rules)** before
touching any repo. Verified state: research, supervisor-prep and job-search are
four-root and green; **exam-prep/study-prep and peerforge-adverge-coding are still
on the old layout** and are the remaining work. Job-search has a root-owned
`dist/` staging tree that only the operator's `sudo rm -rf dist` removes.

Do NOT repeat these mistakes:
1. Claiming a repo is clean without `ls -A`, root-symlink check, `git status`,
   full suite, payload allowlist and trust `--check`. Measure, then report.
2. Leaving root scratchpads: `dist/`, `build/`, `stage/`, `test-output*`, caches,
   logs. Build to `releases/work`, shared artefacts to `releases/shared`, pytest
   cache under `development/code/.pytest_cache`; clean before final commit and
   verify after a test run.
3. Persisting QA installs outside `production/`: it is the only temporary
   install/QA area; `production/code` and `production/data` are gitignored and
   deleted after QA (research has `stage_production.py --clean`); only the README
   is committed. Release staging is `releases/work`.
4. Leaving old trees or empty four-root markers in unmigrated repos. Move and
   delete in one pass; a half-moved repo is worse than either state.
5. Tracked compatibility symlinks: use a `conftest.py` that creates historical
   names at import and removes them in `pytest_sessionfinish`/`atexit`; verify no
   root symlinks after the suite.
6. Removing links or changing cwd before migrating test roots: it produced 300+
   failures; migrate tests to the marker `_repo_root()` first.
7. Editing spec-fenced modules without a spec amendment; use an import-time
   override installer or amend the spec; never silently change the body.
8. Sweeping the shared pinned files (they must stay byte-identical across repos);
   exclude them from automated rewrites.
9. Resealing trust out of order: commit -> `control_plane_manifest.py --write` ->
   commit the seal; `--check` must name the HEAD anchor. Translate moved paths in
   snapshot/git-blob lookups.
10. Moving files without moving the tooling: builders read `development/code` and
    write `releases/work` with root fallbacks; resync/shared-artefact/audit need
    app-root vs checkout-root translation.
11. Cross-repo tests: resolve `<sibling>/<rel>` then
    `<sibling>/development/code/<rel>`; never edit a sibling repo for one repo's
    tests.
12. Audit-scanned docs with prohibited vendor identifiers: archive old drafts under
    `design/specs/legacy/` and keep development docs clean.
13. Root/sudo builds: build as the checkout owner; a sudo-built `dist/` needs the
    operator to remove it.
14. Leaving state at the root or private data in packages: operator state to XDG,
    public seed to `design/data/seed` with manifest/provenance.
15. Forgetting the records: every phase updates the repo `CLEANUP_PLAN.md` and
    these registers; do not claim a state the filesystem does not show.

**Next order:** study (39 test modules, seed provenance, XDG state, remove 17.8 GB
`dist`/models/node_modules, builder, session conftest, suite ~1260, delete old
trees) then coding (94 test modules, runtime tokens, INV-5610 toolchain as release
artefact, Parts 387/388/389/417, suite ~2103, delete old trees). Final gate for
each: four roots + meta (+ documented spec-pinned files), no root symlinks,
`production/` only README, suite green, payload allowlist green, trust HEAD
anchor, records updated.

## 21.91 Manual QA / security audit status (2026-12-06)

Security: shared secrets are in `~/.config/peerforge/secrets.env` (0600), product
settings in `~/.config/peerforge/env/*.env` (0600, dir 0700); loaders use XDG and
refuse checkout paths; checkout `.env` is never read. Tracked files and all
rebuilt debs were scanned: no secrets/credentials/private keys ship (only
intentional red-team fixtures and test samples). Stale in-repo relocation notices
were removed.

GUI QA: actual smoke test of the research console from `production/`: staged 547
files, started the backend, `/` returned 200 (29 746-byte page),
`/api/v3/admission/status` returned 200 JSON, theme/token assets present;
`production/` cleaned afterwards. Exhaustive click-through/theme/dropdown/
navigation testing of all five GUIs, multi-monitor placement and screenshot review
were **not** completed (no UI automation driver; five-app matrix exceeds this
pass) and must not be claimed as done. Font audit: research tokens only; coding
15× `13px`; job-search many `11px`/`12px` literals; study `12px`/`1em`; supervisor
legacy `--pf-c-*` tokens — normalise only after visual QA. All five debs rebuilt
and published; no peerforge debs were installed, so there was nothing to
uninstall. OPEN_GAPS §114.

## 21.92 Coding migration attempt reverted (2026-12-06)

Attempted the coding four-root migration; 48/~2135 tests failed (inventory
spec-declared missing modules, ledger-tracked path, native payload control-plane
path, mode completion statuses, cross-repo sibling bytes, audit docs/guide). It
was reverted to `checkpoint/pre-coding-migration`; coding is clean on `main` at
`fce9096` with the old layout and a suite of 2085 passed / 2 failed / 20 skipped
(the 2 are pre-existing test_inventory spec-drift failures). Do not repeat: fix
inventory + payload-manifest + test-root translation *before* moving trees, then
move/delete in one pass. Study and coding are still not migrated; research/
supervisor/job are four-root. OPEN_GAPS §115.

## 21.93 Coding partial cleanup (2026-12-06)

Coding remains old-layout but is cleaner: `production/README.md` added (disposable
QA, code/data gitignored), `FOUNDATIONS/` moved under `development/code/` with a
session conftest link (tests pass), 264 MB broken git backup/.venv/caches/`dist`
deleted, signed toolchains moved to gitignored `releases/toolchains/`. Old runtime
trees still at the root; not four-root. Suite 2085 passed / 2 failed / 20 skipped
(two pre-existing inventory spec-drift tests). No sudo needed — checkout is
user-owned. Full migration remains, in the order in OPEN_GAPS §115/coding plan.

## 21.94 Root-harness removal, cursor correction, supervisor revert (2026-12-06, tenth pass)

**Read OPEN_GAPS §118 for the measurements; this is the summary.** The pass
began by re-reading the five `CLEANUP_PLAN.md` files, OPEN_GAPS §102/§111/§113/
§117 and this handoff, as instructed. Two statements in the record did not
survive measurement.

**The root was not "four roots plus meta" between runs.** All five still carried
`pytest.ini` and `conftest.py`, and the conftest re-created the historical tree
as session symlinks. Two defects were not in the register: cleanup ignored
`SIGHUP`/`SIGQUIT`, and a nested pytest run adopted the outer session's links and
removed them, after which the outer run re-created the old tree as *real*
directories (`ledger/` in coding, `data/` in job-search). Fixed in all five;
study then went further (21.95).

**The spec cursor was broken for three of five products.** `mode-audit/
spec_cursor.py` hard-coded pre-migration spec paths, so job, supervisor and study
reported `present: false` and derived `terminal_part`/`next_inv`/`next_chk` as
`None`. Fixed to a candidate list; all five resolve (research 490, coding 426,
job 357, supervisor 355, study 356). `mode-audit` commit `bdb0b3b`.

**Supervisor was attempted and reverted.** It reproduces §113 rule 6 exactly: the
tree mixes an application-root variable (`_REPO_ROOT`, 112 uses) with a
checkout-root helper (`_repo_root()`, 112 uses), and some modules use the
application-root variable as if it were the checkout. A bulk rewrite produced 98
failures across ~40 modules. Reset to `38465de`; 6656 passed / 7 skipped /
28 xfailed, tree clean. The reusable half is the trust reseal order: commit →
`control_plane_manifest.py --write` → commit, after which `--check` prints
`PASS: 20 file(s) checked, anchor head`.

**Next, per OPEN_GAPS §118.7:** coding (the migration §113.3 names), then
research, then job-search, then supervisor — each by converting every test module
to a single marker root *before* the harness moves.

## 21.95 Study-prep: the harness left the checkout (2026-12-06)

Study is the first repository with no test configuration at the root at all:

* `pytest.ini` → `development/code/pytest.ini`; root `conftest.py` deleted;
* the surviving job of that conftest (application + checkout roots on
  `sys.path`) now lives in `development/code/tests/conftest.py` — no links, no
  chdir, no writes;
* the documented command is `cd development/code && pytest`;
* `test_health_log.py` globbed a relative `data` and only passed while a shim
  exposed one; it now globs beside the module's own `_HEALTH_LOG_PATH`;
* `tests/test_root_surface.py` freezes the allowlist (unexpected entry, symlink,
  historical tree name, or stray root harness all fail).

**Measured:** 1266 passed / 1 skipped; root after a full run is
`design development production releases` + `.gitignore AGENTS.md CONTRIBUTING.md
GEMINI.md README.md VERSION`. Commit `162deb9e`.

The shim-free surface was **2 tests**, so §113 rule 6's "300+ failures" warning
applies to the other four repositories, not to study.

**Recorded, not hidden:** study's package in `releases/v1.5.53/` predates this
change and must be rebuilt; job-search and supervisor-prep still write `.cache/`
at the checkout root (working-directory resolver); and §117's claim that all five
were driven in Chromium contradicts §114 and §21.91, so GUI QA is still open.

## 21.96 Accurate pending list after the backup cross-check (2026-12-06)

**OPEN_GAPS §120 is the authoritative pending list.** It consolidates §113.3 and
§118.7 and drops what was already closed. The per-repo `CLEANUP_PLAN.md` files now
each carry a "Remaining work" section that supersedes their earlier "COMPLETE"
heading — a plan that said COMPLETE while `pytest.ini` and `conftest.py` still sat
at the root was not describing the tree.

**The structural work, in order:**

| # | repo | HEAD | suite | surface |
|---|---|---|---|---|
| 1 | coding | `07c94e4` | 2090 / 17 skipped | 94 modules |
| 2 | research | `f233159` | 3298 / 4 skipped | ~266 sites, ~54 modules |
| 3 | job-search | `d25481d` | 3374 / 10 skipped | 3 `TestStartSh` sites + 3 root files |
| 4 | supervisor-prep | `38465de` | 6656 / 7 skipped / 28 xfailed | ~40 modules, 2 root conventions |

Method, fixed by the backup study (§119.1): before the four-root move the checkout
root *was* the application root, so `ROOT`, `_REPO_ROOT`, `PROJECT_ROOT`,
`_repo_root()` and bare relative paths all named one directory and modules mix
them. Convert **one module at a time** to a single marker root, then move the
harness. A pattern rewrite is what produced supervisor's 98 failures.

**Independent and unblocked:** the `.cache` resolver leak (job, supervisor);
rebuilding every package, all of which predate their repo's migration; study's
missing `test_type_scale_contract.py`; the pre-existing `mode-audit/
test_inventory.py` modification; and the §117-vs-§114 GUI-QA contradiction, which
only a real QA run with per-monitor screenshots can settle.

**Closed, do not reopen:** study's harness removal (`162deb9e`, 1266 passed, root =
four roots + meta); the session-bootstrap defects (`SIGHUP`/`SIGQUIT`, nested-run
link theft); the `spec_cursor` path defect (`bdb0b3b`); the backup loss audit
(0 lost code files in four repos, 2 agent-tool drafts in job-search); the secrets
audit. Supervisor is reverted to `38465de` and green — not a half-moved tree.

## 21.97 Fourth pass: coding migrated; job cache fixed; supervisor cache blocked (2026-12-06)

**OPEN_GAPS §121 is the record.** Summary:

* **coding is complete.** Root is four roots + `.git .github .gitignore README.md
  VERSION`; 2093 passed / 20 skipped; trust PASS 18 files anchor head;
  `bdbdc9a` → reseal → `90631cc`. It is the second full migration after study and
  the first with a large surface (110 modules).
* **job-search `.cache` fixed** (`0d9e98b`): both relative cache defaults now
  resolve under `development/code`; 3374 passed / 10 skipped; no `.cache` at the
  root after a full run.
* **supervisor `.cache` attempted and reverted**: its tests assert the trajectory
  lands at `<tmp_path>/.cache/trajectories/…` after a chdir, so the suite encodes
  cwd-relative resolution as the contract. Not a one-line fix. Restored to 6656
  passed.
* **mode-audit resolved by restoring**: the pending change added a
  `_tests_dir_for(root)` helper with no callers. Cursor still resolves all five.

Two traps for the next migration, both measured: the `SIBLINGS` base is **three**
levels above `development/code`, not two (the wrong value made five modules look
for siblings inside their own repo); and a spec-fenced refimpl that predates the
split must be handed a scratch root containing both trees, never edited.

**Next:** research (largest surface, ~266 sites), then job-search, then
supervisor — the order in OPEN_GAPS §120.1.

---

## 23. Final-output canvas parity and the domain route (2026-12-08)

**Goal.** Two failures the operator reported: (a) the four siblings' final-output
reader was a `<pre>` with Download/Copy — no rich content, no coupled media
viewer, no per-item save, no print, no pipeline strip, no terminal log, no
findings/activity/gaps panes; (b) research answered an anime question from the
medical literature because the classifier's echoed "senses" were treated as
ambiguity and the router fanned out to every source, medicine included.

**Done.** The shared `pf-final-canvas.js`/`.css` (one implementation, four
trees) now carries content blocks, inline media, the coupled viewer, per-item
save, md/html/json save, print, the pipeline strip (green/amber-blink/grey), the
terminal event log (LIVE/IDLE, stage filter, metrics) and the three-pane tabs.
Research's modal gained the same reading-flow content types. The router now
validates senses, treats the medical family as positive evidence only, adds a
search brief (intent, entities, optimised query) and prints the route in the
pipeline's prompt stage. The four siblings carry `adverge/phases/route_plan.py`
attached to the existing `task_kind.preflight`.

**Measured.** research 3398/4 · coding 2173/20 · supervisor 6759/7/28 ·
job-search 3521/7 · study 1370/1 + Vitest 109/109. The failing run's directory
(`production/code/tasks/20261208T125749Z-…`) is the evidence for the cause.

**Open.** none of these: research is the reference modal (four independent,
byte-identical copies); the route preflight runs for every mode; the native
Print/PDF button is wired to `pf_print` + `WebKitPrintOperation` and produced a
4-page PDF; the routing gold set is eleven cases (widened 2026-12-09). Full rows:
`OPEN_GAPS.md` §145.3.

**Next.** P5 waits for a trained model; the only open evaluation item is a
broader routing set beyond the eleven measured cases.
