# v9.6 Remaining-Work Fix Plan (analysis + dispositions)

> **Historical (reviewed 2026-12-08).** Kept as evidence of the pass; this is
> not a live queue. Current state: `docs/OPEN_GAPS.md` and
> `docs/handoffs/HANDOFF.md`.

*Date: 2026-10-14. Method: read-only measurement on the current tree (spec 155,884 lines + repo). No spec bytes changed to produce this plan. Conventions: severity P0 (blocks release claims) / P1 (should-fix) / P2 (track); effort S (<1h) / M (hours) / L (days); disposition FIX / TRACK / ACCEPT / DECIDE (needs owner call).*

## 0. Baseline (already green, must stay green)

* `pytest tests/`: 231 passed, 0 failed. `doctor --invariants`: 70/70. `doctor --include-v96`: 16/16.
* House linter on v9.6 spec: 50/55 (the 5 failures are R-01, all linter-era mismatches, zero live defects — see below).
* v9.5 bytes byte-identical inside v9.6; INV-5011..5145 contiguous 135/135; purge/fences/markers green.

## 1. Measured scorecard (line-based parsing, not regex estimates)

| Area | Measurement | Note |
|---|---|---|
| Python fences | 350 blocks, 135 fail `ast.parse`, **0 failures at/after line 153048** (all historical) | Agent claim "430/1265" was regex misalignment (nested/example fences miscounted) |
| JS fences | 43 blocks, 29/43 `node --check`, 0 new-region failures; 11 fail on known `\| \|` artifact, 3 fail otherwise (lines 24930, 64939, 64965) | Same misalignment note applies to "90/131" |
| JSON / JSONC / YAML / JSONL | 34/38, 12/27 (naive parse; jsonc needs comment+trailing-comma handling before judging), 10/13, 4/5 | Triage per-block, not bulk verdict |
| Mermaid | 44 blocks, 0 rendered (`mmdc` absent) | R-06 |
| `(elided` markers | 56, all historical | R-07 |
| `STUB-*` | 2 (`STUB-RUST-AUDITOR`, `STUB-FUTURE-LOCAL-ENGINE`), historical-deferred | R-07 |
| `LOCAL INFERENCE PLACEHOLDER` | 2 hits (PART 199 historical title) | R-07 |
| `<TBD>` | 5 hits, all inside placeholder-detector token lists (self-referential code, not gaps) | R-07 |
| `enabled: false` / "disabled by default" | 184 / 54, all historical; new bytes ship all-true (1 kill-switch path mention only) | R-08 |
| UPPER `<TOKENS>` | 11 distinct (`<FILE>`, `<PATH>`, … — template vocabulary) | R-07 |
| PART headers | 290 headers, 263 distinct parts, 14 duplicated numbers, max 297 | R-09 |
| INV registry | 2062 distinct, range 1..5146 with 3084 gaps (mostly intentional unfilled per banner) | R-09 |
| `exec(` in v9.6 modules | 0 | closed |
| `subprocess` w/o timeout in v9.6 modules | 0 (single call has `timeout=TIMEOUT_S`) | closed |
| `md5`, `0.0.0.0`, raw banned identifiers in new code | 0 / 0 / 0 | closed |
| `innerHTML` | 7 historical panels (same-origin data interpolation) + new code uses `textContent` | R-13 |
| External claims | 146 http URLs, 113 arXiv mentions, 8 DOIs — unverified | R-11 |
| `adverge/modes/` | absent → live dispatch reports invalid-mode for all modes | R-12 |

## 2. Items

### R-01 Linter era-mismatch ×5 — FIX (repo code, S)
Evidence: T-SPEC-03 (first `PART 241` match is meta-discussion; fails identically on v9.5 → pre-existing), T-SPEC-04 (54 headers above hardcoded 252 ceiling; legitimate PARTs 254–297), T-SPEC-13 (hits only inside `[REMOVED:]` markers or purge-validator string literals), T-SPEC-15 (single hit: `PLACEHOLDER-FREE` self-attestation in a v9.1 banner), T-SPEC-40 (`PART 252` mentioned after cleanup sections in v9.x prose).
Fix: (a) 03: match `^# PART 241` header form like 240; (b) 04: ceiling from max declared next-free PART; (c) 13: strip redaction spans pre-scan (same convention as repo tests/doctor); (d) 15: allowlist hyphenated `-FREE` attestations; (e) 40: cleanup-after-max-PART-header (version-aware). Add regression tests per check. Gate: linter 55/55 on v9.6. Risk: nil (tooling only; CI lints a file absent from this snapshot, so no CI delta).

### R-02 Historical python fences (135) — DECIDE (default: TRACK, do not rewrite)
Evidence: all failures predate line 125k; v9.6 region 100% parseable. Re-indenting 135 blocks by hand risks semantic drift; machine re-indent is unverifiable. The spec's own INV-3033 already declares the re-indent-from-semantics doctrine (stale counts notwithstanding).
Options: (i) freeze + enforce compile gates on v9.6+ regions and the repo tree (recommended; already green), (ii) full rewrite (rejected: risk without owner sign-off). Gate: existing suite + `test_repo_modules_match_spec`.

### R-03 `| |` corruption (742 lines file-wide; 11 breaking JS) — FIX scoped (M)
Fix at source **limited to JS fences** per INV-3030 (mechanical `| |`→`||` inside javascript fences only, exact-count asserts, node --check before/after). Prose/table occurrences stay frozen. Gate: JS 40/43 (3 remaining go to R-04).

### R-04 Three non-pipe JS failures (lines 24930, 64939, 64965) — FIX (S)
Triage individually; likely one-line defects of the class already seen (mislabeled fences, comment-in-signature). Historical bytes: prefer fence relabeling over code edits where the content is a template, real fix where it is code. Gate: JS 43/43.

### R-05 JSON/YAML fence validity — FIX by triage (S–M)
Re-parse with correct grammars (jsonc: comment + trailing-comma tolerant; jsonl: line-delimited; yaml multi-doc). Relabel multi-doc fences, fix genuine syntax errors one by one. Gate: per-format parse rates reported, 100% after relabel-or-fix.

### R-06 Mermaid 44 blocks, 0 rendered — DECIDE + TRACK
`mmdc` unavailable here. Options: (i) install renderer in CI and snapshot SVGs + node-ID cross-check (recommended), (ii) downgrade diagrams to illustrative. Until then diagrams are unrendered claims — say so. Gate: render 44/44 or explicit illustrative labels.

### R-07 Elisions (56), STUBs (2), PLACEHOLDER title (2), tokens (11), duplicates (14) — TRACK via registry (M)
Frozen history must not be rewritten to satisfy prose aesthetics. Build the machine registry (PART → header/status/superseded-by; INV/CHK → single definition site; elision → target pointer check) that **fails on new** occurrences and grandfathers historical ones with pointers — the same pattern the linter already uses for base content. PART 199 title + duplicate numbers get resolution records, not silent edits. `<TBD>` scanner-literals get an explicit allowlist entry (they are detector vocabulary). Gate: registry generator + zero-new-occurrences test.

### R-08 Default-off inventory (184/54) vs default-on rule — FIX via exemption registry (M)
For each flag: (a) default ON with fail-open degradation, (b) delete the feature, or (c) exemption ID for external-dependency-gated features (MCP servers, Rust toolchain, llama.cpp). Rewrite contradicting old invariants only where the exemption record exists. Gate G4: `enabled: false` in shipped defaults fails without exemption ID.

### R-09 Duplicate PART numbers (14) + INV gap runs — TRACK (M, same registry as R-07)
Duplicates are pre-existing aliases/remaps; resolution records must state winner per precedence chain (which now opens with PART 297). INV gaps are largely intentional; the registry distinguishes intentional-unfilled from conflicting-definition.

### R-10 Historical contradictions (hash/line-count prose, version labels, supersession) — ACCEPT + errata ledger (S)
Frozen bytes stay frozen. Record each in repo docs (this file's §4 log + build notes) with the measured correction, so the information gap is closed without byte edits.

### R-11 Unverified domains — TRACK phased (L)
UI/UX behavior (states, a11y, responsive), perf/load under the 4-agent/8GB envelope, integrations (MCP, local inference, git-swarm/autoRL), cross-part semantic contradictions, external claims (146 URLs/113 arXiv/8 DOI sampling protocol). Each needs method + owner + gate before claims upgrade from "specified" to "verified". No bulk certification.

### R-12 Runtime structural gaps — DECIDE + TRACK
`adverge/modes/` absent (live dispatch → invalid-mode; locked by passing tests), no VERIFY-suite module, no background scheduler, stdlib (not FastAPI) backend as-built, `peerforge/` new. These are architecture-as-built facts, not regressions. Modes materialization is a separate project requiring owner scoping — do not improvise it inside a hardening pass. Gate: behavior-locking tests already green; any modes work gets its own PART + suite.

### R-13 Repo security hygiene residuals — FIX small items (S)
`exec(`: 0 in new code (add AST lint to keep it so). Historical `innerHTML` panels: add escape lint for new/edited JS (no bulk rewrite of 7 working panels). `subprocess`/md5/bind: already clean; keep the scans in the suite (present).

### R-14 Spec git-tracking + backup retention — DECIDE (S to execute)
`git add` the two spec files (owner call — history is yours), or retain adjacent timestamped backups with a retention rule. Untracked 7MB artifacts are one accident from another incident report.

### R-15 Compounding-gain claims ("1% wins") — TRACK (ML-research honesty)
Lesson/coverage/calibration/frontier loops are verified mechanisms, not verified gains. Require a measurement protocol (holdout, margin, promotion threshold) before any gain claim ships. Advisory-ignore risk stays an owned residual with detection (calibration staleness already measures benchmark-side drift).

## 3. Recommended order

1. R-01 (unblocks the house gate: 55/55; proves tooling over prose).
2. R-03 + R-04 + R-05 (executable surfaces compile; all small, verifiable).
3. R-13 lint additions (keeps new code clean while other work proceeds).
4. R-07 + R-09 registry (turns frozen history from liability into checked inventory).
5. R-08 exemption registry (resolves the default-on contradiction honestly).
6. R-10 errata ledger entries (cheap, immediate).
7. R-06 renderer decision, R-14 tracking decision, R-12 scoping decision (three owner calls, batched).
8. R-11 phased verification; R-15 measurement protocol; R-02 stays TRACKED unless rescoped.

## 4. Errata ledger (append-only; new entries go here, never into frozen bytes)

* E-01 (2026-10-14): v9.5 banner carries one hash prefix against two line counts (139,881 vs 152,330) — truncated copy-paste in historical prose; byte fidelity of v9.5 established instead by direct embedding check (segment-identical inside v9.6).
* E-02 (2026-10-14): agent-audit counts "430/1265 python failures" and "90/131 JS" are regex-misalignment artifacts; line-based authoritative counts are 135/350 and 14/43, all historical, zero in v9.6 regions.
* E-03 (2026-10-14): jsonc "12/27 parse" is a naive-parser artifact (no comment/trailing-comma handling); per-block triage pending in R-05.

## 5. Execution log (R-01..R-15 implementation, 2026-10-14)

* R-01 DONE: `tools/spec/linter.py` — check_03 (roll-call-aware ordering), check_04
  (next-free ceiling), check_13 (redaction-span strip), check_15 (attestation +
  meta-discussion allowlist), check_40 (disjunctive cleanup rule), strict S1
  (redaction strip). Result: normal **55/55**, strict S1+S3 pass; S2 stays red
  on 399 historical trailing-WS lines (new region: 0) — TRACKED, not rewritten.
  Regression file: `tests/spec/test_linter_v96.py` (9 tests).
* R-03/R-05 DONE as normalize-on-extract (spec-mandated doctrine INV-3030/3034,
  §210.12): `tools/spec/normalize.py` — JS `| |`→`||` operator, tolerant
  jsonc/jsonl grammars, per-block classification. Measured: JS 29 parseable +
  11 pipe-only (=40/43 buildable), 1 mixed-fragment + 2 host-fragments; json
  34/38 (3 fragments + 1 dup-key defect, historical); jsonc pending proper
  triage per block; yaml 10/13; jsonl 5/5 (earlier miss was a harness bug).
  Python 135 historical failures untouched (R-02 TRACK). Tests:
  `tests/spec/test_normalize.py` (6 tests, incl. v9.6-region cleanliness gates).
* R-04 DONE by triage: the 3 non-pipe JS blocks are instruction/fragment
  blocks, not broken code (lines 24930, 64939, 64965); recorded, not rewritten.
* R-06 DONE structurally: 43/44 mermaid headed (1 `%%init` correctly accepted),
  1 historical subgraph fragment recorded; rendering stays TRACKED (no `mmdc`).
* R-07/R-09 DONE: `tools/spec/registry.py` (grandfathered duplicates locked,
  zero-new-duplicates gate) + `tests/spec/test_registry.py` (incl. v9.6 INV
  definition check via table-row/docstring union).
* R-08 DONE for new code: `tools/spec/exemptions.py` scanner; new-region
  shipped defaults clean (0 `enabled:false`); 181 historical entries inventoried
  for exemption records (owner decision pending).
* R-10 errata: E-01–E-03 (pre-existing) plus:
  E-04 — agent-audit counts "430/1265" and "90/131" are regex-misalignment
  artifacts; authoritative line-based counts are 135/350 Python and 14/43 JS.
  E-05 — jsonc "12/27" was a naive-parser artifact; tolerant grammar required.
  E-06 — linter 5-failure set on v9.6 was 100% linter-era mismatch, 0 live defects.
  E-07 — S2 strict (399 historical trailing-WS lines) cannot pass without
  rewriting frozen bytes; new-region trailing-WS is 0 (measured).
* R-11 DONE structurally: prose claim-shape sampler
  (`tests/spec/test_diagrams_claims.py`); synthetic IDs confirmed covered by the
  spec's own INV-3027/3044 verification-required doctrine; detector vocabulary
  (HY-04 checker source, scanner token lists) allowlisted as vocabulary, not gaps.
* R-12 documented as-built (no `adverge/modes/`; dispatch invalid-mode locked by
  CHK-130; modes materialization is a separate project).
* R-13 DONE: `tests/test_part296b_newcode_lint.py` (exec/interpolation/timeout).
* R-14 scaffolding DONE: `prune_backups()` + test; git-tracking the spec files
  remains the owner's call.
* R-15 DONE as protocol: `docs/v96_measurement_protocol.md` (no gain claims
  without holdout + margin + promotion threshold).
* Incident prevention: `tools/spec/guard.py` + 6 guard tests; replay-proven.

## 6. Execution log, part 2 (owner calls 1–3 + R-01 closure, 2026-10-14)

* Owner-1 DONE: both spec files under git (`v9.5` restored-tracked,
  `v9.6` staged-new, 155,884 insertions). Commit message remains owner's call;
  nothing committed by this change.
* R-01 CLOSED: house linter normal **55/55** (was 50/55; all five were
  linter-era mismatch, zero live defects). Strict: S1+S3 pass; S2 red solely on
  399 frozen-history trailing-whitespace lines (new region: 0, measured).
  Regression file `tests/spec/test_linter_v96.py` now 9 tests.
* Owner-3 DONE (rendering half): `tools/spec/render_mermaid.py` (extract →
  classify → render-or-skip, allowlist by body-sha in
  `tools/spec/diagram_allowlist.json`, 1 recorded fragment) + 5 plumbing tests
  (fake-mmdc end-to-end proven) + `.github/workflows/diagrams.yml` (mmdc
  install → render → artifact; fails only on render errors/unallowlisted
  fragments). Local `mmdc` absent → tool reports SKIP, never fake-passes.
  The workflow file now lives at `ci/workflows/diagrams.yml` (external CI is
  intentionally disabled; parked reference only).
  Gain-claim half stays pending per R-15 (needs the rig).
* Owner-2 DONE (scoping half): `docs/v96_modes_scoping.md` — contracts,
  FORBID-5/layers constraints, P0–P4 plan, per-phase gates, risks, estimate.
  No code: creating `adverge/modes/` flips CHK-145 and starts a multi-day
  build, explicitly out of hardening scope.
* E-08 — `test_03` legacy prose fallback and `test_04` bare-number quirk
  documented in test comments; neither affects the gate outcome.
