# Folder clean-up — audit v2 with production/development/design (2026-12-04)

Status: **audit only. Nothing has been moved, renamed, deleted or repackaged.**
This revision replaces the v1 terminology (`POC/`, `system-design/`) with the
operator's chosen industry terms and the stated rules:

- **`design/`** — design decisions only. Nothing in it may affect a running
  application. `peerforge-adverge-coding/design` stays design for coding;
  `peerforge-adverge-research/design` stays design for research.
- **`production/`** — the live local POC of the application *before* installing:
  exactly what an end user finally sees/runs.
- **`development/`** — code still being written, tests, packaging, build tooling
  and build outputs (**including `dist/`, `build/`, debs**).
- Operator/runtime state (runs, ledgers, results, ingested context, caches) does
  not belong to any of the three: it goes to the operator state directory
  (`~/.config/peerforge/state/<product>/`) and is never a repo folder.

POC definition confirmed: the POC is the product tree; `design/specs/audits/*_refimpl/`
fixtures are untouched and are not the POC.

## 1. Rules applied to the re-audit

| rule | meaning |
|---|---|
| R → `production/` | runtime code, assets, config, GUI, runtime scripts, runtime prompt assets, native sources, web client/server sources |
| D → `design/` | architecture decisions, specs, design diagrams, design rationale documents |
| V → `development/` | tests, packaging/build scripts, build outputs, dev tools, spec tooling, traceability (`FOUNDATIONS`), plans/audits tracking, dev-only scripts, CI |
| X → external state | `tasks/`, `ledger/`, `results/`, `context/`, `data/` (operator/ingested), `references/` (operator shelf), `logs/`, `reports/`, `credentials/`, `db/`, `extracted_md/`, `preparation_materials/`, model caches |
| M → repo meta (root) | `README.md`, `VERSION`, `LICENSE`, `.gitignore`, `AGENTS.md`, `.github/` |
| S → split | directory contains more than one of R/V/D/X; must be split by evidence |

Checked evidence for every claim below comes from the built debs (payload
inventory), the five build scripts, launchers/units, and runtime references in the
shipped Python/JS; the v1 audit's evidence tables remain valid.

## 2. Current reality vs the target

Today the repo root **is** the POC and everything is mixed: the debs ship runtime
code **plus** design trees, dev scripts and operator state. Measured payloads:

| product | deb | shipped beyond runtime |
|---|---|---|
| research | 125 MB | `design/` 883 files, `references/` 7 604, docs, 62 scripts, tests |
| coding | 146 MB | `FOUNDATIONS/` 265, `design/` 340 (tokens + full spec), ledger, reports, dev verifiers |
| supervisor | 84 MB | `context/` 73, `data/` 179, `tasks/` 1 341 operator files, dev verifiers |
| job | 84 MB | `results/` 2 619, `ledger/` 1 121, `tasks/` 1 397, `Strata/` 6 096 |
| study | 865 MB | `ledger/` 4 216, `context/` 234, `db/` seed, `server/node_modules` 8 101, tests |

Target layout (same in all five repos):

```
<repo>/
  design/        # D: design decisions, specs, design diagrams only
  development/   # V: tests, packaging, build scripts, dist/build, FOUNDATIONS,
                 #    plans/audits tracking, spec tooling, dev-only scripts
  production/    # R: the runnable application (what a user runs/sees)
  README.md VERSION LICENSE AGENTS.md .gitignore .github/   # M
# X: ~/.config/peerforge/state/<product>/ (outside all repos, 0700)
```

## 3. Runtime inputs currently in `design/` — must move to `production/`

These directly contradict “design must not affect a running application”:

1. **coding**: `design/tokens/` is imported by the console CSS and is copied into
   the deb deliberately; the full v9.10 spec and density doc are copied too. The
   tokens must live in `production/gui/tokens/` (or production assets); the spec
   copy becomes design-only and is no longer shipped.
2. **research**: the observatory reads `design/specs/audits/*.json`
   (`gui/backend/main.py:467+`) and `adverge/config.json` names
   `eval_set_path: design/spec/audits/research_eval_set.jsonl`. The eval harness
   is a development tool, the report data is a runtime read → move the harness to
   `development/`, publish the report data under
   `production/assets/eval/`, and point the reader there.
3. No other runtime reader of `design/` was found; `docs/user-guide/` (GUI help)
   is production documentation, not design.

If the operator wants `design/` to be *literally* pure design, these two moves
are part of the implementation (small, testable code changes).

## 4. Per-repository mapping (top-level items)

Legend: **P** production, **D** design, **V** development, **X** external state,
**M** repo meta, **S** split (with note).

### peerforge-adverge-research
| current | → | note |
|---|---|---|
| adverge, peerforge, gui, assets, config, agents.yaml, agents.example.yaml | P | runtime package/config/console |
| native-gui (sources, window) | P (S) | sources/templates → P; `native-gui/*/target/` (1.4 GB) → V build output |
| references | X | operator's curated shelf (7 604 files) read at runtime |
| docs/user-guide, KEY_SECURITY, AI_USE, PROVIDER_DISCLOSURE | P | user-facing documentation shipped with the app |
| design | D | specs + design diagrams; eval harness/report data move out per §3 |
| docs/ARCHITECTURE*, MODE_NAMING, patterns, swarm_phased, diagrams | D | architecture/design decisions |
| docs/plans, docs/research, docs/handoffs, AGENT-HANDOFF*.md, docs/audit | V | change tracking/development notes |
| tests, packaging, deploy, integrations, tools, scripts/spec, scripts/qa | V | dev/test/tooling |
| scripts (62 files) | S | production: `verify_trust_plane.py` (service ExecStartPre) + runtime helpers used by `bin/`; V: build_deb, check_secrets, spec/qa/audit tools |
| tasks, workspace | X | run records/scratch |
| build (5.5 GB), dist | V | build outputs |
| .git, .github, README, pytest.ini, install.sh | M/V | `.git` meta; CI/install → V |

### peerforge-adverge-coding
| current | → | note |
|---|---|---|
| adverge, gui, assets, config, index.html | P | runtime console/CLI |
| native (Rust sources) | P (S) | `native/rust`/bin sources → P; `native/rust/target/` → V build output |
| design/tokens | P (move out of design) | runtime CSS tokens; design/ then keeps only specs/density docs |
| design/specs, design/OPERATOR-CONSOLE-DENSITY.md | D | design only; stop shipping |
| FOUNDATIONS (traceability + 6 diagram styles) | V | spec-change tracking |
| docs/user-guide, KEY_SECURITY, AI_USE, PROVIDER_DISCLOSURE | P | user-facing docs |
| docs/ARCHITECTURE, MODE_NAMING, modes, POC_MAP | D | design decisions/architecture |
| docs/plans, docs/qa, reports, INV_REMAP, STUB_REGISTER, BUILD_PLAN | V | development tracking |
| tests, packaging, deploy, scripts (49) | V | tests/build/tooling; no script is referenced by the installed unit today |
| tasks, workspace, ledger | X | run state |
| dist (3.2 GB), __pycache__ | V | build outputs |
| README, VERSION, AGENTS.md | M | repo meta |

### supervisor-prep
| current | → | note |
|---|---|---|
| adverge, assets, config, gui, prompts, libexec-like wrappers | P | runtime |
| scripts (146) | S | P: `supervisor_prep.py`, `gui_launcher.py`, `wiki_server.py`, `verify_trust_plane.py`, `execute_prompt.py`, `batch_processor.py`, `ensure_vllm.sh`, `uninstall.sh`, start-chain helpers; V: build_deb, install/cleanup, spec/qa, one-off data-cleaning scripts |
| data | X (S) | bundled wiki/researcher content is operator data → state dir; if a seed is required for first run, ship it under `production/data/` |
| context | X | ingested CVs/context |
| tasks (1 341), results, logs, test-output*, test_output, test-output-par, misc | X/V | operator run state and dev scratch |
| design | D | design only |
| guidelines, plans, docs/plans | D or V | guideline/decision documents → D; change-tracking plans → V (operator choice) |
| docs/user-guide, KEY_SECURITY, AI_USE, PROVIDER_DISCLOSURE | P | user-facing docs |
| docs/ARCHITECTURE, MODE_NAMING, GUI_*, ARCHITECTURE/ | D | architecture/design |
| docs/qa, docs/research, reports, cross-repo reports | V | development tracking |
| tests, packaging, deploy, start-*.sh | V (start-*.sh) / S | start scripts are runtime launchers → P; packaging/tests → V |
| models (6.5 GB), build (403 MB), dist (2.6 GB) | V | local model caches/build outputs |
| README, VERSION, AGENTS.md, GEMINI.md | M | meta |

### job-search
| current | → | note |
|---|---|---|
| adverge, src, gui, config, prompts, start.sh, systemd units | P | runtime pipeline/console/service definitions |
| Strata (6 096 files) | P/X (decision) | local Strata gateway; production runtime dependency if shipped, otherwise V/dev |
| data | X (S) | wiki/seed content → production/data if needed at first run, otherwise state |
| context, credentials, results (2 619), ledger (1 121), tasks (1 397), logs | X | operator state; credentials never in repo |
| models, node_modules, MagicMock, upskill, __pycache__ | V/X | dev caches/scratch |
| design | D | design only |
| guidelines | D | guidance documents |
| docs/user-guide, KEY_SECURITY, AI_USE, PROVIDER_DISCLOSURE | P | user docs |
| docs/ARCHITECTURE, MODE_NAMING, MODE_CASCADE_HANDOFF, matrix architecture | D | design decisions |
| docs/plans, docs/qa, gap audits, progress reports, bug reports | V | development tracking |
| scripts (68) | S | P: `wiki_server.py`, `run_discovery.py`, `run_recruiter.py`, `provider_cli.py`, `ensure_vllm.sh`, `verify_trust_plane.py`, `native_gui.py`; V: build_deb, install_service, feature_audit, dev utilities |
| tests, packaging, deploy | V | tests/build/deploy |
| dist (2.1 GB) | V | build output |
| README, pyproject, requirements, VERSION | M/V | meta + build inputs |

### exam-prep/study-prep
| current | → | note |
|---|---|---|
| adverge, native_gui, peerforge, client (sources), server (sources), config, prompts, study-prep | P | runtime web/native app |
| client/node_modules, client/dist, server/node_modules | V (S) | build outputs/deps; `client/dist` is built and shipped → built under V, installed under P |
| scripts (118) | S | P: `wiki_server.py` (HTML server), `ensure_vllm.sh`, `promote_data.py`, `quality_hub.py`, `uninstall.sh`, `seed_coding.js` if runtime; V: `build_deb.sh` + many `test_*.py`/verifiers |
| data, db (seed exam archive), extracted_md, preparation_materials | P (S) / X | decide seed-vs-operator: seed under `production/data`; operator input → X |
| context, ledger (4 216), tasks, logs | X | ingestion context + run history |
| node_modules, models (6.5 GB), dist (17.8 GB), __pycache__ | V | build/dependency caches |
| design | D | design only |
| guidelines, plans, docs/plans | D/V | decisions → D; tracking plans → V |
| docs/user-guide, KEY_SECURITY, AI_USE, PROVIDER_DISCLOSURE | P | user docs |
| docs/ARCHITECTURE, SEQUENTIAL_RUNNER, APP_SERVICE_CONTRACT, MODE_NAMING | D | design/architecture |
| docs/qa, quality audits, bug reports, PROGRESS | V | development tracking |
| tests, deploy, packaging | V | tests/build |
| README, VERSION, AGENTS.md | M | meta |

## 5. Answers to the operator's direct question

**“dist obviously has to go under development, right?” — Yes.** `dist/` and
`build/` are build outputs (`development/dist/`, `development/build/`), as are
`node_modules`, `.venv`, Rust `target/`, `__pycache__` and model caches. The deb
builder reads production sources and writes `development/dist/`.

## 6. Risks and effort (why this must be phased)

Moving the runtime tree under `production/` touches, per repo:

- Python import roots and every `from adverge…`/`from peerforge…` runner script,
  plus `.pth`/`sys.path` setup and installed-wrapper paths;
- the five build scripts and `packaging/build_deb.py` (staging paths), the
  systemd units' `ExecStart*` paths and `WorkingDirectory`;
- spec/path expectations: POC maps, complete-copy fences (`resync_complete.py`),
  `spec_cursor.py`, control-plane manifests/seals, diagram paths;
- tests that compute `ROOT`/`Path(__file__).parents[...]` and read
  `design/specs/`, `docs/`, `tasks/`;
- GUI static-serving roots, native Rust build paths (`native-gui/window`,
  `native/rust`), study `client`/`server` build and serve paths;
- user-guide generation paths and deb payload allowlists.

That is why the plan starts with the **boundary** (packaging allowlist + state
relocation + split mixed dirs) before any directory is renamed, and keeps a
checkpoint tag (`checkpoint/2026-12-04-pre-next-request`) for rollback.

## 7. Proposed implementation plan (after approval)

**Phase A — freeze the boundary (no moves).**
Add `tests/test_tree_contract.py` per repo encoding the mapping above (a
forbidden-import test: production code may not import/read `design/` or
`development/`; a packaging test: debs may not contain X/V/D trees). This creates
a red/green target without touching layout.

**Phase B — split mixed directories in place.**
1. `design/`: move coding tokens → `production/gui/tokens`; move research eval
   harness → `development/`, publish eval report data under
   `production/assets/eval/`; repoint readers; no top-level rename.
2. `scripts/`: split runtime scripts into `production/scripts/` (or keep dir but
   produce an explicit runtime list used by builders/wrappers) and dev scripts
   into `development/scripts/`; update wrappers/units/`ExecStartPre`.
3. `docs/`: split user-facing docs ↔ design docs ↔ development tracking docs.
4. Operator state: exclude `tasks/`, `ledger/`, `results/`, `context/`, `data/`,
   `references/`, `logs/`, `reports/`, `credentials/`, `db/` from git/payloads and
   point runtime at `~/.config/peerforge/state/<product>/`; provide migration for
   existing local state (move, don't delete).

**Phase C — create `production/` (the runnable POC).**
`git mv` the R trees into `production/`; update imports/build/launchers/units,
GUI static roots, native build paths; local run command becomes
`production/start*`/`python -m …` from `production/`. Update POC maps and add a
spec amendment (research PART 491 / coding PART 427) describing the tree layout.

**Phase D — create `development/`.**
Move V trees (`tests`, `packaging`, `dist`, `build`, `FOUNDATIONS`, dev docs,
spec tooling, `scripts/qa`, `scripts/spec`, CI helpers). Builders read
`production/` and write `development/dist/`.

**Phase E — packaging allowlist + shrink.**
Debs stage only `production/` (+ user docs + systemd/templates); payload tests
assert no `development/`, `design/`, X trees, no `test_*.py`/`verify_*.py` except
the documented runtime `verify_trust_plane.py`; re-measure sizes (expected
research ≈ runtime code+assets, study loses node_modules/ledger; big reductions).

**Phase F — documentation, diagrams, suites, debs, commit.**
Update READMEs, ARCHITECTURE, user guides (all formats), POC maps, diagrams (+
tree-layout diagram), registers; run all suites; uninstall installed debs;
rebuild debs (not reinstall); commit; merge/checkpoint.

Acceptance: the five requirements from the request hold, verified by the new
tests (no runtime dependency on design/development; no shipped dev/state; keys
work from POC alone; suites green; deb payload allowlist).

## 8. Open questions (blocking before Phase A)

1. Confirm the target layout exactly: `design/`, `development/`, `production/`
   at each repo root, with root meta files (README, VERSION, LICENSE, AGENTS.md,
   .gitignore, .github) staying at the root.
2. Confirm operator state (`tasks/ledger/results/context/data/references/logs/
   reports/credentials/db`) moves outside the repo to
   `~/.config/peerforge/state/<product>/` (and is gitignored). Existing local
   state is migrated, never deleted.
3. Confirm user-facing product documentation (`docs/user-guide/` and the
   KEY_SECURITY/AI_USE/PROVIDER_DISCLOSURE documents) lives under
   `production/docs/`, while architecture/design decisions live under `design/`
   and plans/audits under `development/`.
4. Confirm the two design→production moves in §3 (coding tokens; research eval
   report data) are acceptable code changes.
5. `Strata` (job, 6 096 files), study `db/` seed, and local `models/` caches:
   production runtime content, or development/local-only? (My audit treats
   seeds under production, caches under development, Strata as a decision.)
6. Big-bang move vs phased: approve Phases A–B first (safe, testable), with the
   actual `production/`/`development/` renames in C–D once A–B are green?

## 9. Refinement: design-authored inputs consumed during development

The operator clarified that in **supervisor-prep, job-search and study-prep** these
items are *design-authored* content even though development code ingests them to
generate the `data/` folders (and the `credentials/` inputs are used to generate
the user profile for matching): `guidelines/`, `context/`, `credentials/`,
`scripts/`, `prompts/`, `docs/ARCHITECTURE.md`, `README.md`. The audit traced the
actual consumers of each one so the split does not rely on the label alone.

Evidence (file:line, consumers in the repo):

| item | development consumers | runtime consumers | finding |
|---|---|---|---|
| `guidelines/` (16 MB, 14–18 files incl. the v9.10 spec copy, UI-UX patterns, design system) | `scripts/docs_claims.py`, `scripts/harness_purge_audit.py`, `scripts/qa/mode_contract_gate.py`, spec/QA tests, `src/wiki_adversarial.py` (comments only) | none found | **design D** — consumed only by dev tooling (allowed); debs must stop shipping it |
| `prompts/` (authored prompt specifications) | `scripts/feature_audit.py`, discovery/consolidation scripts | **yes**: supervisor `scripts/execute_prompt.py` reads `prompts/rlm-instructions.md`; job `src/recruiter.py` reads `prompts/find-a-job-prompt.md` and `prompts/personal-considerations.md` | **dual D/P**: canonical authored copy in `design/prompts/`, deployed copies in `production/prompts/` generated by the build, with a sync test so runtime never reads `design/` |
| `context/` (personal documents/screenshots: 22 png + 11 md + 9 pdf + 4 jpeg in supervisor, etc.) | ingestion/data-generation scripts (`context_tools.py`, `process_additional_sources.py`, `audit_content_quality.py`), GUI ingestion UI | **yes**: supervisor `gui/frontend/settings-ingestion.js`/`settings-observability.js`/`links.js`; job `gui/assets/ingestion.js`/`observability.js`; study GUI ingestion | **conflict**: the rule says `design/` may not affect a running app, but the GUI reads this folder at runtime and it holds *personal* documents → recommend **external operator state** (`~/.config/peerforge/state/<product>/context/`) with the UI reading the configured path; if kept as design input, the GUI must be changed to read the external copy |
| `credentials/` (personal CV/resume/transcript PDFs, 12 MB; untracked in git) | profile/context generation (`adverge/profile_context.py`, `src/ingestion.py`) | **yes**: GUI profile/observability pages | **external operator state** (personal data, not design decisions); never git-tracked, never shipped |
| `scripts/` (146/68/118 files) | build, QA, spec, data-generation utilities | **yes, several**: installed wrappers/units execute `supervisor_prep.py`, `gui_launcher.py`, `wiki_server.py`, `verify_trust_plane.py`, `ensure_vllm.sh`, `execute_prompt.py`, `batch_processor.py` (supervisor); `wiki_server.py`, `run_discovery.py`, `run_recruiter.py`, `provider_cli.py`, `native_gui.py`, `ensure_vllm.sh`, `verify_trust_plane.py` (job); `wiki_server.py`, `ensure_vllm.sh`, `promote_data.py`, `quality_hub.py` (study) | **must be split**, not one folder: runtime entry/server/ingestion/verifier scripts → `production/scripts/`; build/QA/spec/data-generation → `development/scripts/`; authored **documentation about** scripts (`SCRIPTS_REFERENCE.md`, `SCRIPTS_README.md`) → design |
| `docs/ARCHITECTURE.md`, `README.md` | dev tooling reads them for claims/consistency (`docs_claims.py`, `harness_purge_audit.py`, spec sync, build script); no runtime read (the `worktree.py` hit is about artifacts it writes, `lesson_recurrence.py` only references the name in comments) | none found | **design D** (architecture/product design decisions). Keep `README.md` at the repo root for convention, but it is design-owned content; `docs/ARCHITECTURE.md` moves under `design/` |

### 9.1 The new privacy finding (independent of the layout decision)

The shipped packages contain the personal-context material: **supervisor ships 35
personal files (pdf/jpeg/png), job 27, study 112** under `context/`, and
`context/` is currently **git-tracked** (supervisor 56 files, job 40, study 173,
including `Lana-Resume`/statement-of-purpose-style PDFs). `credentials/` is
untracked (correct) but is read at runtime. This must be fixed in Phase B
regardless of where the folders land: exclude personal inputs from debs, stop
tracking them in git (keep local copies), and read them from the external state
directory. This is a privacy defect, not a design one — and it is the strongest
argument for treating `context/`/`credentials/` as operator state rather than
product design content.

### 9.2 Revised placement for these items

| item | new home |
|---|---|
| `guidelines/` | `design/guidelines/` (design only; not shipped) |
| `prompts/` | canonical `design/prompts/`; deployed `production/prompts/` synced by build + test |
| `context/` | external state (`~/.config/peerforge/state/<product>/context/`), configurable; remove from git tracking; never shipped |
| `credentials/` | external state (`~/.config/peerforge/state/<product>/credentials/`); never tracked/shipped |
| `scripts/` | split: `production/scripts/` (runtime entry/server/verifier/ingest helpers), `development/scripts/` (build/QA/spec/data generation), `design/SCRIPTS_REFERENCE.md` (authored docs) |
| `docs/ARCHITECTURE.md` | `design/ARCHITECTURE.md` (design decision record) |
| `README.md` | stays at repo root (repo meta + product design overview) |

## 10. Revised blocking questions (these replace/extend §8)

1. `context/` + `credentials/`: accept **external operator state** (recommended;
   satisfies "design must not affect the running app" and fixes the personal-data
   packaging/git leak), or keep them under reproducible design inputs with the GUI
   reading an external copy?
2. `prompts/`: canonical copy in `design/` with a build-synced
   `production/prompts/` (recommended), or move prompts wholly to production and
   keep only prompt *documentation* in design?
3. `scripts/`: accept the three-way split (runtime → production, build/QA/spec →
   development, authored script documentation → design)?
4. `README.md` stays at the root while being design-owned content (recommended),
   or move to `design/README.md` and keep a minimal root stub?
5. Tracked personal `context/` files: stop tracking (keep local copies) and add to
   `.gitignore`? Existing git history still contains them; rewriting history is a
   separate, explicitly-approved operation — confirm whether that is wanted.
6. Study `data/`, `db/` seed, job `data/`: production seed content (needed on
   first run) or generated/external state? This decides what, if anything, ships
   as data.

## 11. Revision 3: four root folders — design / development / production / releases

Operator's preferred final shape: **only four root folders** in each repo, with two
subfolders each (except releases), and a strict staging pipeline. This replaces
the `design/` + `development/` + `production/` three-root sketch in §2/§5 of this
document and in the five `docs/CLEANUP_PLAN.md` files (they will be reissued in
this shape before any implementation).

```
<repo>/
  design/
    specs/   end-to-end specification that can rebuild development from scratch;
             v9.10 spec, architecture decisions, design diagrams, UX/design
             system, guidelines, API contracts
    data/    persistent canonical data (public-provenance seed content, fixtures,
             example configs); never private uploads, never deleted
  development/
    code/    source of truth: runtime code, tests, FOUNDATIONS, packaging, build
             scripts, dev tooling, native sources, user-guide sources
    data/    developer data: local test uploads/fixtures/generated outputs
             (persistent or not; private local test material stays here, ignored)
  production/
    code/    assembled staging install (copied from development/code by the
             build), the runnable POC/test target, wiped per test cycle
    data/    disposable test data, seeded from design/data + development/data,
             wiped per test cycle
  releases/
    vX.Y.Z/  final .deb(s) + checksums/signatures; work/ = ephemeral build
             staging (gitignored, wipeable)
  README.md VERSION LICENSE AGENTS.md .gitignore .github/   # root meta files
```

### 11.1 Flow

`development/code` (write, git) → build → `production/code` (staging, disposable)
+ `production/data` (test data, disposable) → live end-to-end test → package →
`releases/vX.Y.Z/*.deb`. `design/specs` is the rebuildable specification;
`design/data` holds the canonical seed material that is copied into
`production/data` for tests and (for shippable content) into the package seed.

### 11.2 Mapping of the existing trees into the four roots

| current tree (research/coding) | new home |
|---|---|
| `design/` (specs, audits, tokens, density doc) | `design/specs/` (runtime tokens move to `development/code/gui/tokens`; eval harness to `development/code/`, eval report data to `design/data` or a runtime asset) |
| docs: ARCHITECTURE, MODE_NAMING, patterns, POC maps, diagrams | `design/specs/` |
| docs: user-guide | `development/code/docs/user-guide` (built/copied into `production/code/docs`) |
| docs: plans, research extracts, handoffs, QA | `development/code/docs/` (tracking) |
| `adverge/`, `gui/`, `peerforge/`, `config/`, `assets/`, `bin/`, `index.html`, native sources | `development/code/` (assembled into `production/code`) |
| runtime scripts (`verify_trust_plane.py`, launchers/servers) | `development/code/scripts/` (copied to `production/code/scripts`) |
| dev scripts (build/QA/spec/data-gen) | `development/code/scripts/` |
| `tests/`, `packaging/`, `deploy/`, `tools/`, `integrations/`, `FOUNDATIONS/` | `development/code/` |
| `dist/`, `build/`, native `target/`, toolchain bundles | `releases/work/` (ephemeral) resp. `releases/vX.Y.Z/` (final packages); gitignored |
| `references/` shelf, `tasks/`, `workspace/`, ledgers, reports run data | outside the repo (operator state) or `development/data/` for local tests (ignored) |
| private `context/`, `credentials/` | outside the repo (operator data); never tracked, never packaged |

| current tree (supervisor/job/study) | new home |
|---|---|
| guidelines, ARCHITECTURE, README design content, mode docs, design system | `design/specs/` |
| public wiki seeds, registries, study question bank/exam-wiki/coding questions, seed DB archive | `design/data/` (with `manifest.json` + provenance) |
| runtime code (`adverge/`, `gui/`, `src/`, `server/src`, `client/src`, `native_gui/`, `peerforge/`, `config/`, `prompts/`, runtime scripts) | `development/code/` (assembled into `production/code`) |
| tests, packaging, build scripts, FOUNDATIONS-style tracking, plans/QA, node_modules/models caches | `development/code/` resp. `releases/work/`/external cache |
| private `context/`, `credentials/`, personal generated wiki/profiles, `tasks/`, `results/`, `ledger/`, `logs/`, Mongo data | outside the repo (operator state); local test copies only in `development/data/` (ignored) |
| generated study content from public sources | `design/data/` (audited, shippable) |

### 11.3 What still needs a decision (blocking the reissued plans)

1. **Root meta files:** confirm README/VERSION/LICENSE/AGENTS.md/.gitignore and
   `.github/` stay at the repo root (only four *folders*, plus these files). GitHub
   Actions requires `.github/` at root unless workflows move to another CI.
2. **design/data scope:** confirm it is the canonical public seed/fixture data
   (study questions/exam-wiki/coding questions, generic wiki seeds, example
   configs, provenance manifest) and that private uploads never go there.
3. **production/data wipe:** confirm it is seeded from `design/data` (+ optional
   local test uploads from `development/data`) and wiped every cycle; real user
   data lives outside the repo (`~/.local/share/peerforge/<product>/data`).
4. **releases scope:** confirm `releases/vX.Y.Z/` holds only final packages +
   checksums/signatures, with `releases/work/` as the ephemeral build staging
   (or should build staging live in `production/`?).
5. **development/code vs production/code duplication:** confirm
   `development/code` is the only edited source and `production/code` is always
   assembled by the build (never hand-edited).
6. **FOUNDATIONS/tests:** confirm they live only in `development/code/` and are
   never copied to production/releases/design.
7. **Git history:** private `context/` files are in past commits; removing them
   needs explicit approval for a history rewrite (destructive) — otherwise clones
   keep the exposure.

**Answer to the operator's two questions:** (1) yes, the previous plans should be
redone in the four-root shape — the mapping and flow above are the replacement;
(2) the shape makes sense as a standard source → staging → release pipeline, with
the caveats above (root meta files, design/data definition, staging duplication,
release scope) that must be confirmed first.

## 12. Revision 4: preservation-first copies and the historical private folders

Operator recommendation: before any restructuring, **copy the historical folders
(`credentials`, `context`, `guidelines`, `plans`, `prompts`, `scripts`) into
`design/data/`** per repo as a safety net, then decide keep/delete. Those folders
are ~80% likely to contain private material from the project's start, so they must
never be packaged, and must be isolated like the API keys: the app works without
them, and a fresh install asks the operator to supply/upload their own documents.

### 12.1 What actually exists (audited)

| repo | credentials | context | guidelines | plans | prompts | scripts |
|---|---|---|---|---|---|---|
| job-search | 8 files, 12 MB (untracked) | 42 / 31 MB (40 tracked) | 14 | 6 | 13 | 98 (66 tracked) |
| supervisor-prep | **absent** | 71 / 31 MB (56 tracked) | 16 | 5 | 35 | 307 (164 tracked) |
| study-prep | **absent** | 283 / **2.8 GB** (173 tracked) | 18 | 7 | 7 | 689 (133 tracked) |
| research | **absent** | absent | absent | absent (docs/plans: 4) | absent | 103 (70 tracked) |
| coding | **absent** | absent | absent | absent (docs/plans: 3) | absent | 111 (65 tracked) |

For research/coding the historical equivalents are already design material
(`design/`, `docs/plans`, design docs); those are preserved instead of nonexistent
folders.

### 12.2 PII signals found (counts only; no values recorded)

Conservative text scan (email / name-like token / home-path / phone-like patterns)
over those folders:

| repo | folder hits |
|---|---|
| job | context: 10 name, 4 home-path; guidelines: 24 name; prompts: 10 name; scripts: 12 name, 7 home-path; `credentials/` = personal PDFs |
| supervisor | context: 3 email, 49 name, 4 home-path; prompts: 3 email, 21 name; guidelines: 22 name; scripts: 4 name |
| study | context: 4 email, 5 home-path + personal PDFs/images; scripts: 28 name, 4 home-path; guidelines: 16 name |
| research | scripts: 1 email, 20 name, 4 home-path |
| coding | scripts: 12 name, 4 home-path |

So the “~80% private” assumption is supported for at least some files in
`context/`, `credentials/`, `prompts/` and `scripts/`; guidelines/plans are mostly
design text but can mention the operator.

### 12.3 `design/data` becomes two things

- `design/data/historical/<folder>/` — byte-for-byte preservation copy made
  **before** cleanup; private, `chmod 700`, **gitignored** (never committed,
  never packaged). This is the safety net and the private archive.
- `design/data/seed/` — the only committable/shippable part: public-provenance
  canonical content (study questions/exam-wiki/coding questions, generic wiki
  seeds, registries, example configs) with a `manifest.json`. The build copies it
  into `production/code/seed` / `production/data`, never the reverse.

Copying private folders into a **git-tracked** `design/data` would double the
exposure, so the vault must be ignored; only `seed/` may be tracked.

### 12.4 Isolation and re-ingestion (keys as the model)

- debs ship no historical folder, no vault, no seed beyond the audited public
  content; the payload test forbids `design/` entirely.
- fresh install: app runs with an empty user data dir (`~/.local/share/peerforge/
  <product>/data`, 0700) + public seed; `postinst` prints `docs/UPLOAD_GUIDE.md`
  and creates the data skeleton;
- the operator re-supplies what they want from the vault through the existing
  ingestion UI (job/supervisor profile uploads, study Settings → Ingestion);
  generic runtime prompts/scripts ship with the code, personal prompt text is
  supplied by the operator, personal `context`/`credentials` are optional;
- re-ingestion playbooks are in each repo's `docs/CLEANUP_PLAN.md` §6.

### 12.5 What this answers / what remains

Answered: the historical folders are preservation-first; design/data holds a
private vault + a public seed subfolder; isolation uses the keys model (empty
install, operator-supplied private documents, UI guidance, no packaging).
Remaining confirmations: (1) vault is gitignored (recommended) and `seed/` is the
only committable part; (2) production/data is seeded from seed/+fixtures and wiped;
(3) releases holds packages + `work/`; (4) root meta files stay at root; (5) git
history rewrite approval; (6) research/coding preserve their equivalents
(`docs/plans`, `design/`) instead of absent folders; (7) personal runtime prompts
(job `personal-considerations.md`, supervisor personal prompt texts) become
operator-supplied data with a generic packaged fallback.
