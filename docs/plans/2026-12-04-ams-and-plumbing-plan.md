# Plan of record — Agent Management Science adoption + supervisor plumbing (2026-12-04)

Status: **ACTIVE** — reviewed 2026-12-08, still phase 0 (evidence collection and
capability audit; no behaviour changed yet). AMS-R1..R5 remain IN PROGRESS in
`docs/OPEN_GAPS.md` §40; this session did not change them.
Owner: root agent session, 2026-12-04
Tracking: this file is the plan; the cross-session register is
`docs/OPEN_GAPS.md` §40 and the handoff is
`docs/handoffs/ADVERGE_MEDIA_CONJECTURE_HANDOFF.md` §21.12/§21.13.

## 1. Goal

Two programmes, one turn:

1. **AMS** — read the whole Agent Management Science corpus (NeurIPS 2026
   meta-agents workshop; `agent-sciences.org/blog/ams`; ASRI `systems`,
   `builder` and `agent-management-science-results`; the Shepherd paper and
   repository), extract only the mechanisms that fix a *measured* weakness in
   our five products, and implement them across the five repositories without
   changing what already works.
2. **Plumbing** — extract supervisors, group-heads and research labs from the
   eleven named sources, validate them against the existing supervisor-prep
   viability criteria, add the ones that pass to the existing researcher wiki /
   opportunity sources, and add *agent management science* and *agent
   orchestration* as searched fields in `job-search` and `supervisor-prep`.

Then: specs and POC maps, documentation, rebuilt debs (not reinstalled), commit
and merge to `main` — the same closing contract every previous pass used.

## 2. Motivation (why this, why now)

The AMS programme reports four measured facts that map onto weaknesses we have
already recorded in our own registers:

| AMS finding | measured | our current state (to confirm in the audit) |
|---|---|---|
| Groupthink / opinion collapse | same-wrong-answer pairs 11% independent → 33% reading peers every turn; correct agreement 28% → 44% | no shipped diversity or same-wrong-answer telemetry; convergence modes share context every round by construction |
| Contingency / no-free-lunch | coupled beats decoupled by +13.1 pp on 14/18 tasks, loses by −6.5 pp on 4/18 | one mode list, no task-property-based structure advisory |
| Superstitious learning / winner's curse | only 22% of 150 accepted optimizer edits (43 runs) retain ≥1 SE advantage on re-evaluation | `RSIRunner` accepts a trial on its single measurement (`DEFAULT_ACCEPT_AT`), no post-hoc re-evaluation gate |
| Phased structure escapes idea basins | 35% naive → 57% coupled prover → 78% phased explore/prove/judge with backtracking | `SystemRunner` is a fixed five-role pipeline; no independent parallel exploration, no blind first round, no archive/backtrack, no outside judge with retry-to-explore |

The blog's own framing matches our constraints: *do not automate the discovery
of a structure; adopt scientific priors as hypotheses and test them*. We
therefore treat every AMS mechanism as a hypothesis with a local measurement,
not as a feature to add.

## 3. Sources and access (evidence, and its limits)

| source | what we read | access |
|---|---|---|
| `https://meta-agents-workshop.github.io` | all ~101 accepted papers: title, authors, abstract; theme clustering | NeurIPS virtual pages are public |
| workshop full texts | arXiv/project versions where present | **OpenReview PDFs are behind a Cloudflare browser check** (tested with curl, `web_fetch`, headless and headed Chromium — all 403). Abstract-only rows are labelled as such; no full text is claimed that was not read |
| `https://agent-sciences.org/blog/ams/` | full post (36 k characters extracted, read end-to-end) | public HTML |
| `https://agent-sciences.org/` + `#people` | 12 ASRI people with affiliations | public HTML |
| `github.com/agent-sciences/systems` | every `system.json`, README, example run, `index.json`, `recordings.json` | raw.githubusercontent.com |
| `github.com/agent-sciences/agent-management-science-results` | prover, groupthink, contingency-theory, superstitious-learning records | raw.githubusercontent.com |
| `github.com/agent-sciences/builder` | workflow schema | raw.githubusercontent.com |
| arXiv 2605.10913 + `github.com/shepherd-agents/shepherd` | full paper and repository | arxiv HTML + GitHub |
| eleven plumbing URLs | people/labs, research domains, supervision evidence | mixed; X/Twitter may be blocked and is recorded as such |

Extraction deliverables (read-only evidence, this turn):

- `docs/research/ams/2026-12-04-meta-agents-workshop-extracts.md`
- `docs/research/ams/2026-12-04-shepherd-extracts.md`
- `docs/research/ams/2026-12-04-asri-repos-extracts.md`
- `docs/research/ams/2026-12-04-capability-audit.md` (mechanism × repo, file:line)
- `docs/research/ams/2026-12-04-people-extraction.md`

## 4. Constraints (non-negotiable)

1. **No regression.** Every repo's suite is run before and after. A red suite
   stops the turn; it is never a footnote.
2. **Anti-FOMO.** A mechanism is adopted only when it fixes a named, measured
   weakness. Anything already covered is recorded as covered with file:line.
3. **Anti-BLOAT.** No new user-visible button, panel or mode unless it replaces
   something or is genuinely required by the operator's daily workflow. New
   telemetry is advanced/observability by default. New internal runners are
   shared modules, not per-repo forks.
4. **No adoption without a measurement.** Each adopted mechanism names its
   metric and the test that pins it; a mechanism with no measurable effect is
   recorded as evaluated-not-adopted.
5. **One spec/five POCs in the same cycle.** A code change carries its
   specification Part, POC map row, operator docs and diagram in the same
   commit. The POC for a specification is the **product tree**
   (`software-apps/peerforge-adverge-research/`,
   `software-apps/peerforge-adverge-coding/`), never a `*_refimpl/` tree.
6. **Reversible.** New behaviour defaults to advisory/opt-in where a wrong
   default would change operator results.

## 5. Workstreams, items, acceptance

Item ids are stable across sessions. Status: PLANNED / IN PROGRESS / DONE /
REJECTED (reason) / EVALUATED-NOT-ADOPTED.

### AMS-P0 — plan and tracking (this document + §40 + handoff §21.12)

Acceptance: both cross-session documents carry the plan, the item ids, the
acceptance criteria and the source limits. — **DONE at write time**.

### AMS-R — corpus and audit (evidence)

| id | work | owner | acceptance |
|---|---|---|---|
| AMS-R1 | workshop corpus: all papers, abstracts, themes, candidate mechanisms | subagent `workshop-corpus` | deliverable file exists, every listed paper has a row, limits stated |
| AMS-R2 | Shepherd paper + repo extraction | subagent `shepherd-extract` | deliverable, reuse table, no invented numbers |
| AMS-R3 | ASRI systems/results extraction (schema, prompt assets, measurement definitions) | subagent `asri-repos` | deliverable with reproducible measurement definitions |
| AMS-R4 | capability audit across five repos (mechanism × repo, file:line) | subagent `ams-audit` | deliverable, "build on this / do not duplicate" list, ranked genuine gaps |
| AMS-R5 | people/lab extraction + criteria validation + exact YAML/JSON additions | subagent `people-extract` | deliverable with paste-ready diffs and file:line targets |

### AMS-I — implementation (only the gaps AMS-R4 confirms)

Candidate set, to be confirmed or rejected by AMS-R4. Each row becomes a spec
Part with an invariant and a check when adopted.

| id | mechanism | default posture | acceptance |
|---|---|---|---|
| AMS-I1 | **Phased runner**: independent explore → blind-first-round coupled team → independent judge with `ACCEPT`/`REJECT` + gap and a bounded retry back to explore with ruled-out approaches; archive of retained states sampled for the retry | new *internal* runner + one mode, off by default | runner unit tests (order, isolation, blind round, retry bound, archive sampling); mode parity across five; existing modes untouched |
| AMS-I2 | **Diversity telemetry**: pairwise answer agreement, same-wrong-answer count where a ground truth exists, distinct-output count; recorded in the run record, surfaced only in advanced views | telemetry only | deterministic unit tests on synthetic answers; no UI change on the primary surface |
| AMS-I3 | **Winner's-curse re-evaluation gate** on accepted RSI/optimizer trials: re-measure, require a configurable margin (default ≥1 SE) to retain, else `noisy` and revert with the reason recorded | gate, opt-in where it would change results | tests: retained / noisy / worse; rejected trials never become improvements |
| AMS-I4 | **Contingency advisory**: deterministic task-property classifier records a recommended structure (independent / coupled / phased) and why; advisory unless the config opts into refusal/auto | advisory, recorded | classifier unit tests; no silent switch of structure |
| AMS-I5 | **Judge independence check**: the judge path is verified to receive only task + artifact (+ declared evidence), never the generator transcript; a test pins it | invariant + test | per-repo test with file:line assertion |
| AMS-I6 | **Prompt-design assets**: explorer challenges its own assumption and notes an alternative angle; team roles (construct / edge cases / step audit / alternate method); judge returns structured verdict | prompt text in the shared module | snapshot tests on the rendered prompts |

Rejected by default (recorded, not implemented, unless the audit overturns the
reason): GPU training / fork-point credit assignment (no training substrate);
a new runtime dependency (Shepherd substrate); a user-visible "AMS dashboard";
new modes beyond the one phased mode; changes to an existing mode's defaults.

### AMS-X — cross-repo propagation

| id | work | acceptance |
|---|---|---|
| AMS-X1 | shared module(s) authored once in research and copied byte-identically; `shared_manifest`/complete-copy gates updated | hash equality gate passes in all five |
| AMS-X2 | per-repo adapter wiring (five product pipelines) | each repo's mode resolves and runs on a fake pipeline; suite green |
| AMS-X3 | coding v9.10 spec Parts + POC map; research v9.10 spec Parts + POC map | `spec_cursor --check`, POC map audit, conformance/lint gates pass |

### PLB — supervisor/lab plumbing

| id | work | acceptance |
|---|---|---|
| PLB-1 | extract and validate people/labs (from AMS-R5) | every person has PASS/FAIL/UNKNOWN against the criteria with evidence |
| PLB-2 | add passing profiles to `supervisor-prep` researcher wiki in the existing format | files load through the existing ingestion path; a test/gate sees them |
| PLB-3 | add *agent management science* / *agent orchestration* fields to `supervisor-prep` config + query generation | exact file:line change; determinism test |
| PLB-4 | add the same fields to `job-search` scenarios/opportunity sources | exact file:line change; discovery query test |
| PLB-5 | record non-passing candidates and the reason (no invented funding or supervision claims) | the register names them |

### DOC / PKG / GIT — the closing contract

| id | work | acceptance |
|---|---|---|
| DOC-1 | research: README, ARCHITECTURE, POC map, SPEC_TIP, user guide + generated editions | docs tests green, guides `--check` clean |
| DOC-2 | four siblings: feature/functionality tables, architecture, diagrams, guides | each repo's docs gate green |
| DOC-3 | diagrams for the phased runner, the diversity measurement and the plumbing flow | valid mermaid + rendered evidence |
| PKG-1 | uninstall any installed debs, rebuild all five from the committed trees, do not reinstall | five payload-scanned debs, versions bumped, digests printed |
| GIT-1 | commit per repo, merge to `main` | clean trees, `main` contains the work, suites green at the merged commit |

## 6. Definition of done

All items above DONE or explicitly REJECTED with a reason; five suites green;
`spec_cursor --check` PASS; POC map audits PASS; complete-copy/`shared_manifest`
gates PASS; `check_secrets` clean in all five and on every staged payload; five
debs rebuilt and payload-verified but not installed; both tracking documents
updated with the measured outcomes; all five `main` branches carry the result.

## 7. Non-goals

- No new product surface for AMS; no dashboard; no mode for every mechanism.
- No model or provider swap; no new runtime dependency (no GPU, no Shepherd
  substrate, no new server).
- No rewrite of the sequential chain or the composed context plan (closed in
  §35–§39; this turn must not regress them).
- No claim that an abstract read is a full-text read; no claim that an
  unavailable OpenReview PDF was read.
- No fabricated supervisor funding or supervision claims.

## 8. Risks and mitigations

| risk | mitigation |
|---|---|
| AMS additions drift from "known-good" defaults and change operator results | advisory/opt-in defaults; no change to existing mode defaults; per-repo suites before/after |
| adding a mode bloats an already 10-mode list | one mode only, off the primary path; recorded as a deliberate decision; existing modes untouched |
| the five repo implementations fork | shared module authored once, byte-identical copy gate |
| extraction overclaims (abstract ≠ full paper) | every extraction table labels access level; OpenReview limit stated |
| plumbing adds unvalidated people | PASS/FAIL/UNKNOWN per criterion, no invented funding/supervision |
| build/commit step breaks packaging | debs rebuilt from committed trees; payload scan; no reinstall |
