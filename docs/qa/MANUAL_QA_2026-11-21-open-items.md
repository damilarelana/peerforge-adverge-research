# Open-item closure record (2026-11-21)

This records how the previously listed "still open" items were addressed. Every
result below is measured; nothing is a future-tense claim.

## 1. Model-quality comparison — measured live, no ranking claimed

The DeepSeek key in the sibling supervisor `.env` was valid (probe HTTP 200), so
the comparison ran against the real model instead of a fake:

- **32 mode/prompt runs, 110 live model calls, 0 failures, 0 retries.**
- Coverage: coding ten modes × 2 prompts; research five AC modes × 2 prompts;
  research `swarm_sequential` × 2.
- Coding prompt B (tiny `add` task): `swarm_solo` 4.58 s / 1 call / 89+368
  tokens; relay 14.18 s / 3 calls; convergence 17.40 s / 4; sidekick 14.74 / 2;
  verifier 27.75 / 5; reviewer 10.15 / 2; batch 6.15 / 1; rsi 20.85 / 4;
  system 23.27 / 5; sequential 3.94 s / 2 steps. Every draft-producing mode
  passed the repo's own pytest/ruff/coverage gate and an independent `add()`
  check; the one-line prompt's lack of annotations made `mypy --strict` fail
  identically for all of them. Extra orchestration cost up to ~6× wall time and
  ~8× tokens on this trivial task with **no correctness gain**.
- Research: all five AC modes ran `completed/converged/verified` with 3/3
  correct drafts; latency 0.97–2.59× solo with no correctness difference on the
  two prompts.
- **Total spend ≈ $0.0066** at the repos' declared operator rates (1.3% of the
  `$0.50` ceiling); tokens were measured, not estimated.
- **Not claimed:** one sample per mode/prompt is not a quality ranking. The full
  record, caveats and evidence paths are in
  [`MODEL_COMPARISON_2026-11-20.md`](MODEL_COMPARISON_2026-11-20.md).

## 2. UX-audit next wave — eight items implemented

From the external UX-audit triage's "next wave" list (all previously OPEN/PARTIAL):

| Item | Delivered | Gate |
|---|---|---|
| MCP transports | HTTP + SSE + stdio over the same eight tools; host matrix documented | 6 tests + live smoke (8 tools over HTTP and SSE) |
| DOI→OA resolver | Crossref + Unpaywall, bounded TTL cache, explicit `unavailable` reasons, URL only from provider fields | 22 no-network tests |
| Citation-count signal | `SourceRecord.citation_count` (OpenAlex), report row, drawer `—` for absent | absent stays `None`, never 0 |
| Breadth parameter | 1..8, default 8 = today's ceiling (identity), cap can only narrow | default reproduces today's fan-out |
| Reasoning-model split | optional `reasoning_model`, applied to CRITIQUE/VERIFY only | captured invocations prove absent=unchanged |
| Per-phase routing | optional `phase_models` per phase with a documented resolution order | per-phase capture tests |
| Saved searches | persisted in the curated index, bounded/capped, save/list/run/remove routes + strip | reopen persistence + bounds |
| Prefab paper cards | bounded fixed-key projection, no raw-record leak, evidence-drawer card | key-set/field-bound tests |

Audit buckets moved from 10 closed / 5 partial / 17 open / 7 N/A to
**18 closed / 2 partial / 12 open / 7 N/A**. The remaining 12 are named, not
hidden; the two partials are the literature-side CITE gaps recorded as
residuals, and GAP-UI-03 stays N/A by design (single static console).
Recorded as **PART 378** in the v9.10 specification.

## 3. P3 visual nits — fixed and browser-checked

- **supervisor**: brand is no longer a second link to `/home` (one Home
  affordance; brand is a span); the 11 px page-title override removed — every
  page title is now 18 px (Home hero 21 px), one `h1` each, hierarchy kept.
- **job-search**: `/results-raw` now serves a wiki-shell page with one 18 px
  `h1` and escaped `<pre>` content (`?raw=1` remains the byte passthrough);
  the two 19.5 px heading outliers (Profiles card heads, Providers subheads)
  now use the existing 18 px heading step; the wiki/console shell split is
  documented rather than unified (risk avoided).
- **study-prep**: the two visible 17 px setting-page titles now use the existing
  18 px page-title step; a static type-scale regression test fails on any new
  off-ramp literal (with a reasoned inline allowlist).

## 4. Supervisor key rotation — tooling delivered, rotation still the operator's act

`scripts/rotate_provider_keys.py` implements the safe half: interactive no-echo
new-key probe against the provider, atomic `.env` rewrite at 0600 (no backup
copy), provider-store write through the real `providers key` path, verification
through `providers test`, exact revocation reminders, and it refuses to report
completion unless the operator confirms the old key was revoked. It never runs
git and never echoes the key. 17 tests with fake probes (no network). The actual
revocation remains an operator action, as it must.

## 5. v9.9 sequential runner ports — shipped; the substrate is now a git worktree

`swarm_sequential` now runs on supervisor-prep, job-search and study-prep. The
first port shipped an **artifact-baseline** chain, and that history is kept
below: those pipelines produce artifacts (`final/stage_output.md` and records),
not code worktrees, so the first substrate had no worktree/commit/apply, and the
git-era `E_SEQ_*` codes were unreachable by design and declared as such.

**Substrate upgrade (a separate concurrent wave, 2026-11-21).** That wave has
upgraded the v9.9 chains to a real per-run git worktree with one commit per
produced step, without changing the mode's pipeline. The record now is:

- On launch the runner creates one worktree for the run on branch
  `seq/<chain task id>` at the repository `HEAD`, under
  `$PEERFORGE_SEQ_WORKTREE_BASE` (default `<tmp>/peerforge-sequential`) at
  `worktrees/<run id>`.
- After a step that produced an artifact it materialises the artifact, the exact
  task text the step saw and the pre-commit step record under
  `seq-artifacts/<run id>/step-NN/` inside that worktree, stages exactly those
  paths and commits them, capturing the SHA. The next step's handoff names the
  previous commit, the last accepted (baseline) commit and the branch; the chain
  winner is the last accepted commit. Every produced step gets a commit, so the
  history shows exactly what was tried.
- The runner never commits in the operator's main worktree and never writes a
  tracked file there; a pre-existing dirty tree is recorded, not refused, and
  the tracked status is proven unchanged after cleanup.
- The default substrate is `worktree`; the legacy artifact-only path is an
  explicit opt-in fallback (`{"modes": {"swarm_sequential": {"substrate":
  "artifact"}}}`). A missing `git`, a non-git directory, a left-behind branch or
  a failed worktree creation is a named refusal (`E_SEQ_GIT_UNAVAILABLE`,
  `E_SEQ_WORKTREE_NOT_GIT`, `E_SEQ_WORKTREE_FAILED`, `E_SEQ_BRANCH_EXISTS`,
  `E_SEQ_COMMIT_FAILED`, `E_SEQ_GIT_VIOLATION`).

**This is not a code-edit claim.** The pipelines still only produce text; the
worktree commits the `seq-artifacts/` payload, not source changes, and no agent
in the chain edits the repository. The concurrent wave's own Part records its
measured state; this record states the substrate, not that wave's test totals.

- Ordered without-replacement sequence over the workflow pool; the same
  validation vocabulary; per-step handoff with artifact ref+sha, baseline,
  known-working and expectations; step gate uses each repo's existing
  deterministic gate (readability gate / `verify_proposal` / MCQ verification
  suite); decisions/lifts/status/stop-reason/winner recorded in
  `seq.json`/`result.json`/`manifest.json`.
- CLI: supervisor `execute_prompt.py --mode swarm_sequential --sequence …`;
  job `run_recruiter.py --mode swarm_sequential --sequence … --task-file …`;
  study `python -m peerforge.cli --mode swarm_sequential --sequence …`.
- Specs amended append-only: supervisor/study **PART 344** (byte-identical,
  INV-5019..5037), job **PART 346** (INV-5079..5097), superseding only the
  `ported:false` statements.
- Suites: supervisor **6114 passed + 38 xfailed**, job **2772 + 8 skipped**,
  study **662 passed** + client tsc/vitest 91.

Limits recorded: the substrate commits the artifact payload only (no agent code
edits), there is no apply step, no per-step budget/health accounting, no
cross-process lock, pre-step timeout only; study non-MCQ tasks end
`no_improvement` because that is its real gate.

## 6. What remains

- The additional assurance wave: formal-artifact receipts (PART 377) are
  implemented; a real Lean replay/Comparator needs the toolchain installed.
- **The UX-audit list is empty.** The 2026-11-21 remainder wave shipped seven of
  the listed items (`GAP-CITE-03`, `GAP-CITE-05`, `GAP-CITE-11`, `GAP-CITE-10`,
  `GAP-MEM-02`, `GAP-STEER-09`, `GAP-UI-09`) and closed the other seven by
  decision (`GAP-MEM-01`, `GAP-CITE-06`, `GAP-UI-04`, `GAP-STEER-08`,
  `GAP-CITE-12`, `GAP-UI-07`, `GAP-STEER-11`). The register is
  **25 closed / 0 partial / 0 open / 7 closed-by-decision / 7 not-applicable**
  of 39, recorded as **PART 380** in the v9.10 specification. Closure by
  decision is not implementation: no code exists for those seven, and each
  decision names the trigger that would reopen it (`UX_AUDIT_TRIAGE_2026-11-20.md`
  §3.4).
- The supervisor key rotation itself, and any history rewrite around the leaked
  backup refs — operator decisions.
