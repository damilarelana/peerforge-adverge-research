## 2027-01-01 — Console output retest fixes (DeepSeek Fetch, paper guidance, diagnostics)

- **Goal:** fix the three output issues seen in the latest console-backed run.
- **Completed:** bootstrap repairs old disabled/null DeepSeek Fetch blocks even
  when `query_understanding` already exists; paper-guided exploration is gated
  to scholarly source routes; request-read diagnostics mark the category gap
  as resolved by query understanding with the route domain. Updated
  ARCHITECTURE/installation docs and added regression tests.
- **Verification so far:** targeted **75 passed**; resynced spec copies 79/79;
  rerun of affected spec/doc/locale/console tests **103 passed**.
- **Installed retest (commit `5d48346`):** service config repaired to
  `deepseek_fetch.enabled=True` with `/v1/tools/fetch`; installed console
  prompt `20261231T233600Z-cosmic-garou-versus-kaido-who-wins` cited 5 sources
  (Comic Vine/VS Battles/SpaceBattles community forums, Kaido-side evidence
  included), 10 grounded claims, no paper-guidance section,
  `paper_grounding=not_applicable`, and resolved-culture diagnostic.
- **Pending closeout:** final rebuild/install from this evidence commit, publish
  snapshot/tag/release and run the workspace gate.
- **How to resume:** inspect service config through `/api/v3/settings/config`;
  run `/usr/bin/peerforge research run --mode swarm_convergence --run-mode live
  --json "Cosmic Garou versus Kaido ... who wins"`; check cited sources,
  `paper_guidance`, and the request-read block.

## 2026-12-31 — Remaining output and CLI/UI task-store fixes

- **Goal:** fix the remaining issues from the installed-prompt/UI inspection.
- **Completed:** persistent `ADVERGE_TASKS_DIR` and console URL in the launcher;
  installed CLI submits to the active console and waits for status (local
  fallback when unreachable), so the app sees CLI runs; non-medical
  `no_high_evidence` wording; community/forum `source_kind` labels; grouped gap
  claim-id listing; non-scientific `paper_grounding.status=not_applicable`.
  Added `tests/test_output_quality_and_console_store.py` and updated
  installation/architecture docs.
- **Verification:** targeted fixes **138 passed**; final full suite **4317
  passed, 5 skipped** (376.35 s); spec copies 79/79.
- **Pending closeout:** rebuild/reinstall, run the installed prompt through the
  console-backed CLI, verify the UI shows it and recheck modal controls/picker,
  republish snapshot/tag/release and run `misc/verify_release_sync.py`.
- **How to resume:** check `/var/lib/peerforge` service task store via the UI;
  inspect `source_kind`, `paper_grounding.status=not_applicable`, and
  `no_high_evidence` text in a culture report; run the focused test file.

## 2026-12-31 — Installed prompt retest: stale config, service restart, auto-route marker

- **Goal:** verify the reported prompt on the installed package and fix the
  upgrade-path defects it exposed.
- **Defects and fix:** stale seeded `config.json` ignored new package defaults
  (no `query_understanding`, old DeepSeek blocks disabled/null, old medical
  profile); `postinst` did not restart an active service; omitted
  `--source-types` was normalized into explicit defaults so automatic routing
  never ran. Added `adverge/config/bootstrap.py` + wrapper migration, restarted
  active service in `postinst`, recorded `source_types_defaulted` in request
  normalization and used it in `pipeline_hook`.
- **Pre-push verification:** full suite **4309 passed, 5 skipped** (374.85 s);
  targeted suites **167 passed**; migrated-config prompt run returned
  `domain=culture`, `source_types=["web"]`, adapters `wikipedia` +
  `deepseek_search`, 10 claims, 5 cited sources, synthesis `ok`, 33 off-topic
  pruned.
- **Final closeout:** rebuild/reinstall this commit, verify migration and
  service restart, retest the installed prompt read-only, publish snapshot/tag/
  release, run `misc/verify_release_sync.py`. No post-push commit.
- **How to resume:** inspect `~/.local/state/peerforge/config.json` (or
  `/var/lib/peerforge/config.json`), confirm `retrieval.query_understanding`
  and enabled DeepSeek breadth; run the installed prompt and check
  `query_understanding.json` / `workflow_mapping.json`.

## 2026-12-31 — Final package closeout (pre-push evidence)

- **Goal:** close out the layering/workflow-mapping and prompt-understanding
  hardening with a clean 9.10.118 package, installed build, code-rooted
  snapshot/tag/release assets and a passing five-repo gate.
- **Pre-push verification:** full suite **4303 passed, 5 skipped** (371 s);
  focused mapping/task/pattern tests **57 passed**; final doc/spec tests
  **100 passed**; spec complete copies 79/79 identical; archive byte-identical;
  control-plane manifest PASS; dry build from clean `fc3b7c7` passed secret/doc
  gates and produced the 12 MB deb with window and
  `BUILD_INFO.json` `{"version":"9.10.118","commit":"fc3b7c7","dirty":false}`.
- **Closeout sequence (from this commit):** rebuild cleanly, refresh
  `releases/v9.10.118/`, install via `pkexec dpkg -i`, verify installed
  `BUILD_INFO.json` matches `HEAD` and service `/research` 200, publish the
  code-rooted snapshot (`HEAD:development/code`), force-update tag `v9.10.118`
  and release assets, run `misc/verify_release_sync.py` read-only. No post-push
  commit is created.
- **How to resume:** check `/usr/lib/peerforge/BUILD_INFO.json` and
  `systemctl is-active peerforge-adverge-research`; run the workspace gate
  `python3 misc/verify_release_sync.py`.
  Traps: the remote main must stay a parentless root commit whose tree equals
  `git rev-parse HEAD:development/code`; release assets must match local files
  by name, size and SHA-256; `RELEASE.json.commit` must equal the last commit
  touching `development/code`.

## 2026-12-31 — Abstraction-layer profile, swarm-vs-agent repetition and sized task breakdown

- **Goal:** make the workflow mapping distinguish which work happens at the
  sub-agent/pattern, agent, AC-mode configuration, topology, interaction
  protocol and orchestration layers; show conceptual repetition at the swarm
  level between agents; and size task breakdowns by stages/tasks/calls with
  assignment, role and expected output.
- **Tasks completed:** rewrote `adverge/phases/workflow_mapping.py` to schema 2
  with `ABSTRACTION_LEVELS`, `layers`, `mode_profile`, `repetition` and
  `task_breakdown`; separated execution PhasePlan roles from AC stage-panel
  roles; recorded mode configuration, phased nested agent mode, task-tree
  profile, dedicated runners and topology critique pairs; added stage/task
  sizing and per-stage/task role, output, layer and call estimates; spread
  advisory pattern tasks across eligible mode roles; corrected phased topology
  default (mesh); added four workflow-mapping regression tests; updated
  ARCHITECTURE, README feature rows, OPEN_GAPS, memory and this handoff.
- **Verification:** `pytest -q tests/test_workflow_mapping.py
  tests/test_task_plan.py tests/test_work_kinds_patterns.py` → **57 passed**;
  full suite `python3 -m pytest -q` → **4303 passed, 5 skipped** (371 s);
  spec complete copies 79/79 identical after resync/archive.
- **In progress:** none.
- **Pending:** package closeout (`.deb` rebuild/reinstall/publish and
  `misc/verify_release_sync.py`) remains pending.
- **How to resume:** read the top OPEN_GAPS entry; run the focused command;
  inspect `task_breakdown.size`, `layers`, `mode_profile` and `repetition` for
  `swarm_sidekick` vs `swarm_convergence` with `topology: mesh`. Traps:
  convergence's `chair` is an AC stage-panel role while its engine plan member
  is `generator`; pattern tasks are `subagent`/executed only in `swarm_phased`
  and `advisory` elsewhere; call estimates are declared-table estimates, not
  measured calls; topology pairs use stage-panel role names, not the runtime
  frozen pool.

## 2026-12-31 — Workflow mapping across modes/swarm/tasks and saved-key pickup

- **Goal:** make the fixes acknowledge that workflow changes across AC modes,
  swarm topology / interaction protocol / orchestration, and task work kinds
  (image, meeting minutes, prover, story, draft finalization), and fix why the
  saved DeepSeek key was not picked up by Search/Fetch.
- **Tasks completed:** added `adverge/phases/workflow_mapping.py` (deterministic
  mapping from prompt understanding/work kind to named workflow patterns,
  recorded AC mode + swarm axes, role assignment from the selected mode plan,
  explicit brain split, iteration/repair reconciliation); wired into
  `task_plan`, `pipeline.entry`, research CLI, `query_understanding`,
  `swarm_phased`, `loop.py` and `gate_repair.py`; fixed nested advisory
  `task_kind` handling in `patterns.classify_work` and added work-kind aliases;
  updated `secrets_store.retrieval_secret` plus provider/connections key
  presence to resolve a saved credential whose env field is null via the
  provider record/catalog; updated ARCHITECTURE, user guide/French guide, audit
  record, memory and this tracking doc; added `tests/test_workflow_mapping.py`
  and a nested-task-kind test.
- **Verification:** targeted workflow/key/repair tests **119 passed**; final full
  suite `python3 -m pytest -q` → **4299 passed, 5 skipped** (435 s); live
  operator state without shell `DEEPSEEK_API_KEY`: `resolved_without_env=True`
  from stored provider credential; spec complete copies 79/79 identical after
  resync/archive.
- **In progress:** none.
- **Pending:** package closeout (`.deb` rebuild/reinstall/publish and
  `misc/verify_release_sync.py`) remains pending; native binary was not rebuilt
  for this Python-only change.
- **How to resume:** read the top OPEN_GAPS entry and run
  `cd development/code && python3 -m pytest -q tests/test_workflow_mapping.py
  tests/test_task_plan.py tests/test_prompt_convergence_audit.py`; inspect
  `tasks/<id>/workflow_mapping.json` and `understanding_reconciliation.json`.
  Traps: explicit operator `pattern` wins; `pattern: auto` uses the
  deterministic classifier; general stays advisory default; a repair
  reconciliation is evidence, not a new gate; `retrieval_secret` must fall back
  through the provider record when `credentials.json` has `env: null`.

## 2026-12-31 — Prompt understanding, convergence and source-pruning hardening

- **Goal:** fix the reported `Cosmic Garou versus Kaido` failure: the workflow
  model knew it was anime/culture, but academic indexes stayed in the route,
  synthesis prompts were built from unfiltered claims, and a `no_route`
  synthesis fallback published a blind union of unrelated papers. Also remove
  exposed automatic-knob clutter and make DeepSeek Search/Fetch use the same
  configured DeepSeek key.
- **Tasks completed:** cloned/audited prime-agent, dsh, pi, omp, opencode,
  hermes, ante, shepherd, OpenStriker and the AMS/Studio web sources (audit:
  `design/specs/audits/prompt_understanding_and_convergence_audit_2026-12-31.md`);
  hardened `query_understanding`/`decision_models` (whole-phrase reading,
  entities, domain_signals, culture/sports academic withhold, tighter medical
  probe); made `report.select_claims` strict and removed off-topic fallback;
  added report `convergence` smell-test diagnostics and prune note; fixed
  `ac.run_panel` to pass the question to `_claims` and rewrote
  convergence/chair/revision prompts to prune rather than union; added
  direct-answer entity coverage; wired `secrets_store.retrieval_secret` into
  DeepSeek Search/Fetch/registry/tool availability and enabled DeepSeek Fetch
  on `/v1/tools/fetch`; nested automatic diagnostics in the research panel;
  updated source-route UI/i18n/guide/ARCHITECTURE/READMEs and regenerated guide
  editions; added `tests/test_prompt_convergence_audit.py` and updated contract
  tests.
- **Verification:** targeted affected tests **85 passed**; full suite
  `python3 -m pytest -q` → **4286 passed, 5 skipped** (421 s); guide contract,
  French guide, spec complete-copy check (79/79) and control-plane manifest
  PASS; live workflow-model understanding returned `domain=culture` with
  `adapter_route=['wikipedia','deepseek_search']`; Playwright focused UI pass
  **5/5 PASS, 0 console errors** (ledger
  `docs/qa/EXHAUSTIVE_COMPUTER_USE_QA_2026-12-31.md`).
- **In progress:** none.
- **Pending:** package closeout (`.deb` rebuild/reinstall/publish and
  `misc/verify_release_sync.py`) still requires the install/closeout step; the
  external `agent-management-science-results` clone failed over the network
  (remote HEAD `01d0d184`), noted in the audit record.
- **How to resume:** read the top OPEN_GAPS entry and the audit record; run
  `cd development/code && python3 -m pytest -q tests/test_prompt_convergence_audit.py
  tests/test_report_relevance_gate.py tests/test_research_ac_panel.py`; verify
  a culture prompt's route with `query_understanding.understand(...)`. Traps:
  `report.select_claims` intentionally has no off-topic fallback; `ac.run_panel`
  must pass the question to `_claims`; culture narrowing applies to the automatic
  adapter route and model-refined source types, while the keyword-floor sports
  gold keeps source_types for contract compatibility.

## 2026-12-31 — Final-output save location

- **Goal:** stop the final-output modal writing every saved file to the
  service-account fallback `/dev/shm/peerforge-downloads/`; let the desktop
  user choose a folder with a system picker, reuse it for every save in that
  modal opening, and allow Save / Save as… per control, asking again when the
  modal is reopened.
- **Tasks completed:** added native `pf_choose_save_dir` (GTK folder chooser)
  and `pf_save_file` (atomic write, plain filename in an absolute existing
  folder) to the Tauri window with `permissions/save.toml` and capability
  grants; rewrote the modal save flow so the first save picks a folder and
  every save control (md/tex/html, style-pane html/pptx, diagram SVG/PNG,
  artifacts, media) reuses it via `pf_save_file` in the native window or a
  Chromium directory handle in a browser; added the dialog save-location row
  (Choose/Change location…), right-click Save / Save as… menu, localized
  strings and CSS; closing the modal forgets the folder; removed all frontend
  calls to `/final-output-save`; updated guide, French guide strings,
  ARCHITECTURE and both README feature tables; added the
  `tests/final_output_save_harness.mjs` session harness and Rust unit tests.
- **Verification:** harness **26 PASS** (`node tests/final_output_save_harness.mjs
  .`); `cargo test --release --offline` **3 passed**; `cargo build --release
  --offline` rebuilt `native-gui/window/target/release/peerforge-window`;
  targeted UI/docs/spec/contract pytest **424 passed, 2 skipped**, full suite
  **4275 passed, 5 skipped**, then final targeted re-run **311 passed,
  1 skipped**; live Chromium pass on `/research` verified one folder chooser
  per modal opening,
  reuse across md/tex/styled-HTML/diagram/artifact saves, right-click Save /
  Save as…, close/reopen reset, browser-download fallback and 0
  `/final-output-save` requests (`docs/qa/EXHAUSTIVE_COMPUTER_USE_QA_2026-12-31.md`).
- **In progress:** none.
- **Pending:** package closeout (rebuild `.deb`, install it, publish release
  assets and run `misc/verify_release_sync.py`) is not done in this session;
  it needs the installed package rebuild/reinstall step and fresh tree/tag
  equality. The native window binary is already rebuilt from these sources.
- **How to resume:** read the top `OPEN_GAPS.md` entry; run `cd development/code
  && node tests/final_output_save_harness.mjs .` and `cd native-gui/window &&
  cargo test --release --offline`; then run `python3 -m pytest -q` from
  `development/code`, `python3 scripts/spec/resync_complete.py --check`,
  and regenerate the guide editions (`user_guide_contract.py`,
  `user_guide_pdf.py`, `user_guide_man.py`, `build_guide_fr.py`).
- **Traps:** the native window (desktop user) must write the file, not the
  console service (`peerforge` with `ProtectHome=read-only`); the Tauri command
  args use camelCase (`dataB64`); the dialog save session is module state reset
  in `closeFinal()` and `showFinal()`; `pf-doc-style.js` keeps plain browser
  downloads when `prepareSave`/`saveFile` hooks are absent (other hosts).

## 2026-12-31 — Adversarial review and suite hardening

- **Goal:** clear the research repo's full-suite failures and contract drift
  without weakening the UI or deleting existing exploration behavior.
- **Tasks completed:** synced the live spec and rolling archive plus complete
  copies (including `heterogeneous_reviewer.py`); cleaned active vendor-name
  references so the harness purge audit passes; fixed Data clean plural/CSS
  tokens and theme accent tokens; restored truthful composer/status/depth copy;
  added SpecDeck setup-notes section; updated stale dedupe/launcher/path/route
  tests; regenerated guide reference/man/PDF/French artifacts; recorded
  display-brand UI status in `brand-renaming.md`.
- **Verification:** spec gates **103 passed**; targeted UI/docs/harness
  **232 passed**; Part 414 + user-guide contract **32 passed**; full suite
  **4272 passed, 5 skipped** (`pytest -q`).
- **Package closeout (2026-12-31):** rebuilt `9.10.118`, reinstalled from this
  commit, refreshed release assets, published the code-rooted snapshot/tag, and
  verified `misc/verify_release_sync.py` `ALL_OK=True`.
- **How to resume:** read `OPEN_GAPS.md` top entry; run `pytest -q` from
  `development/code`; resync spec with `python3 scripts/spec/resync_complete.py`
  and copy live spec to `design/specs/archive/`; run `scripts/harness_purge_audit.py`.

## 2026-12-30 — Deep computer-use QA pass

- **Goal:** deepen the QA surface beyond route loads; exercise every tab,
  disclosure, search filter, command palette, theme and internal link.
- **Tasks completed:** Playwright deep pass over `/research`, `/runs`, `/library`,
  `/observatory`, `/settings`; 7 Settings tabs, 2 Library tabs, palette and
  search/collapse interactions executed; no defects.
- **Evidence:** `docs/qa/EXHAUSTIVE_COMPUTER_USE_QA_2026-12-30.md`; 0 console,
  page or HTTP errors; palette opens/closes; theme cycles; tabs change content.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** read `AGENTS.md` §d and the 2026-12-30 ledger; retain
  boundaries for destructive runs, live models and external downloads.

## 2026-12-29 — Exhaustive manual QA / computer-use protocol (ADOPTED; pass executed 2026-12-29)

- **Goal:** stop UI/UX, TUI, web, native and CLI defects escaping to live usage
  by making interactive control-by-control QA a release gate.
- **Tasks completed:** added the mandatory contract to `AGENTS.md` §d and the
  repo-specific scope/requirements to `OPEN_GAPS.md`; requires a control-coverage
  ledger at `docs/qa/EXHAUSTIVE_COMPUTER_USE_QA_<YYYY-MM-DD>.md` covering every
  button, link, dropdown, tooltip, pane/drag border, modal/pop-up, toggle, page,
  view, pointer/keyboard event, resize, loading/empty/error state, TUI/CLI/native/
  web surface. Route crawls, screenshots and `--once` snapshots do not count.
- **Status:** pass executed 2026-12-29; ledger at
  `docs/qa/EXHAUSTIVE_COMPUTER_USE_QA_2026-12-29.md` — PASS with boundary register
  (5 web routes, 67/67 links, responsive widths, native launch/resize, CLI/TUI
  snapshots; 0 defects reproduced).
- **Pending:** no code fix required; retain boundary register for destructive live
  actions and native/TUI internals.
- **How to resume:** read `AGENTS.md` §d and the top of `OPEN_GAPS.md`; enumerate
  controls from DOM/accessibility tree + TUI source + CLI help + desktop entries;
  execute and record evidence; update `OPEN_GAPS.md`.

## 2026-12-29 — Icon family rollout + package closeout

- **Goal:** install the final Ìtúpalẹ̀ mark across current-name packaging, docs and architecture paths without implementing the paused rename, then refresh the release.
- **Tasks completed:** added `design/branding/icons/itupale.svg`, updated `scripts/make_icons.py` + `native-gui/window/icons/{32x32,128x128,icon}.png`, added README icon (`docs/user-guide/images/readme-icon.svg`) and `ARCHITECTURE.md` note; marked the rename plan READY PENDING OWNER APPROVAL; live/archive spec copies resynced.
- **Evidence:** targeted tests passed (pre-existing `test_launcher_desktop` and `test_part346_docs` failures remain); package `9.10.118` rebuilt from this docs commit, reinstalled (`BUILD_INFO.json` `dirty:false` and commit matches HEAD), release snapshot/tag/assets refreshed, workspace `misc/verify_release_sync.py` `ALL_OK=True`. System desktop entries use the absolute hicolor icon path so stale user-local icon copies cannot shadow the packaged icon. Current `peerforge-adverge`/desktop names unchanged.
- **In progress:** none.
- **Pending:** none; implementation of the paused rename awaits owner approval.
- **How to resume:** read `docs/OPEN_GAPS.md`; verify installed `/usr/lib/peerforge/BUILD_INFO.json`, then run `python3 ../../../misc/verify_release_sync.py`.
- **Follow-up (2026-12-29):** `peerforge/launcher.py::launch_gui` now passes `WEBKIT_DISABLE_DMABUF_RENDERER=1` to the native window to avoid `EGL_NOT_INITIALIZED`; installed package launched `PeerForge Adverge` native window verified via `wmctrl`; publish pending final install commit.

## 2026-12-28 — Data clean consolidation actions

- **Goal:** consolidate legacy cleanup scripts into the single Data clean surface instead of leaving parallel deletion/maintenance paths.
- **Tasks completed:** added action registry and `/api/.../data-clean/actions/{preview,apply}` routes; added retention, maintenance, prune-unneeded, nuke-db and cleanup actions per product; added missing legacy categories and `.ingestion` exclusion; updated shared panel with Actions tab and confirmation phrase.
- **Evidence:** targeted data-clean tests and UI checks passed; action list/preview smoke tests passed in all products.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** open Data clean → Actions; run `python3 -m pytest -q tests/test_data_clean.py`.

## 2026-12-28 — Data clean Settings section

- **Goal:** give operators a dedicated Settings surface for deleting run data, exports, caches and generated artifacts with confirmation and a 30-day recoverable trash window.
- **Tasks completed:** added shared `adverge/data_clean.py`; exposed `/api/v3/data-clean` routes in `gui/backend/settings_routes.py`; added the Data clean tab/panel (`gui/frontend/data-clean-panel.js`, `data-clean-panel.css`, `settings-page.js`); added boot-time expiry; added `tests/test_data_clean.py`.
- **Evidence:** research targeted suite **103 passed**; user-guide reference/man regenerated; spec complete copies 78/78 and archive byte-identical.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** open Settings → Data clean; run the research targeted suite above.

## 2026-12-28 — Systemd inline-comment env loading repair

- **Goal:** stop systemd `EnvironmentFile` trailing `# comment` text from silently turning boolean flags like `USE_VLLM` off in Python entry points.
- **Tasks completed:** repaired polluted existing env values in `secrets_store.load_env_file` when the parsed product env file carries the clean assignment; added a regression test in `tests/test_secret_hygiene.py`.
- **Evidence:** `python3 -m pytest -q tests/test_secret_hygiene.py` **10 passed, 1 skipped**.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** run the secret hygiene test above; this shared fix is present in all five repos.

## 2026-12-28 — Research shell resize boundaries and task-root alignment

- **Goal:** make the research shell panes adjustable and keep pipeline task output aligned with the console's task root.
- **Tasks completed:** added drag-resizable rail/inspector boundaries and responsive hide/stack behavior in `index.html`/`theme.css`/`shell.js`; added summary padding and wrapping; routed pipeline entry through `tasks_root()`; refreshed spec complete copies and archive.
- **Evidence:** research UI/spec suite **117 passed**; JS syntax checked; complete copies 78/78 identical.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** drag the shell boundaries in `/research`, then run the spec/UI suite above.

## 2026-12-28 — Research GUI visual refinement

- **Goal:** remove the UI slop visible beside the slide-style architecture diagram while preserving every control, handler, theme switch and existing mode.
- **Tasks completed:** updated `gui/frontend/theme.css` and `style.css` to neutral graphite + architectural blue, one hairline border level, 4/8/12/16/24 spacing, sentence-case labels, Inter headings, flat header navigation and readable report bullets/footnotes; updated `research-workbench.js` Mermaid theme to read the same CSS tokens with linear edges; updated `native-gui/native_shell.py` palette and spacing; updated palette assertions and `docs/design_system.md`; refreshed `docs/user-guide/images/readme-console.png`; resynced spec complete copies and archive.
- **Evidence:** research targeted UI/spec/doc suite **329 passed, 2 skipped**; light and dark screenshots captured from the source server; spec complete copies 78/78 identical; archive byte-identical.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** inspect `docs/user-guide/images/readme-console.png` and rerun `python3 -m pytest -q tests/test_part384_spec.py tests/test_part357_design.py tests/test_progress_dock.py tests/test_part358_vitals.py tests/test_type_scale_contract.py tests/test_part398_console_closure.py tests/test_part341_console_density.py tests/test_doc_style.py tests/test_doc_packaging.py tests/test_user_guide_contract.py tests/test_final_output_diagrams.py tests/test_part386_spec.py`.
- **Traps:** the palette is pinned by PART 384 tests and spec prose; `theme.css` and `style.css` must carry the same dark tokens, and light theme tokens stay unchanged. `style.css` appends a visual-refinement layer after the component rules so earlier component contracts remain intact; raw `font-size` declarations are forbidden by the ramp gate.

## 2026-12-28 — Evidence-bound gate receipts, anti-vacuity harness and claim provenance ledger

- **Goal:** harden the existing adversarial/verification gates with evidence-bound receipts and anti-vacuity tests, and add provenance-closed claim records plus receipt-bound retractions without replacing existing modes.
- **Tasks completed:** added shared `adverge/adversarial/evidence.py` and wired `evidence_receipts`/`evidence_bound` into `apply_workflow_gate`; Strategy Lead re-validates receipt logs and holds on tampering; added `tests/test_gate_anti_vacuity.py` (mutant/specificity/positive-ablation plus receipt tamper/immutability); added shared `adverge/pipeline/provenance_ledger.py`, attached `claim_ledger` to strategy acceptance and repair lineages, and recorded rejected-stage retractions with structured reason codes; updated adversarial/literature docs across all five repos.
- **Evidence:** research targeted + doc gates **279 passed, 1 skipped**; coding **132**, job-search **133**, supervisor-prep **133**, study-prep **134** passed (1 skipped each); manifests PASS.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** read the latest `OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_gate_anti_vacuity.py tests/test_provenance_ledger.py` plus the targeted gate suites.
- **Traps:** evidence receipts are additive and legacy synthetic gate receipts without `evidence_receipts` still work; never accept a retraction without a valid receipt or free-form causal narrative; repair retractions are scoped candidate kills, not proof of global impossibility.

## 2026-12-28 — Repository-memory and tracker housekeeping

- **Goal:** keep AGENTS housekeeping current after the strategy-status feature: accurate status headings and curated memory.
- **Tasks completed:** updated stale auto-provisioning/package status headings in `OPEN_GAPS.md` and `HANDOFF.md`; appended the accepted two-lead/verification decision to `adverge/memory/MEMORY_INDEX.yaml`.
- **Evidence:** memory YAML parses; targeted doc/memory/root suites and `scripts/control_plane_manifest.py --check` pass.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** read the latest `OPEN_GAPS.md` entry; run the targeted doc/memory suite and `python3 scripts/control_plane_manifest.py --check`.
- **Traps:** historical dated entries retain their pre-closeout wording; the current top entries and the workspace release gate are authoritative.

## 2026-12-28 — Strategy Lead status in CLI and TUI

- **Goal:** expose the installed two-lead backend without adding writes: CLI and TUI read-only inspection of charter, decision, mailbox, gate/evidence/final state and repair lineage.
- **Tasks completed:** added shared `adverge/pipeline/strategy_status.py` (text/JSON/scrollable panel, task-dir/task-id/state-root resolution, honest unavailable state); wired `research strategy` / `peerforge strategy` and research TUI `--strategy-task-dir`/`--strategy-task-id`; refreshed generated feature reference and man page; updated README, ARCHITECTURE and adversarial docs.
- **Evidence:** targeted TUI/CLI/doc tests **92 passed, 1 skipped**; control-plane manifest PASS.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** read the latest `OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_strategy_status.py tests/test_adverge_tui.py tests/test_part342_cli_surfaces.py tests/test_doc_style.py tests/test_doc_packaging.py tests/test_user_guide_contract.py`.
- **Traps:** the TUI panel is read-only and reports unavailable when no task artifacts exist; `adverge_tui` keeps its no-engine/no-write boundary via the local `adverge_tui/strategy_panel.py`; no publication approval is added by the panel.

## 2026-12-27 — Slide-grammar architecture, system and workflow diagrams

- **Goal:** replace dashboard card grids with an OpenStriker-style explanatory slide grammar while preserving every existing component and AC mode; show two leads, existing gate, stacked math-scoped verification, stage-owned repair and published/withheld outcomes.
- **Tasks completed:** rebuilt `docs/user-guide/images/readme-architecture.svg` (1600×900), `design/architecture/system-architecture.svg` (1600×900) and `docs/user-guide/images/readme-workflow.svg` (1600×820) in all five repos; simplified `docs/diagrams/adversarial-code-review.mmd`; updated README alt text, ARCHITECTURE notes, AGENTS visual contract, OPEN_GAPS/HANDOFF and research spec complete copies. Existing components are listed in full below each slide; no AC mode or component was renamed or removed.
- **Evidence:** SVG XML parses in all five; Chromium renders checked (visual inspection of research, coding, job-search and study; supervisor renders produced); targeted doc/guide/diagram/root tests: research **146 passed, 1 skipped**, siblings coding **31**, job-search **32**, supervisor **32**, study **33** passed (1 skipped each); control-plane manifests PASS.
- **In progress:** none.
- **Pending:** none.
- **How to resume:** read the latest `OPEN_GAPS.md` entry; inspect the three SVGs in a browser and rerun `tests/test_doc_style.py tests/test_doc_packaging.py tests/test_user_guide_contract.py tests/test_part346_docs.py tests/test_final_output_diagrams.py tests/test_part386_spec.py tests/test_part341_console_density.py tests/test_root_surface.py`.
- **Traps:** the slide footer must list the actual preserved components; `design/architecture` stays workspace-only; public README must not reference it; regenerate spec complete copies after ARCHITECTURE edits.

## 2026-12-27 — Executable final verification, referee receipts and repair return for all gate findings

- **Goal:** stack OpenStriker's executable math verification and hostile/blind review onto the existing adversarial pipeline without a parallel route; non-math stays pass-through. Close the repair-return gap for content and verification findings.
- **Tasks completed:** added shared `adverge/pipeline/final_verification.py` (Python dual-mode replay with RLIMIT_AS/timeout/JSON-float guard, Lean build + `#print axioms` allowlist, Hostile Striker + Blind Referee receipt validation, prompt/isolated-input helpers); content evidence now runs inside `apply_workflow_gate` as well as publication approval; deterministic `content_evidence`, `formal_*` and `final_verification` findings route to the owning content stage (`synthesis` in research; `revise` in siblings) through `repair.py`; `strategy_lead` enforces the final-verification receipt; empty/stub file-backed artifacts become blocked gate receipts; diagrams/SVGs/docs/README/AGENTS/trackers updated and propagated to all five repositories.
- **Evidence:** research targeted + doc/spec gates **115 passed, 1 skipped**; siblings coding **109**, job-search **110**, supervisor **110**, study **111** passed (1 skipped each); manifests PASS; SVG XML parses; spec complete copies resynced.
- **In progress:** none.
- **Pending:** commit all five, rebuild/reinstall/publish, run workspace `misc/verify_release_sync.py` to `ALL_OK=True`.
- **How to resume:** read the latest `OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_final_verification.py tests/test_formal_strictness.py tests/test_pipeline_gate_repair.py tests/test_strategy_lead.py tests/test_literature_repair.py`.
- **Traps:** `final_verification` is math-scoped and fails closed when Hostile Striker/Blind Referee receipts are missing; Lean build requires a Lake project and requires `Audit.lean` by default; non-math work never invokes replay/referee code; deterministic security/process/path findings still escalate instead of entering repair.

## 2026-12-27 — Substantive evidence publication gate

- **Goal:** stop publishing empty, stub or no-research artifacts while allowing documented negative results and code/data outputs with concrete evidence.
- **Tasks completed:** added shared `adverge/pipeline/substantive_evidence.py` called inside `strategy_lead.apply_strategy_lead`; holds `SUBSTANTIVE_EVIDENCE_HOLD` on missing/stub/no-evidence content; records metrics and configurable thresholds; updated tests, docs/diagrams/README/AGENTS/trackers; propagated to all five repos.
- **Evidence:** research selected suite **83 passed, 1 skipped**; coding **64**, job **65**, supervisor **65**, study **66** passed (1 skipped each); manifests PASS.
- **In progress:** none.
- **Pending:** commit all five, rebuild/reinstall/publish, run workspace `misc/verify_release_sync.py` to `ALL_OK=True`.
- **How to resume:** read the new `OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_strategy_lead.py tests/test_pipeline_gate_repair.py`.
- **Traps:** gate is static/deterministic (not semantic research judgment); documented negative results with citations and media files pass; config/env opt-outs exist.

## 2026-12-27 — Publication outcome diagrams and no-result guard

- **Goal:** make withheld/killed/unpublished outcomes explicit in the two-lead diagrams and fail closed on PASS receipts without a verified non-empty artifact.
- **Tasks completed:** `adversarial-code-review.mmd` now splits `RELEASE_GATE_PASSED` from `PUBLISHED` with killed-or-withheld branches; both architecture SVGs say `Approves publication or withholds` and `Checks hash · no-result guard`; `strategy_lead._verify_artifact` rejects missing SHA-256 and empty artifacts; new regressions added; docs/trackers updated.
- **Evidence:** selected suite **63 passed, 1 skipped**; all SVG XML parses.
- **In progress:** none.
- **Pending:** commit, rebuild/install/publish all five, run workspace `misc/verify_release_sync.py` to `ALL_OK=True`.
- **How to resume:** read the latest `OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_strategy_lead.py tests/test_pipeline_gate_repair.py tests/test_adversarial_review.py tests/test_doc_style.py tests/test_user_guide_contract.py`.
- **Traps:** no-result guard is missing/empty artifact handling, not semantic research-quality classification; keep `RELEASE_GATE_PASSED` distinct from `PUBLISHED`.

## 2026-12-27 — Strategic Co-Lead charter/mailbox lifecycle and diagram correction

- **Goal:** correct the two-lead diagram and implementation so the Strategic Co-Lead is present through the run via a charter and file mailbox, not only at final approval/blocked.
- **Tasks completed:** added `strategy_charter.json` (stopping conditions before dispatch), `strategy_mailbox.jsonl` lifecycle records (charter, gate_blocked, gate_result, decision), `open_strategy_charter`/`append_mailbox`/`read_mailbox`, pipeline wiring before dispatch in all five repos, diagram/SVG/doc updates, and regression tests asserting charter/mailbox during automatic gate repair.
- **Evidence:** research **258 passed, 1 skipped**; coding **91**, job **92**, supervisor **92**, study **93** passed (1 skipped each).
- **In progress:** none.
- **Pending:** commit all five, rebuild/reinstall/publish, run workspace `misc/verify_release_sync.py` to `ALL_OK=True`.
- **How to resume:** read the latest `OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_strategy_lead.py tests/test_pipeline_gate_repair.py tests/test_formal_strictness.py`.
- **Traps:** charter/mailbox are deterministic bookkeeping, not an interactive human/LLM channel; gate blocks still require artifact-hash verification before promotion.

## 2026-12-27 — Formal strictness, strategy/publication lead, and diagram restyle

- **Goal:** combine OpenStriker's mathematical strictness with our gate without parallel routing (non-math pass-through, math-scoped compounding checks), add the two-lead promotion boundary, and apply the roomy/short-label visual style to architecture diagrams.
- **Tasks completed:** new `adverge/adversarial/formal_strictness.py` integrated inside `workflow.apply_workflow_gate`; new `adverge/pipeline/strategy_lead.py` wired after gate/repair in all five pipelines; shared `review.render_markdown` and exact-byte artifact SHA-256; shared `tests/test_formal_strictness.py`, `tests/test_strategy_lead.py`; docs/AGENTS/README/mermaid updated; restyled `readme-architecture.svg` + `design/architecture/system-architecture.svg` across all five with Strategy lead and Formal strictness cards.
- **Evidence:** research targeted/doc/spec gates **257 passed, 1 skipped**; coding **90**, job **91**, supervisor **91**, study **92** passed (1 skipped each); spec resync 78/78; rendered SVG screenshot checked.
- **In progress:** none.
- **Pending:** commit all five, rebuild/reinstall/publish, run workspace `misc/verify_release_sync.py` to `ALL_OK=True`.
- **How to resume:** read the new `OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_formal_strictness.py tests/test_strategy_lead.py tests/test_pipeline_gate_repair.py tests/test_adversarial_review.py`; rebuild/publish and run the workspace gate.
- **Traps:** formal strictness is static only (no Lean kernel/execution) and must stay pass-through for non-math; strategy lead hashes raw reviewed file bytes (receipt hashes exact file bytes, not stripped text); crossing repos is forbidden in one edit call.

## 2026-12-27 — Sibling pipelines wired to the same gate→owning-stage repair

- **Goal:** extend the automatic gate→owning-stage repair beyond research `run_pipeline` to all four sibling repos using the same controller semantics.
- **Tasks completed:** shared `workflow.py` artifact discovery now includes `final/stage_output.md` (all five repos); coding/job-search/supervisor-prep/study-prep each gained `adverge/pipeline/gate_repair.py` + `stage_owner.py` (owning `revise` stage → `model_revise.revise` / `phases.revise.run_revise_phase`) and `run_pipeline` wiring; new `tests/test_pipeline_gate_repair.py` per sibling; docs/diagrams/README/AGENTS/trackers updated.
- **Evidence:** each sibling new suite 3 passed; sibling targeted suites coding 80, job 81, supervisor 81, study 82 passed (1 skipped each); manifests PASS. Research workflow fallback re-checked in targeted research suite.
- **In progress:** none.
- **Pending:** commit/rebuild/reinstall/publish all five and run workspace release gate.
- **How to resume:** read each sibling `OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_pipeline_gate_repair.py` in each repo; rebuild and verify with `misc/verify_release_sync.py`.

## 2026-12-27 — Automatic gate→stage repair wired into `run_pipeline`

- **Goal:** wire the stage-scoped option-1 repair into the canonical research `run_pipeline` so a blocking adversarial receipt automatically re-enters the owning synthesis stage, rebuilds/re-gates, and restores the best revision without whole-document regeneration.
- **Tasks completed:** shared `route_adversarial_report(default_stage=, stage_map=)` and workflow artifact metadata (`name`/`path`/`sha256`); new `adverge/pipeline/gate_repair.py` + `entry.run_pipeline` call after `apply_workflow_gate`; bounded synthesis re-entry (`ac.run_panel` with prior synthesis + structured tickets), report rebuild, gate re-run, snapshot restore, `repair_lineage.json`/`gate_repair` receipts, config `adversarial_gate.repair.{enabled,max_rounds}`; tests/docs/diagrams/README/AGENTS/spec complete copies; shared modules/tests/docs propagated to all five repos.
- **Evidence:** research targeted + doc/spec gates **247 passed, 1 skipped**; coding/job/supervisor/study targeted suites **77/78/78/79 passed** (1 skipped each); manifests PASS; spec complete copies 78/78 and archive byte-identical. New `tests/test_pipeline_gate_repair.py` proves automatic synthesis re-entry restores `completed`, persistent findings stay `blocked` with initial report restored, non-report artifacts report `gate_repair.status=unavailable`, and disabled repair reports `skipped` with the gate block intact.
- **In progress:** none.
- **Pending:** commit all five repos, rebuild/reinstall/publish, run workspace `misc/verify_release_sync.py` to `ALL_OK=True`.
- **How to resume:** read the new `OPEN_GAPS.md` entry; run `cd development/code && python3 -m pytest -q tests/test_pipeline_gate_repair.py tests/test_literature_repair.py tests/test_adversarial_review.py tests/test_research_ac_panel.py tests/test_doc_style.py tests/test_part386_spec.py`; rebuild/publish per the standard closeout and verify the workspace gate.
- **Traps:** repair only triggers when the reviewed artifact path equals the research `report.md` and the session has a synthesis stage with sections; security/process/deterministic findings and non-synthesis stages stay escalated/blocked; `workflow._write_reports` writes receipts to the resolved run task directory; snapshot restore on `best_revision=0` keeps original report/session files byte-identical.

## 2026-12-27 — Stage-scoped option-1 repair + citation audit reliability

- **Goal:** answer why the benchmark adversarial gate stayed `FAIL` across repair rounds and make repair a rigorous stage-scoped re-entry (option-1) instead of a whole-document rewrite: route findings to owning pipeline stages, re-enter only that stage with canonical upstream + original stage output + structured problems/fixes, preserve untouched stages byte-for-byte, keep one revision lineage, and prevent oscillation.
- **Tasks completed:** added shared `adverge/literature/repair.py` (ticket routing, stage packets/prompts, lineage controller, deterministic reference/quote/integrity renderers); fixed citation audit author matching/exclusions/retries/missing-metadata detection (`metadata.py`, `parsers.py`); hardened adversarial lane JSON handling (`providers.py`, `review.py`); added research synthesis stage re-entry (`retrieval/synthesize.py`, `retrieval/ac.py`); rewrote `scripts/benchmark_quality_stages.py` to use the stage-scoped loop with a tightened contract; propagated shared code/tests/docs across all five repos; updated AGENTS/docs/README/diagrams/spec/OPEN_GAPS/HANDOFF.
- **Evidence:** research and sibling targeted suites green (research 59 passed; coding/job/supervisor/study 57 passed each); stale benchmark data in `/tmp/quality-bench-v1`–`v21`; v21 blocking 9→3→0 with refs 3/5→5/5 CORRECT and integrity 3/6→6/6, 3/3 lanes through round 1; round 2 one lane timed out across all provider routes (`NEEDS_REVIEW`, zero blocking, completed lanes PASS_WITH_NOTES); v20 had 3/3 lanes both rounds with blocking 9→3→1 (numeric-string serialization fixed in v21). Completed root-cause explanation: the old benchmark rewrote the whole report from flattened findings, causing oscillation; the product pipeline had no post-gate repair path; citation author-matching/network/candidate bugs made correct refs look `UNVERIFIED`.
- **In progress:** none.
- **Pending:** rebuild/reinstall/publish all five debs and snapshots for the new commit; run the workspace-level `misc/verify_release_sync.py` gate to `ALL_OK=True`.
- **How to resume:** read the new `docs/OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_literature_citations.py tests/test_literature_repair.py tests/test_literature_datasets.py tests/test_research_ac_panel.py tests/test_adversarial_review.py`; `python3 scripts/benchmark_quality_stages.py --rounds 2`; `python3 scripts/spec/resync_complete.py --check`; `python3 scripts/control_plane_manifest.py --check`; rebuild with `bash scripts/build_deb.sh` (siblings: `python3 development/code/packaging/build_deb.py --skip-deps --output releases/work`) and publish.
- **Traps:** the adversarial contract must not contain negation words (`must not`/`never`/`do not`/`forbidden`) on a line with backticked tokens that the dossier is expected to emit — `contract._markdown_negations` turns each backticked token into a deterministic forbidden pattern; benchmark runs require live provider routes and can take 10–20 min when a route times out; `tests/test_adversarial_review.py` is product-specific (chat vs direct transport); the benchmark prefers the fresh source+gate audit merge for canonical reference rendering and coerces schema-typed numeric strings.

## 2026-12-27 — Correctness-stage fixes + repeatable quality benchmark

- **Goal:** fix the four defects exposed by the quality-stage benchmark in the shared literature/adversarial modules, converge the gated repair loop (all critic lanes completing, blocking findings decreasing), and promote the harness into `scripts/` as a repeatable benchmark.
- **Tasks completed:** parser lookup/classification/format fixes (`adverge/literature/parsers.py`); DOI-vs-title fallback and candidate scoring (`adverge/literature/metadata.py`); truncated-lane retry 2600→16384 (`adverge/adversarial/providers.py`); regression tests; docs (`docs/literature_provenance.md`, `docs/adversarial_code_review.md`, AGENTS.md, README feature tables); research `scripts/benchmark_quality_stages.py`.
- **Evidence:** targeted tests research **45 passed** (literature citations/datasets/routes/adversarial); manifests PASS. Benchmark v8 (`/tmp/quality-bench-v8/`): lanes 3/3 in every pass; real refs CORRECT 1→2→4 of 5, wrong-DOI MAJOR 1→0→0, integrity signals 5→6→6 of 6, adversarial blocking 8→8→6, dataset 42/42 and quotes 42/42 throughout; 92.3 s draft, 131.5 s draft+gates, 714.5 s with two repair cycles.
- **In progress:** none.
- **Pending:** rebuild/reinstall/publish the final evidence commit (system sudo password required); run workspace `python3 misc/verify_release_sync.py` to `ALL_OK=True`.
- **How to resume:** read the new `docs/OPEN_GAPS.md` entry; run `python3 -m pytest -q tests/test_literature_citations.py tests/test_literature_datasets.py tests/test_literature_routes.py tests/test_adversarial_review.py`; run `python3 scripts/benchmark_quality_stages.py --rounds 1`; rebuild with `bash scripts/build_deb.sh` and publish.

## 2026-12-26 — SpecDeck provisioner legacy manifest fix

- **Goal:** make the default-enabled `peerforge-specdeck-provision.service` idempotent when `/opt/specdeck` was installed by the upstream repository installer.
- **Tasks completed:** `install()` now accepts both `peerforge-specdeck-runtime/1` and `specdeck-system-install/1` manifests when the commit matches the pin (same compatibility set as `check()`), keeping an existing install instead of failing with "not empty". Added `test_install_keeps_existing_system_installer_manifest_schema`.
- **Evidence:** `tests/test_specdeck_provision.py` **8 passed**; live `specdeck_provision.py --check --deep` READY; prior provision unit failure (`/opt/specdeck not empty`) reproduced and fixed.
- **Pending:** rebuild/reinstall research deb from the fix commit, re-stage/reupload `v9.10.118` assets, rerun unit + workspace gate.
- **How to resume:** run the SpecDeck test, rebuild `bash scripts/build_deb.sh`, reinstall, confirm `systemctl is-active peerforge-specdeck-provision.service` is active after `systemctl start`, then publish.

## 2026-12-26 — Default-enabled auto-provisioning policy

- **Goal:** make every adopted workflow dependency default-on and automatically provisioned without developer-machine access, user opt-in, or shipped heavy payloads.
- **Tasks completed:** full five-tool pinned provisioning; pin-aware SpecDeck provisioning; heterogeneous reviewer default ON; docs/guide/AGENTS/architecture/diagrams updated. Tests **94 passed, 1 skipped**; manifest PASS.
- **Build evidence:** commit `13c4f5a497`; built `releases/work/peerforge-adverge_9.10.118_amd64.deb` (11M), embedded `BUILD_INFO.json` `13c4f5a dirty:false`; package checks clean.
- **In progress:** none.
- **Pending:** reinstall the built deb (system sudo password required), publish, and run workspace gate.
- **How to resume:** read the top `docs/OPEN_GAPS.md` entry; run the listed tests; rebuild `bash scripts/build_deb.sh`.

## 2026-12-26 — Feature overview table compaction

- **Goal:** make both feature tables fit A4 width with one-line rows while keeping every feature represented.
- **Done:** rewrote both `README.md` and `development/code/README.md` tables with concise names/descriptions/locations; 26/27 rows preserved, 3 columns each, max row 75 chars, table width 77 chars. Docs tests **28 passed**.
- **In progress:** none.
- **Build/install evidence:** commit `81d607b` built/installed clean (`dirty:false`); service active.
- **Pending:** publish final evidence commit and run workspace gate.
- **How to resume:** read `docs/OPEN_GAPS.md` top entry; rerun `python3 -m pytest -q tests/test_doc_packaging.py tests/test_part346_docs.py tests/test_root_surface.py`.

## 2026-12-26 — Nominal-user QA remediation

- **Goal:** close the Research findings from the installed nominal-user QA pass: idle TUI mode refusal, contradictory schedulability readout, model-less Connections page with policy providers, and divergent SpecDeck user/service stores.
- **Tasks completed:** TUI default-mode fallback for idle views; provider-status schedulable count now requires an available agent command and hub facts use it; Connections lists packaged policy models when no saved record exists; service health/status expose active library/report roots; `/usr/bin/specdeck-mcp` forwards MCP through the warm service with direct fallback. Targeted tests **166 passed**. Docs updated (`README`/trackers and `docs/SPEC_DECK_SERVICE.md`).
- **Build/install evidence:** commit `749c33b` built/installed clean (`dirty:false`); `research --once` no longer shows UNKNOWN_MODE; provider status/hub facts report `schedulable=0`; Connections lists policy models; SpecDeck status reports service roots and `/usr/bin/specdeck-mcp` bridges to 30 tools. Final evidence commit is rebuilt/reinstalled and published at closeout.
- **In progress:** none.
- **How to resume:** run the targeted test command in `OPEN_GAPS.md`; rebuild with `bash scripts/build_deb.sh`; verify `research --once`, `/api/v3/providers/status` totals, `/api/v3/connections` models, and `specdeck-mcp` initialize/tools/list.

## 2026-12-26 — Pinned toolchain auto-provision + system requirements docs

- **Goal:** ensure a nominal-user `.deb` install gets pinned Playwright/Chromium, Manim, Lean, Z3 and cvc5 automatically, with a documented manual fallback and clear data-location requirements, without any developer-machine dependency.
- **Tasks completed:** added `scripts/toolchain_provision.py`, `adverge/toolchain.py`, `peerforge-research-tools-provision.service`; wired postinst/prerm/build/Depends; updated README, installation guide, DEPENDENCIES, ARCHITECTURE, AGENTS, diagram, and tests. Mocked/real provisioning verified; targeted tests **78 passed, 1 skipped**.
- **Build/install evidence:** commit `77ef15a` deb built/installed clean (`BUILD_INFO.json` `77ef15a dirty:false`); provision unit enabled and exited 0; shared toolchain manifest ready; final evidence commit is rebuilt/reinstalled and published at closeout.
- **How to resume:** run `python3 -m pytest -q tests/test_toolchain_provision.py tests/test_specdeck_provision.py tests/test_part336_packaging.py tests/test_deb_self_contained.py tests/test_doc_packaging.py tests/test_user_guide_contract.py tests/test_animation_render.py tests/test_proof_adapters.py`; rebuild with `bash scripts/build_deb.sh`.

## 2026-12-26 — Default-enabled AutoSim + Rocq4All auto-provision services (build/install verified; publication verified)

- **Build/install evidence:** commit `296f8b4`; installed `BUILD_INFO.json` `296f8b4 dirty:false`; provision/service units enabled+active and `/health` ready for AutoSim, Rocq4All and SpecDeck; service tests **94 passed, 1 skipped**.

- **Goal:** apply the Ollama-style pattern to the other workflow services so runtimes are downloaded/built automatically instead of requiring operator setup.
- **Tasks completed:** AutoSim `--install --auto`, provision unit and `Requires=` ordering; Rocq4All opam/source auto-provisioner with pinned commits + patch, provision unit, default checker unit and existing-checker adoption; installed all units in the deb; added OS build deps; updated docs/README. Verification: targeted provision/packaging/docs suite **94 passed, 1 skipped**; syntax clean.
- **Pending:** build/reinstall from final commit, publish assets, verify services and workspace gate.
- **How to resume:** `cd development/code && python3 -m pytest -q tests/test_autosim_provision.py tests/test_rocq4all_provision.py tests/test_part336_packaging.py`; rebuild with `bash scripts/build_deb.sh`.

## 2026-12-26 — SpecDeck auto-provisioned runtime + warm loopback service (implemented; release pending)

- **Goal:** keep the research `.deb` small while making optional SpecDeck a
  nominal-user, auto-downloaded, auto-configured and auto-started local service
  consumed by the workflow, like apps that auto-provision Ollama rather than
  bundling it. Manual local install/download/configure/use reference is
  documented first in `docs/SPEC_DECK_SERVICE.md`, then automated by the
  package lifecycle.
- **Tasks completed:** added `config/specdeck_runtime.json` (pinned
  `oxpig/SpecDeck` commit `76a63f3b79c0f32a08b5cafc51bd7a3965582c32`, archive
  SHA-256 `682e2a09b3e19a108da6304a1b685a707abc01fe2ef0d9371c01573086e9a6be`),
  `scripts/specdeck_provision.py` (checksum-verified archive/Node download,
  upstream pinned `uv`/`uv.lock` science setup, read-only `/opt/specdeck`,
  manifest, wrappers, shared skills; `--plan/--check/--install/--replace` with
  local archive options), `adverge/specdeck_service.py` (warm loopback broker
  on 8797 with token-protected `/tools`/`/call`/`/refresh` and shared MCP
  child), `scripts/specdeck_service.py`, and `adverge/specdeck.py` service
  client/fallback. Added package wrappers `/usr/bin/specdeck` and
  `/usr/bin/specdeck-mcp`; units `peerforge-specdeck-provision.service` and
  `peerforge-specdeck.service`; `postinst` enables and starts asynchronously
  (offline-safe) and `prerm` stops/disables; `Depends` gained
  `ca-certificates`, `libxrender1`, `libxext6`, `libgomp1`. Connections card
  shows service readiness/provision guidance. Rewrote
  `docs/SPEC_DECK_SERVICE.md`; updated `AGENTS.md`, `docs/ARCHITECTURE.md`,
  `docs/DEPENDENCIES.md` (including the optional-service review),
  `docs/setup-notes.md`, `docs/AI_USE_AND_LIMITATIONS.md`, both READMEs,
  `docs/diagrams/specdeck-experimental-evidence.mmd` (`flowchart LR`), both
  architecture SVGs, user-guide `index.html`/French/PDF/manifest/reference,
  memory index, `OPEN_GAPS.md` and this file.
- **Review of other optional services:** kept AutoSim's existing warm broker
  and operator-supplied pinned provisioner (Pi is a managed installer with an
  explicit credential); kept job/study/supervisor vLLM auto-provision private
  venv + user units on-demand (GPU/VRAM/shared port); kept Rocq4All warm kernel
  service, vendor Ollama, optional Playwright/Manim/Lean toolchains and
  non-commercial Glance unchanged. Details and rationale are in
  `docs/DEPENDENCIES.md`.
- **Verification:** broad SpecDeck/packaging/docs/architecture/adversarial run
  **140 passed, 1 skipped**; real broker against installed `/opt/specdeck`
  initialized **30 tools** and called `list_reports`; provisioner extracted the
  actual pinned archive, downloaded/extracted Node 22.23.4, ran the real
  science doctor (`ready`/`scientific`/3.12.15), and `--check --deep` accepted
  the existing host payload; SVG XML and spec complete copies **78/78**
  identical; control-plane manifest PASS.
- **Pre-publish build/install evidence:** commit `f692d264`; package build
  **11 MB** with `check_secrets`/`check_docs` clean and no runtime payload;
  installed `BUILD_INFO.json` `{"version":"9.10.118","commit":"f692d26","dirty":false}`;
  `peerforge-specdeck.service` and `peerforge-adverge-research.service` active;
  `/health` ready with 30 tools; `/api/v3/specdeck/status` service ready;
  installed `peerforge specdeck tools|call` use `via=service`; installed
  `/usr/bin/specdeck info` names `/usr/bin/specdeck-mcp`. Provision unit
  condition skipped on the host with an existing manifest.
- **In progress:** none.
- **Pending:** commit this evidence and pre-publish docs; rebuild/reinstall
  final `.deb`; stage/publish code-rooted snapshot, tag and release assets; run
  workspace `misc/verify_release_sync.py` read-only.
- **How to resume:** read `docs/SPEC_DECK_SERVICE.md`; run
  `python3 scripts/specdeck_provision.py --check --deep`, `systemctl status
  peerforge-specdeck-provision.service peerforge-specdeck.service`, `curl
  -s http://127.0.0.1:8797/health`, and targeted pytest (`test_specdeck_*.py`,
  `test_part336_packaging.py`, `test_deb_self_contained.py`,
  `test_connections_routes.py`, `test_doc_packaging.py`,
  `test_user_guide_contract.py`); then `bash scripts/build_deb.sh`,
  `bash scripts/release_deb.sh --no-build`, reinstall, publish release assets
  and run workspace `python3 misc/verify_release_sync.py`.

## 2026-12-26 — SpecDeck optional evidence service + NMR/SpecDeck assessment (historical; superseded)

- **Goal:** evaluate whether the NMR agent paper/workbench is hard-coded to
  Antigravity or reusable, install SpecDeck system-wide harness-agnostically,
  and adopt only the justified workflow/curation/citation/verification pieces
  without breaking package/data-location contracts.
- **Completed:** installed SpecDeck 0.1.0 (`oxpig/SpecDeck` commit
  `76a63f3b79c0f32a08b5cafc51bd7a3965582c32`) under read-only `/opt/specdeck`
  with pinned Node 22.23.4 and Python 3.12.15 science runtime; exposed generic
  `/usr/local/bin/specdeck` and `/usr/local/bin/specdeck-mcp` and shared skills.
  Verified info/doctor/Python import and a 30-tool stdio MCP handshake with
  `list_reports`. Added read-only research discovery (`adverge/specdeck.py`,
  `GET /api/v3/specdeck/status`, Connections card, `peerforge specdeck`,
  `research specdeck`), `docs/SPEC_DECK_SERVICE.md`, Mermaid diagram
  `specdeck-experimental-evidence.mmd`, architecture/data/dependency/AI-use
  docs, both READMEs, root AGENTS, generated guide reference/man/FR/PDF and
  memory entry. Paper finding: NMR verifier/chemistry is local and agent layer
  model-agnostic; evaluated run used Gemini/Antigravity guides, so we adopt the
  verification/evidence-linking/curation principles, not a vendor dependency or
  chemistry bundle. No daemon/package dependency; reports stay in user
  `SpecDeck2` data.
- **Verification:** targeted **184 passed, 1 skipped**; specdeck/connection/UI
  tests 48 passed; guide generators all `--check` PASS; staged/Chromium
  Connections card QA rendered ready state; SVG XML OK; spec complete copies
  78/78 and live/archive identical; manifest PASS after regeneration.
- **In progress:** none.
- **Pending:** commit this evidence in research; rebuild/reinstall `.deb`,
  publish code-rooted snapshot/tag/release assets, run workspace
  `misc/verify_release_sync.py` read-only (`ALL_OK=True`).
- **How to resume:** run `specdeck info` and `specdeck science runtime
  doctor`; `cd development/code && python3 -m pytest -q
  tests/test_specdeck_service.py tests/test_connections_routes.py
  tests/test_doc_packaging.py tests/test_user_guide_contract.py`; then rebuild
  with `bash scripts/build_deb.sh` and `bash scripts/release_deb.sh --no-build`,
  reinstall, publish `scripts/release_assets.sh 9.10.118`, and run
  `python3 ../../../misc/verify_release_sync.py` from the workspace root.

## 2026-12-26 — Documentation, tracker and git-remote closeout (DONE; published)

- **Goal:** make sure every documentation/plan/tracker/architecture/diagram/README/AGENTS.md location and each repository remote captures the nominal-user adversarial gate, packaging/state-root fixes, provider credential fix and PaperVizAgent decision.
- **Tasks completed:** audited and updated both READMEs, `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/DEPENDENCIES.md`, `docs/adversarial_code_review.md`, `docs/adversarial_contract.md`, Mermaid diagram sources, architect/public architecture SVGs and `OPEN_GAPS.md`/`HANDOFF.md`; fixed artifact state-root examples; recorded PaperVizAgent decision (not bundled/integrated; optional external adapter only). Verification: targeted docs/diagram/guide tests, SVG XML parse, manifest PASS, spec resync 78/78 identical. Rebuilt/reinstalled from this docs commit, published code-rooted snapshot/tag/release assets, and ran workspace `misc/verify_release_sync.py` read-only (`ALL_OK=True`).
- **In progress:** none.
- **Pending:** none.
- **How to resume:** read the top `docs/OPEN_GAPS.md` entry; run `cd development/code && python3 -m pytest -q tests/test_adversarial_review.py tests/test_part336_packaging.py tests/test_deb_self_contained.py tests/test_doc_packaging.py tests/test_doc_style.py tests/test_user_guide_contract.py tests/test_part386_spec.py`; run workspace `python3 misc/verify_release_sync.py`.

## 2026-12-26 — Adversarial provider credentials/routing fixed (DONE locally; publication verified)

- **Goal:** make adversarial review reliably invoke the operator's configured provider with the right credentials in a nominal-user install.
- **Tasks completed:** fixed the installed product-state mismatch (`state/peerforge` vs `state/peerforge-adverge-research`) with a stable slug and legacy fallback; replaced the order-destroying provider rank sort with mapping → harness mapping → saved record → active policy → policy priority; added stored-credential env-name lookup, secrets-file/system-file loading, multi-route fallback, loopback JSON-mode handling and `response_format` compatibility retry; added regression tests and doc updates. Verification: targeted **121 passed, 1 skipped**; manifest PASS; spec resync 78/78; installed `9.10.118` route selection picks configured `deepseek`/`deepseek-flash` with key present; installed wrapper end-to-end loopback run sent 3 authenticated requests and exited 0; service active with `/research` HTTP 200.
- **In progress:** none.
- **Published:** final rebuild/reinstall from the docs commit completed; installed `BUILD_INFO.json` commit `5902160`, `dirty:false`; release snapshot/tag/assets published; workspace `misc/verify_release_sync.py` returned `ALL_OK=True`.
- **How to resume:** current status verified; original rebuild command was `bash scripts/build_deb.sh` + `bash scripts/release_deb.sh --no-build`, reinstall, publish `scripts/release_assets.sh 9.10.118`, run workspace `misc/verify_release_sync.py`.

## 2026-12-26 — Residual packaging audit closed (DONE locally; publication verified)

- **Goal:** close the remaining packaging residuals from the historical audit without widening scope.
- **Tasks completed:** added `systemd` to the research `.deb` `Depends` and updated `docs/DEPENDENCIES.md` + public README. Verification: targeted tests **83 passed, 1 skipped**; manifest PASS; spec resync 78/78 identical.
- **In progress:** none.
- **Pending:** final rebuild/reinstall from this commit, release publication, and read-only `misc/verify_release_sync.py` (`ALL_OK=True`).
- **How to resume:** rebuild `bash scripts/build_deb.sh` + `bash scripts/release_deb.sh --no-build`, reinstall, publish `scripts/release_assets.sh 9.10.118`, run workspace `misc/verify_release_sync.py`.

## 2026-12-26 — Nominal-user adversarial gate + historical packaging audit (DONE locally; publication verified)

- **Goal:** make adversarial code review a nominal-user feature shipped and configured by the `.deb`, wired into the workflow, without breaking the settled single-transaction/self-contained packaging or data-location contracts.
- **Tasks completed:** confirmed the settled contract in `DEB_SELF_CONTAINMENT_AUDIT_2026-11-21.md`, live spec PART 336/337 and 2026-12-21 remediation; added provider-backed critic lanes (`providers.py`), automatic completion gate (`workflow.py`), packaged `docs/adversarial_contract.md`, package-owned `research-adversarial`/`pf-research-adversarial`/`research adversarial`, README/ARCHITECTURE/DEPENDENCIES/user-guide/diagram updates, and tests. Verification: **72 passed, 1 skipped**; manifest PASS; spec resync 78/78; built/installed `9.10.118` from `fab19b473c` (`BUILD_INFO` `fab19b4`, `dirty:false`); wrappers/help/deterministic packaged-contract run verified; service active; `/research` HTTP **200**.
- **In progress:** none.
- **Pending:** final rebuild/reinstall from this evidence commit, release publication, and read-only `misc/verify_release_sync.py` (`ALL_OK=True`). Open audit residuals: `systemd` absent from `Depends` despite shipped unit; optional vLLM/self-provisioned tools remain optional by 2026-12-21 contract.
- **How to resume:** rebuild `bash scripts/build_deb.sh` + `bash scripts/release_deb.sh --no-build`, reinstall, publish `scripts/release_assets.sh 9.10.118`, then run workspace `misc/verify_release_sync.py`.

## 2026-12-26 — Documentation/diagram closeout + installed build (DONE locally; publication verified)

- **Goal:** close documentation, README and architecture diagram/diagram-type obligations for the literature-provenance and adversarial-code-review features, then verify the installed package before publishing.
- **Tasks completed:** added `docs/diagrams/adversarial-code-review.mmd` (`flowchart LR`) and linked it from `docs/ARCHITECTURE.md`; added Literature provenance and Adversarial code review panels to `design/architecture/system-architecture.svg` and `docs/user-guide/images/readme-architecture.svg`; updated README alt text/local links; removed workspace-only wording from public adversarial docs; resynced spec complete copies (78/78) and regenerated French guide. Verification: targeted suite **85 passed, 1 skipped**; post-regeneration guide test **7 passed**; manifest PASS; SVG XML OK. Rebuilt/reinstalled `9.10.118`; installed `BUILD_INFO.json` commit `1cfcb19`, `dirty:false`; service active; `/research` HTTP **200**.
- **In progress:** none.
- **Pending:** final rebuild/reinstall from this evidence commit, snapshot/tag/release asset publication, then read-only `misc/verify_release_sync.py` (`ALL_OK=True`).
- **How to resume:** rebuild with `bash scripts/build_deb.sh` and `bash scripts/release_deb.sh --no-build`, reinstall, publish with `scripts/release_assets.sh 9.10.118`, then run `python3 ../../../misc/verify_release_sync.py` from the workspace root.

## 2026-12-26 — Adversarial code review hardening (DONE locally; publication deferred)

- **Goal:** adopt the ASDLC adversarial-code-review pattern as a fail-closed spec/diff gate without hardcoding any vendor SDK/directory, retaining existing critique/reviewer/orchestration/topology machinery.
- **Done:** portable `adverge/adversarial/` (contract extraction + deterministic negation/path/test/size checks, parallel read-only critic lanes, moderator dedupe, provenance separation, harness-neutral `--critic lane=COMMAND`), `scripts/adversarial_review.py`, portable critic skill, docs/README/ARCHITECTURE/AGENTS updates; `tests/test_adversarial_review.py` 10 passed.
- **In progress:** none.
- **Pending:** live harness/model invocation QA if desired; skill installed user-scoped under `~/.agents/skills/critic/SKILL.md`; no system package install/sudo needed.
- **Resume:** read `docs/adversarial_code_review.md`; run `python3 -m pytest -q tests/test_adversarial_review.py`; install skill with `python3 scripts/adversarial_review.py --install-skill`.

### System-wide install and fail-closed hardening follow-up (2026-12-26)

- Installed system-wide CLI/package/skill listed in `docs/adversarial_code_review.md`; shared `~/.agents/skills/critic` symlink and Hermes external skill dir point to the system skill. No autosim daemon adopted: stateless CLI cold start measured **0.059 s** median; model/harness latency dominates.
- Fixed fail-closed edge cases: partial critic lanes return `NEEDS_REVIEW`; critic `FAIL` without violations stays `FAIL`; markdown fallback fixed; literature state-root/upload-cap guards fixed; debs ship both feature docs.
- Verified: adversarial tests **12 passed** in each repo; coding literature integration **4 passed**; system CLI verified from all five repos; manifests PASS; worktrees clean. Resume with `/usr/local/bin/peerforge-adversarial --help` and `python3 -m pytest -q tests/test_adversarial_review.py`.

## 2026-12-26 — Literature provenance implementation (DONE locally; publication deferred)

**Goal.** Adopt the DeepMind/Antigravity scientific-data-curation and
citation-verification pattern into this product without depending on Antigravity:
atomic deterministic stages, strict JSON artifact schemas, verbatim quote/
location provenance, explicit verdicts/warnings, optional provider-backed judge,
and a review surface; update the agent workflow and docs.

**Tasks completed.**
- Added `development/code/adverge/literature/` (`schemas.py`, `parsers.py`,
  `metadata.py`, `citations.py`, `datasets.py`, `store.py`, `cli.py`) with both
  capabilities and strict validators.
- Added `peerforge literature` CLI group, `/api/v3/literature/*` routes (base64
  JSON uploads, bounded 48 MiB bodies, state-root persistence), and Library →
  Docs `Literature provenance` workspace (`gui/frontend/literature-workspace.js`,
  CSS, index mount; no new panel/destination so existing nav/spec counts stay).
- Added `docs/literature_provenance.md`, updated both READMEs, ARCHITECTURE,
  `docs/diagrams/literature-provenance.mmd`, public/architect architecture SVGs,
  user guide narrative (HTML/FR/MD/PDF) and generated reference/man; added
  deb doc copy; added AGENTS.md literature workflow and memory entry.
- Tests: `tests/test_literature_citations.py`,
  `tests/test_literature_datasets.py`, `tests/test_literature_routes.py` (**20
  passed**) plus changed contracts **241 passed, 1 skipped**; full suite ran
  **4128 passed, 5 skipped, 3 failed**. Two failures reproduced only under the
  QA shell's temp `HOME` and pass with the normal home; the remaining failure
  is a pre-existing unrelated assertion mismatch in
  `tests/test_retrieval_binding_routing.py::test_ask_composer_exposes_live_utility_stage_controls`
  (expects old `.map`; `ask-composer.js:668` uses `.filter` from commit
  `3a18350`). Complete copies **78/78**, spec/archive
  byte-identical, manifest PASS, `check_docs` clean.
  Staged console QA drove both workspace tabs
  in Chromium against `production/code` on :18593, plus API text/PDF/offline
  checks; server/tab stopped afterward.

**In progress.** Nothing.

**Pending.** Installed `.deb` rebuild/reinstall, git push and release/tag asset
refresh were not requested for this change; run them when publication is wanted
(after those, run workspace `misc/verify_release_sync.py`).

**How to resume.** Read `docs/literature_provenance.md` and the 2026-12-26
OPEN_GAPS entry. Run `cd development/code && python3 -m pytest -q
tests/test_literature_citations.py tests/test_literature_datasets.py
tests/test_literature_routes.py tests/test_part346_docs.py
tests/test_part341_console_density.py tests/test_user_guide_contract.py`,
`python3 scripts/spec/resync_complete.py --check`, and
`python3 scripts/control_plane_manifest.py --check`. Trap: the literature
workspace lives inside Library → Docs (not a new rail panel); evidence quotes
must be resolved from the index/cell, never copied from model output.

## 2026-12-25 — Closeout (installed QA + release sync)

**Goal.** Finish the deep QA session with installed build verification and
workspace release closeout.

**Tasks completed.** Installed `.deb` rebuilt/reinstalled and verified
(`BUILD_INFO.json` matches HEAD, service active, isolated onboarding creates
7 declared/available agents, Task Tree roles render, native/TUI/CLI work);
`scripts/release_deb.sh` writes full commit metadata; guide editions and
complete spec copies remain synced. Final code-rooted snapshot, tag and release
assets are published with post-push read-only verification.

**Pending.** None. **How to resume.** Run workspace
`misc/verify_release_sync.py` (expects `ALL_OK=True`) and read
`docs/qa/360_MANUAL_QA_2026-12-25_DEEP.md`.

## 2026-12-25 — Deep 360 manual QA round 2 (DONE locally; push/release pending)

**Goal.** Run a second, interactive 360-degree pass over all research UI/UX
surfaces from a clean staged copy to catch edge cases after AC-mode and UI/UX
additions.

**Tasks completed.**
- Wrote `docs/qa/360_MANUAL_QA_2026-12-25_DEEP.md`; updated `docs/OPEN_GAPS.md`.
- Fixed duplicate stage-matrix row and default-surface visibility; `Plan agents`
  deep link mode + shell query preservation; provider route picker policy
  records; staged `checkout_root`/agents-registry resolution + template lookup;
  `check_mode_contract.py` expected ids.
- Verified staged clean onboarding: 0 declared agents → `Create agents.yaml`
  → 7 declared/7 available, Agent Plan roster schedulable, provider routes
  declared; Runs Live Swarm Map/Swarm Activity empty + seeded panels; 8-mode
  composer; native Tauri window; TUI fixtures/PTY; launcher/CLI/doctor.
- Targeted tests **185 passed**; complete copies 78/78; live/archive spec
  byte-identical; guide contract/man/FR/PDF regenerated and checks clean.

**In progress.** Nothing.

**Pending.** None for this pass. Installed rebuild/reinstall, push, release/tag
and workspace closeout remain deferred until explicit confirmation.

**How to resume.** Read `docs/qa/360_MANUAL_QA_2026-12-25_DEEP.md`; run
`cd development/code && python3 -m pytest -q tests/test_ui_minimal_default.py
tests/test_provider_harness_routes.py tests/test_repo_paths.py
tests/test_part341_console_density.py tests/test_part401_stage_modes.py`,
`python3 scripts/check_mode_contract.py`, and
`python3 scripts/spec/resync_complete.py --check`.

---
## 2026-12-25 — 360-degree manual QA and working-record/spec housekeeping (DONE locally; push/release pending)

**Goal.** Run the owner-requested 360-degree QA and computer-use pass across
web GUI, native GUI, TUI, CLI, edge cases and docs; fold completed working
records into the live specification and hide them in `design/specs/archive/`
without creating a new specification in repos that forbid it.

**Tasks completed.**
- Wrote `docs/qa/360_MANUAL_QA_2026-12-25.md` and updated `docs/OPEN_GAPS.md`.
- Ran staged copy QA (`stage_production.py --check`: 700 files), full suite
  **4109 passed, 5 skipped**, console sweep **30 pass / 0 fail**, guide and
  console breakpoints, guide contract/man/PDF checks, web route crawl at
  375/768/1440, native Tauri window launch (`PeerForge Adverge`, 1440×900),
  TUI `--once --fixture tasktree` + PTY interactive `/help`, CLI help/version/
  doctor/once/no-TTY, and a TaskBoard five-table permission/rollup smoke.
- Fixed `peerforge/launcher.py` version fallback to
  `adverge/retrieval/version.py` (staged/source `--version` now `9.10.118`);
  added a regression test in `tests/test_launcher_desktop.py`.
- Folded the 10 implemented adoption/decision/design records into live
  **PART 497** (`INV-6862..6871`, `CHK-1860..1869`; next free 498/6872/1870),
  archived them under `design/specs/archive/`, synced the byte-identical
  archive, updated `spec_gate.json`/`test_part495_launcher_spec.py`/
  `tests/spec/test_registry_cursor.py`, and added the AGENTS working-record
  lifecycle rule. `brand-renaming.md` remains visible.

**In progress.** Nothing.

**Pending.** None for this QA/housekeeping pass. Publication, rebuild/reinstall
and release/tag updates remain intentionally deferred until explicit owner
confirmation.

**How to resume.**
```
cd development/code
python3 -m pytest -q
python3 scripts/spec/resync_complete.py --check
cmp ../design/specs/adverge_research_creation_plan_v9.10-spec.md     ../design/specs/archive/adverge_research_creation_plan_v9.10-spec.md
python3 scripts/qa_console_breakpoints.py --base-url http://127.0.0.1:18593
```
Read `docs/qa/360_MANUAL_QA_2026-12-25.md` and the 2026-12-25 OPEN_GAPS
entry. Trap: the staged tree intentionally omits `native-gui`; the built Tauri
binary lives in `native-gui/window/target/release/peerforge-window`. Spec
archive copies must stay byte-identical; do not add a spec to the three
no-spec sibling repos.

---
**Inspector closable + subtle state and step indicators — DONE (2026-12-24):**
the right pane is now contextual and closable. `Shell.prototype.renderInspector`
renders a close control (✕) that clears the pane to one muted line ("Inspector
closed — choose a surface to reopen it"); `closeInspector()` sets
`data-inspector="closed"` on the document element so the theme grid returns
`.pf-inspector`'s 320 px column to `.pf-main`, and `openInspector()` removes it.
A selection (`select()` / drill-down `open()`) reopens the pane with the new
surface's facts; a refresh-loop re-select of the same panel keeps it closed.
The boxed uppercase `.pf-state` badge became a subtle tinted word (`data-state`
tones: ok/ready green, degraded/warning/loading amber, error/failed/halted/
unavailable/unreadable red, idle muted), dropping the border and
`text-transform`; the 45 % title reserve shrank to 30 % and the ask-status and
research-body overrides no longer need to undo the uppercase/border grammar.
The hub "NEXT …" kicker is gone from both renderers; the current step chip
pulses via `.pf-step-current::before` reusing `pf-activity-pulse`, with a
`prefers-reduced-motion` off-switch. Four i18n keys added per locale
(`inspector.title`, `inspector.close`, `inspector.select_hint`) → 606 per locale. Fixture limits held: the inspector
harness still sees Status/Health/Links groups and exactly 11 rows (12/12), the
workbench strip keeps its CTA and step chips (14/14). Full suite **4059
passed, 5 skipped**; spec complete copies resynced, archive byte-identical.

**Rail labels and hints in plain language — DONE (2026-12-23):**
renamed 23 subsystem-codename panel labels and aligned 5 hints in
`gui/frontend/rail-tiers.js` plus the matching `rail.surface.*` and two
`panels.*.title` values in both locales (`gui/frontend/i18n.js`), and synced
`docs/PANEL_REGISTER.md`. Ids, routes, tier membership and `data-panel`/
`data-role` attributes are untouched; i18n stays 603 keys per locale. Attempted
and reverted: demoting `afee/jev/phc/odx/mi` into `ADVANCED.observatory`, which
trips the spec-fenced PART 348 harness (its DOM shim has no `classList`); see
OPEN_GAPS for the follow-up. Affected suites **251 passed, 1 skipped**; node
harness 14/14; spec complete copies resynced and archive byte-identical.

**Ask composer default surface trimmed to essentials — DONE (2026-12-23):**
the research destination no longer opens with the run controls. Mode, utility
routing, effort, the plan-agents link, the provider route and the mode note
now sit inside one closed-by-default `Advanced — mode, effort and agents`
disclosure; the default rows are the task box and `Ask and run` / `Stop` /
`Inject`. Nothing was deleted — every id, name and `data-role` the composer and
saved payload read is intact. New `tests/test_ui_minimal_default.py` (5) pins
it; affected suites **148 passed**; guide editions regenerated; spec complete
copies resynced and archive byte-identical. This is the first slice of the
minimal-surface pass the owner asked for; remaining scope (other destinations,
jargon labels, native GUI, TUI, CLI, and the four siblings) is recorded at the
top of OPEN_GAPS.

**TUI queue depth from live run leases — DONE (2026-12-23):**
closed the "no research queue-depth API route" boundary. New `GET
/api/v3/research/queue` (`h_research_queue`) counts live `research.lock` leases
via `adverge.storage.leases`, naming live `{task_id, state, pid}` rows and
reporting a named `reason` rather than zero when the tasks root is unreadable.
Wired into TUI `CORE_READS` + policy allowlist + strip (`queue:<n>`,
`queue:unknown` when measured without a number, old fallback only when no route
answered); fixtures and `docs/ARCHITECTURE.md` route count (134) updated.
Tests: `tests/test_research_queue_route.py` + TUI suites + docs test → **72
passed**. Not touched: per-agent cancel (no route), terminal media/trash/provider
curated controls, 1 h soak. Remaining open items in this repo are the
evaluation/benchmark gaps and partial provider attestation recorded under
OPEN_GAPS §13.3 and the 2026-12-20 TUI boundaries.

**Parallel paths topology (complete + mesh branch/reconciliation) — DONE (2026-12-22):**
added `parallel_paths` to shared `adverge/swarm/topology.py` (every present
member duplicated with current state into branch A `complete` and branch B
`mesh`; branches do not cross-critique; original member reconciles its own
draft once from both branches' objections and revised outputs; no cross-agent
merge engine). `docs/SWARM_TOPOLOGIES.md` contrasts it with `federated`
(integrated superset) and documents config; `ARCHITECTURE.md` and the flowchart
include it. `tests/test_swarm_topology_modes.py` → **22 passed** (including an
engine run with four duplicated members in each branch, independent branch
critiques, two branch revisions per member, and same-member reconciliation).

**Federated topology and abstraction hierarchy — DONE (2026-12-22):** added
`federated` (complete across sub-groups + mesh inside sub-groups) to the shared
`adverge/swarm/topology.py` (all five repos byte-identical) with deterministic
subgroup partition (`subgroups` / `subgroup_size` / `subgroup_count`, default
balanced ~ceil(sqrt(n))); `critique_pairs` / `visible_peers` / `critics_for` /
`topology_graph` support it; `docs/SWARM_TOPOLOGIES.md` documents the
orchestration → topology → interaction-protocol hierarchy and AC-mode
dependency table; new Mermaid `flowchart` diagram
`docs/diagrams/swarm-topology-protocol-orchestration.mmd` linked from
`docs/ARCHITECTURE.md`. `swarm_convergence` keeps its full pipeline, stays
selectable in the UI/UX mode selector, default topology remains `mesh`;
`federated` is opt-in per run/phase. `tests/test_swarm_topology_modes.py`:
**21 passed** (including federated unit contract, engine run with
`topology.resolved.graph.subgroups`, and cross-subgroup critique prompts).

**Swarm topologies, parallel phases and shared stream — DONE (2026-12-22):**
added `adverge/swarm/topology.py` (complete/mesh/ring/star/debate, schedules,
local concurrency policy) and `adverge/swarm/stream.py`; wired the engine to
run remote-provider phases in parallel (armed budgets and local GPU leases
serialize), scope critique/revision visibility and objections by topology,
append debate protocol text, persist `tasks/<id>/swarm_stream.json`, and record
topology graph + stream summary in the result; `swarm_convergence` keeps its
full pipeline and now has `mesh` as its default topology value (`complete` is
still available), `swarm_phased` honours topology for peer-note visibility, and
`swarm_verifier` records `selection_shape: "star_hub_selection"` with
`topology.applied: false` (no duplicate canonical mode ids). Parallel
mesh/ring/star runs release each member's revision when its required critics
finish (per-member streaming; `streaming: false` keeps the phase barrier and
disables the stream). Tests **219 passed** across topology, phased, verifier,
budget, integrity, verify-receipt and mode-contract suites; control-plane
manifest resealed. No topology benchmark claimed.

**Guide and Connections accessibility — DONE (2026-12-21):** added a skip link
and focusable main landmark to `gui/frontend/connections.html` (using shared
`.pf-skip-link`) and to `docs/user-guide/index.html`, its generated reference
template and regenerated `index.fr.html`/`reference.html`. Added
`tests/test_ui_skip_links.py`. Targeted tests **14 passed**;
`user_guide_contract.py --check` clean.

**Workbench tab semantics — DONE (2026-12-21):** Findings/Activity/Gaps is now a
WAI-ARIA tablist with `role="tab"` buttons, roving tabindex, linked
`tabpanel`, and Arrow/Home/End navigation. The v9.10 live spec's complete copy
of `gui/frontend/research-workbench.js` was resynced and the archive verified
byte-identical. Suites: **173 passed**.

**Agent-plan icon button accessible names — DONE (2026-12-21):** up/down/remove
glyph buttons now expose descriptive `aria-label`s. `test_agent_plan.py` → 15
passed.

**Doc-style tab keyboard semantics — DONE (2026-12-21):** `pf-doc-style.js`
style/format tabs now use roving tabindex and Arrow/Home/End navigation;
`aria-pressed` removed from `role="tab"` buttons. Tests: 30 passed, 1 skipped.

**Settings tablist keyboard semantics — DONE (2026-12-21):** Settings section tabs
now use roving `tabindex` and Arrow/Home/End focus movement; the live/archive
spec copy of `gui/frontend/settings-page.js` was resynced. Spec/UI tests:
**95 passed**.

**UI/UX evidence-first review — DONE low-risk (2026-12-21):** per-screen scope
recorded in `docs/ui-ux-patterns.md`; confirmed existing skip link, focus-visible
rings, reduced-motion guards and swarm-map shape+text+list fallback. No UI code
changed. Deferred: sample banner, optional tool bundling; rootless dpkg matrix
added below; true clean-VM CI is disabled by repository policy.

**Install-matrix verification — DONE rootless (2026-12-21):** made research
maintainer scripts `DPKG_ROOT`-safe and added `scripts/qa/test_install_rootless.sh`
(real `dpkg --root` install + purge in a user namespace). **PASS**: package
configured, rooted secrets mode `0640`, rooted state config/autosim dirs,
host secrets untouched, rooted state removed on purge. True clean-VM CI remains
unavailable because repository CI is intentionally disabled.

## Post-push verification (MANDATORY)

After every push to GitHub, verify the remote before declaring the session done and record the evidence in `HANDOFF.md`/`OPEN_GAPS.md`:

- Remote `main` is one clean root commit (`parents` is empty) whose tree SHA equals local `git rev-parse HEAD:development/code`.
- The full remote file tree is code-rooted and exposes no workspace-only or excluded paths: `ci/`, `design/`, `development/`, `production/`, `releases/`, top-level `local/`, `AGENTS.md`, `agents.yaml`, `agents.example.yaml`, root `.gitignore`, `.pre-commit-hooks.yaml`, `GEMINI.md`, `ARCHITECT_NOTES`, `MagicMock`, `node_modules`, `.claude/`, `.hermes/`. Nested application-project `.gitignore` files under `client/`/`server/` are code files, not workspace ignores.
- Exactly one release tag exists and its ref points to remote `main`; exactly one release exists, is non-draft, and has its expected assets.
- Remote `README.md` contains `## Feature Overview (Birds-Eye View)` with the concise 3-4 column app-level table; remote docs include `docs/ARCHITECTURE.md`, `docs/UPLOAD_GUIDE.md` and `docs/setup-notes.md`.
- Local `main` is clean (`git status --porcelain` empty).

Single-repo verification recipe (set `slug` to this repo's `<owner>/<repo>` slug):

```bash
slug=<owner>/<repo>
local_tree=$(git rev-parse HEAD:development/code)
main_sha=$(gh api "repos/$slug/commits/main" --jq .sha)
remote_tree=$(gh api "repos/$slug/commits/main" --jq .commit.tree.sha)
parents=$(gh api "repos/$slug/commits/main" --jq '.parents|length')
test "$local_tree" = "$remote_tree" && test "$parents" = 0
tag=$(gh api "repos/$slug/tags" --jq '.[0].name')
test "$(gh api "repos/$slug/git/ref/tags/$tag" --jq .object.sha)" = "$main_sha"
test "$(gh api "repos/$slug/tags" --jq 'length')" = 1
test "$(gh api "repos/$slug/releases" --jq 'length')" = 1
gh api "repos/$slug/releases/tags/$tag" --jq '.draft == false and (.assets|length > 0)' | grep -q true
files=$(gh api "repos/$slug/git/trees/$main_sha?recursive=1" --jq '.tree[]|select(.type=="blob")|.path')
! printf '%s\n' "$files" | grep -qE '^(ci/|design/|development/|production/|releases/|local/|AGENTS\.md$|agents\.yaml$|agents\.example\.yaml$|\.gitignore$|\.pre-commit-hooks\.yaml$|GEMINI\.md$)|ARCHITECT_NOTES|MagicMock|node_modules|(^|/)\.claude/|(^|/)\.hermes/'
gh api -H 'Accept: application/vnd.github.raw' "repos/$slug/contents/README.md" | grep -q '^## Feature Overview (Birds-Eye View)$'
for doc in ARCHITECTURE UPLOAD_GUIDE setup-notes; do gh api "repos/$slug/contents/docs/$doc.md" >/dev/null; done
test -z "$(git status --porcelain)"
```

**Latest (2026-12-15, final installed-deb verification + housekeeping).** Installed package verified at 9.10.118; Chromium UI route/responsive checks, installed docs scan, full test suites and research spec/doc gates are green; supervisor-prep 0.1.84 fix installed and service active; no open verification gaps. Resume by reading development/code/docs/OPEN_GAPS.md and this file, then run the full suite before new changes.

**Historical (2026-12-15, feature overview tables — SUPERSEDED by 2026-12-17 concise 3-4 column tables).** Earlier README feature tables were replaced by the 2026-12-17 concise 3-4 column app-level `Feature Overview (Birds-Eye View)` in public READMEs and concise architect feature sections in workspace READMEs; no active document uses the retired table format. Verify with: `grep -n '^## Feature Overview (Birds-Eye View)$' README.md development/code/README.md` from each repo root.
**Latest (2026-12-15, installed-package manual QA round 2).**
Installed 9.10.117 / 9.10.94 / 0.2.85 / 0.1.81 / 1.5.102 and drove all installed UIs through Chromium + CLI/docs smoke. Fixed supervisor run-label/postinst env-name, Study Prep Guide :5173, and Job Search Guide ./start.sh; rebuilt/released job-search 0.2.86, supervisor-prep 0.1.82, study-prep 1.5.103; research npm package @damilarelana/peerforge-adverge-research@9.10.117 published to GitHub Packages.

# Handoff - research
**Dependency packaging remediation — DONE locally (2026-12-21):** moved
`python3-yaml` to hard `Depends`; updated README/DEPENDENCIES to the
single-transaction `apt install ./<deb>` contract; removed manual pip setup as
part of the package installation contract. Built
`releases/work/peerforge-adverge_9.10.118_amd64.deb` (9.9M, new `Depends`);
targeted tests **22 passed**. Not published; resume by checking OPEN_GAPS.

**Dependency install hardening (2026-12-21):** `install.sh` uses APT with an
explicit dpkg fallback; maintainer scripts are regression-tested clean.
Targeted packaging tests passed (combined research/coding run **40 passed,
3 skipped**). Not published.

**Planning (2026-12-21, brand renaming — v9.10 → v10.0; research **Ìtúpalẹ̀** and coding **Ṣètò** updated 2026-12-29) — PAUSED BY OWNER; NOT IMPLEMENTED:**
Owner paused implementation until the new Yoruba names become intuitive during development
(2026-12-21T18:12:56Z); **not abandoned**; do not implement until explicitly resumed.

**Brand update (2026-12-29):** research display brand changed to **Ìtúpalẹ̀** / `itupale`
(`ìtúpalẹ̀` = analysis/interpretation; single word), superseding **Àjọṣe-Ìmọ̀** / `ajose-imo`;
coding display brand changed to **Ṣètò** / `seto` (`ṣètò` = arrange/organize; related noun
`ìṣètò`, as in `ìṣètò kọ̀mpúta` = computer programming), superseding **Àjọṣe-Ẹ̀rọ** /
`ajose-ero`. Plan `design/specs/brand-renaming.md`, `docs/OPEN_GAPS.md`, live tracker
`misc/archives/brand-renaming/brand-renaming-v5.md`, sibling brand plans/docs, and archived guide
`misc/archives/brand-renaming/brand-renaming-v5.md` (+ `versions/brand-renaming-v5.md`; v4/v3
kept as history) updated; no code or identifiers renamed; status remains PAUSED.

**Live master tracker:** `misc/archives/brand-renaming/brand-renaming-v5.md` (aggregate status, final mapping, D1–D9, open items; planning only).

**Icon rollout / approval readiness (2026-12-29):** final icon mark installed under current-name paths (`design/branding/icons/itupale.svg`; `scripts/make_icons.py` + `native-gui/window/icons/{32x32,128x128,icon}.png`; README/ARCHITECTURE icon notes); no identifiers renamed; plan READY PENDING OWNER APPROVAL; sole remaining gate is owner approval to proceed.

**Timestamped rationale / legal-safety record (2026-12-21T01:54:24Z / 02:54:24+01:00 WAT; research and coding updates 2026-12-29):** research brand **Ìtúpalẹ̀** chosen 2026-12-29 (`ìtúpalẹ̀` analysis/interpretation; 2026-12-29 sweep: 0 GitHub repos, no npm/PyPI, `itupale.com` free, no product brand surfaced), superseding the 2026-12-21 compound `Àjọṣe-Ìmọ̀` (`àjọṣe` cooperation/teamwork + `ìmọ̀` knowledge; retired v1 study-prep token). Coding brand **Ṣètò**/`seto` chosen 2026-12-29 (`ṣètò` = arrange / organize; related noun `ìṣètò`, as in `ìṣètò kọ̀mpúta` = computer programming), superseding `Àjọṣe-Ẹ̀rọ`/`ajose-ero`; owner declined coined derivatives (`Akọdùẹ̀rọ`/`akoduero`) and accepted the ISETO Corporation conflict/deferred confrontation (Japanese IT/systems-development company, `iseto.co.jp`; ASCII `seto` npm/PyPI/GitHub/App Store collisions). `Ìwádìí`/`iwadii` rejected (Iwadii App, Preston Associates Nigeria) and `Àwárí`/`Ìjìnlẹ̀`/`Ìbéèrè` rejected (Nigerian/adjacent tech brands). Planning record only, **not legal advice or trademark clearance**; no registrability/common-law/company-registry/app-store/trademark search performed; Yoruba etymology is not trademark priority; legal clearance before public/commercial launch.

1. **Goal.** Finalize whether `peerforge-adverge-research` can become **Ìtúpalẹ̀**
   (`itupale`) as the v9.10 → v10.0 breaking brand change, with evidence and zero regression.
2. **Tasks completed.** Wrote `design/specs/brand-renaming.md` (mapping/codepoints, measured
   inventory, contract classes, compatibility strategy, full v9.10→v10.0 spec transition,
   collision audit, edge-case/QA matrix, rollback); added the OPEN entry to `docs/OPEN_GAPS.md`.
   Revised 2026-12-21 (final brand set): recorded the brand/identifier split (accent brand,
   ASCII terminal identifier), replaced Ìwádìí/iwadii with **Àjọṣe-Ìmọ̀**/`ajose-imo`
   (collaborative knowledge; `àjọṣe` = cooperation/teamwork, `ìmọ̀` = knowledge; no compound
   brand surfaced; retired-v1 `Ìmọ̀` token allowlist required; `Àjọṣe-Ìtúpalẹ̀` alternate),
   refreshed collision evidence, and decided D1–D9 in §11. Revised 2026-12-29: research brand
   changed to **Ìtúpalẹ̀**/`itupale` (analysis/interpretation; single word; no retired-token
   allowlist; 2026-12-29 collision sweep clean), superseding `Àjọṣe-Ìmọ̀`/`ajose-imo`; updated
   `design/specs/brand-renaming.md` (mapping, rationale, collision audit, QA, D1/D3/D4/D6),
   `docs/OPEN_GAPS.md`, `misc/archives/brand-renaming/brand-renaming-v5.md`, and archived
   `misc/archives/brand-renaming/brand-renaming-v4.md` (+ `versions/brand-renaming-v4.md`;
   v3 untouched as history). Revised 2026-12-29: coding brand changed to **Ṣètò**/`seto`
   (`ṣètò` = arrange/organize; related noun `ìṣètò`, as in `ìṣètò kọ̀mpúta` = computer
   programming), superseding `Àjọṣe-Ẹ̀rọ`/`ajose-ero`; owner declined coined derivatives
   (`Akọdùẹ̀rọ`/`akoduero`) and accepted the ISETO Corporation conflict/deferred
   confrontation; updated coding plan, all sibling brand plans/docs, tracker, and archived
   `brand-renaming-v5.md` (+ `versions/brand-renaming-v5.md`; v4/v3 untouched as history).
   No code, package, service, test, guide, diagram, or spec file renamed.
3. **Tasks in progress.** None implemented; D1–D9 are decided in the plan (§11); awaiting
   explicit implementation go-ahead.
4. **Tasks pending.** After explicit implementation go-ahead: namespace freeze (D1); compatibility layer (env/state
   fallback, `itupale` CLI and `itupale` module alias keeping `peerforge`/old aliases, transitional deb/unit);
   UI/TUI/CLI/docs/guide/French-guide/diagram renames; new `itupale_v10.0-spec.md` +
   byte-identical archive + spec_gate/tools/`test_part*_spec.py`/registry/complete-copy updates
   (D4); version `10.0.0` (D5); resolve npm publish conflict; tests/edge cases; build/install;
   workspace lockstep (`misc/verify_release_sync.py`, sibling paths, `AGENTS.md`).
5. **How to resume.** Read `design/specs/brand-renaming.md` and the brand section of
   `docs/OPEN_GAPS.md`. Live spec:
   `design/specs/adverge_research_creation_plan_v9.10-spec.md` + byte-identical archive; spec
   tools `scripts/spec/resync_complete.py`, `tools/spec/*`; `spec_gate.json`
   `expected_max_part: 493` vs measured PART 496. Decisions D1–D9 are recorded; do not start
   implementation without explicit go-ahead.
   Verification baseline: `cd development/code && python3 -m pytest -q
   tests/test_part386_spec.py tests/spec/test_registry_cursor.py tests/test_root_surface.py
   tests/test_user_guide_contract.py tests/test_doc_packaging.py` and
   `python3 scripts/control_plane_manifest.py --check`.


**Manual TUI QA gap fixed (2026-12-21):** Unknown normalized Alt/Ctrl key names are no longer treated as pasted text; `_looks_like_paste` now excludes `ALT_`/`CTRL_` names; regression test added and research TUI tests pass (67).

**Ante-inspired TUI primitives and operator comfort (2026-12-20):** Added stdlib `adverge_tui/primitives.py` and `session.py`, integrated readline/multiline/paste composer, numbered approvals/permission modes + redacted preview/reject feedback, TUI session journal resume/fork/rewind/rollover, `/context` compaction/trim facts, transcript/fullscreen/OSC52/attention/debounced render/bounded subprocess helpers; spec PART 496 appended and archive/complete copies synced; tests 66 passed. Dormant status-line/compression/version helpers were removed to avoid optional dead code. Packages rebuilt and installed from this clean HEAD; `BUILD_INFO` matches; final publication will push this clean HEAD and verify remote tree/tags/assets/RELEASE metadata read-only.

**TUI-first launcher closeout (2026-12-20):** Canonical `research`/`pf-research` launcher and clear `Research (GUI)`/`Research (TUI)` desktop entries installed; TTY default launch, flags, `--doctor`, and spec PART 495 verified. Installed build `9.10.118` at `4965f08`; launcher/guide/spec tests passed. Final publication will push this clean HEAD and verify remote tree/tags/assets read-only.

**TUI-first launcher and desktop icons (2026-12-20):** Implemented PART 495 (`research` / `pf-research`, TTY TUI default, loopback autostart/reuse, explicit GUI/web/serve/service/no-start/doctor/once modes, `Research (GUI)`/`Research (TUI)` desktop entries and packaging). Targeted launcher/spec/guide tests **123 passed**. No build/install/commit in this slice.

## 2026-12-20 — Additive TUI terminal client (goal / done / in progress / pending / resume)

1. **Goal.** Ship the reviewed additive terminal client (`adverge_tui`) as a fourth client of the existing local `/api/v3` service, preserving web/native/CLI/engine/route behavior: Research composer + plan preview + confirmed approve/steer/run-mode/stop/apply, Runs with canonical round/chain/phased lanes, Library/report/assets/final-output/evidence views, Observatory/Settings/Providers/Workspace views, SSE `/api/v3/events` + polling fallback, omp-style layout/status/activity/thinking/next-step/bottom-strip, terminal edge handling, route allowlist + loopback + secret security, deterministic `--once --fixture` snapshots and tests.
2. **Tasks completed.** Implemented `development/code/adverge_tui/` (`__main__.py`, `policy.py`, `client/{http,sse,runtime}.py`, `state/model.py`, `widgets/render.py`, `views/screens.py`, `app.py`, `fixtures.py`, `snapshot.py`), `peerforge tui` subcommand, packaging/staging copy lists (`scripts/build_deb.sh`, `scripts/stage_production.py`), README feature rows (workspace + public), `docs/ARCHITECTURE.md`, generated user-guide reference/man/PDF/French guide, `tests/test_adverge_tui.py` (35 deterministic tests) and `tests/test_adverge_tui_matrix.py` (18 feature-matrix tests covering all destinations, empty/error states, overlays, palette, inspector, composer/plan/approval/ask outcomes, steer/stop/run-mode/apply, Settings provider/workspace/route/model-list flows, hidden key/redaction, export/final-save/LaTeX/advisory review, mode-registry refusal, live attach-run, SSE stale/reconnect, line/event rings, monitor cadence/frame publish, resize/terminal restore, Unicode, CLI errors, safe live ephemeral-router reads/preview). Fixed confirmed bugs from the matrix: live attach-run POST status, SSE stale heartbeat clock, monitor read cadence + SSE frame publish without per-frame polls, composer suggestion/plan invalidation+Enter approval flow, palette string digit keys, base-view Esc clean exit, focus/inspector scrolling for long panes, steering receipt `_text` bug, error detail preservation (LaTeX compiler blocker), mode registry unavailable state, and missing Settings/Library/export write controls. Updated `tests/test_part346_docs.py` (TUI surface + pre-router `/api/v3/events`) and `tests/test_packaging_payload.py` (add `adverge_tui` runtime tree). Verification evidence: targeted command in `OPEN_GAPS.md` → **102 passed**; TUI suites **53 passed**; live ephemeral-server `--once` + plan-preview smoke rc 0; CLI fixture smoke rc 0; guide contract/man/PDF/French checks pass after regeneration.
3. **Tasks in progress.** None in code/docs/tests; work is complete for parent verification.
4. **Tasks pending.** Parent: rebuild/reinstall package, run manual computer-use QA across TUI features, and if desired run the 1-hour 15 req/s soak test. Package build/install/commit/push were explicitly not run here.
5. **How to resume.** Read `design/specs/archive/tui-design-plan.md`, `development/code/adverge_tui/policy.py`, `state/model.py`, `app.py`, and `tests/test_adverge_tui.py`. Run `cd development/code && python3 -m pytest -q tests/test_adverge_tui.py tests/test_part346_docs.py tests/test_packaging_payload.py tests/test_production_staging.py tests/test_user_guide_contract.py tests/test_root_surface.py tests/test_part336_packaging.py tests/test_part342_cli_surfaces.py`. Smoke: `python3 -m peerforge.cli tui --once --fixture convergence --width 80 --height 24`; live: `python3 -m adverge_tui --service http://127.0.0.1:8593`; fixtures live in `adverge_tui/fixtures.py`; route allowlist/confirmations in `policy.py`; no engine imports/direct task writes/signals; fixture mode is read-only by design.

**TUI design plan integrated into spec (2026-12-20):** Appended design-only **PART 494** to `design/specs/adverge_research_creation_plan_v9.10-spec.md`, synced `design/specs/archive/adverge_research_creation_plan_v9.10-spec.md` byte-identically, updated `tests/spec/test_registry_cursor.py` for the new cursor (PART 495 / INV-6850 / CHK-1849), and verified targeted spec tests **52 passed**. No TUI implementation or package change.

**Final push closeout (2026-12-20):** Packages rebuilt/installed from this closeout HEAD; installed `BUILD_INFO.json` matches `HEAD` (`dirty:false`); local release artifacts refreshed; remote `main` root tree equals local `HEAD:development/code`; release asset digests match local files; one tag/release; no forbidden paths; worktrees clean. Post-push verification is read-only (no post-push commit).

**TUI implementation built, installed, and manually QA'd (2026-12-20):** Clean HEAD `767e8a3`; installed package `9.10.118` matches HEAD (`dirty:false`); manual QA: installed `tui --once --fixture`, PTY help/destination navigation and clean quit, live installed service rendering, browser route sweep, zero page/console errors; no TUI code changes after install.

**TUI plan review (2026-12-20):** Corrected `design/specs/archive/tui-design-plan.md` route/method facts and security/edge-case coverage (plan preview vs ask launch, `research/apply`, exact export formats, provider paths, no queue route, no SSE replay, loopback/Host, unreadable runs, SIGWINCH/Unicode). Planning only; no TUI implementation or release.

**Planning (2026-12-20, TUI design plan):** Added `design/specs/archive/tui-design-plan.md` for the additive `adverge_tui` terminal client over existing `/api/v3` routes, preserving web/native/CLI and engine boundaries. Status is design only; no code, build, reinstall, or push.

**Latest (2026-12-20, documentation/diagram closeout):** Updated workspace and public feature tables, architecture SVGs (`design/architecture/*` and public `readme-architecture.svg`), Mermaid diagram sources (Mermaid `flowchart TD`/`flowchart LR`), data-location note for `tasks/<id>/context/orbital_memory.jsonl`, current plan tracking note, and the AGENTS.md feature-change closeout checklist. Verification before build: targeted docs/context/engine/guide/settings suite **196 passed**; control-plane manifest PASS; spec complete copies 78/78 identical. Next: rebuild/reinstall/push as requested in this session.

**Latest (2026-12-20, SGF-inspired long-context field stack):** Added `adverge/runner/context_field.py` and optional hooks in the shared `adverge/runner/context_plan.py`: exact anchor/recent window, bounded mass-weighted gist wells, exact JSONL orbital memory (`task_dir/context/orbital_memory.jsonl`, fsync + dedupe + secret/media scrub), rare-term query recall, and `field_options`/`memory_path_for`. Enabled by the `context_field` config block; wired into research `engine.py` harness prompt fitting and retrieved-evidence bounding plus research sequential `chain.py` prompt planning. Existing ladder/provenance/window-fit paths are untouched when `use_field` is false, and the shared module is carried by all five products (coding/sibling chains also opt in via their `context_field` config). Verification after commit: `tests/test_context_field.py` **7 passed**; targeted context/engine/report/docs/settings suite **242 passed**; `control_plane_manifest.py --check` PASS; spec complete copies synced. No package build/reinstall/push performed in this turn.

**Latest (2026-12-20, PESTO-inspired paper-guided exploration):** Added additive `adverge/research/paper_guidance.py` and wired it into `adverge/retrieval/loop.py` after ranked evidence and before synthesis: deterministic research dependency graph from retrieved papers, PESTO-style decision-task rules, evidence-backed rubrics, rubric-scored candidate proposals (deterministic or optional supplied generator), `paper_guidance.json` artifact, report/session/verification fields, and an explicitly unverified **Paper-guided exploration** report section. Existing retrieval, claim binding, synthesis, adversarial modes and eight-stage spine are unchanged; `paper_guidance.enabled` defaults true in config. Docs/README/ARCHITECTURE/research_loop/workbench/AI-use and generated guide/man/PDF/French editions updated; spec complete copies resynced and live/archive specs byte-identical. Tests: `tests/test_paper_guidance.py` **8 passed**; targeted research/report/hook/docs/settings **273 passed**; full suite **3,898 passed, 5 skipped, 1 failed** (the one failure is `tests/test_chat_transport.py::test_a_local_endpoint_leaves_the_json_hint_to_the_prompt` because Strata on `:8080` is intentionally stopped; vLLM on `:8000` remains active). **Remaining boundary:** no local SFT/RL training of PESTO; candidate proposals are unverified exploration, never evidence claims/citations. No package build/reinstall/push was requested or performed in this feature turn.

**Latest (2026-12-19, five boundary closures):** Added claim-level formal obligations (`adverge/assurance/claim_obligations.py`), the topology-independent commit gate (`adverge/assurance/commit_gate.py`, wired through `pipeline/entry.py` and the deep-research CLI before `mode_handoff.finish_result`), real-media capture (`peerforge research capture-asset` + `POST /api/v3/research/assets/capture` for screen/camera/URL sources with provenance), a bounded built-in AutoSim local deterministic backend (`adverge/autosim_local.py`; `AUTOSIM_BACKEND=auto|external|local`, `/local-viewer/<run_id>`), and deterministic 3D simulation playback (gravity/ground/restitution/damping frames embedded in the Three.js player). Docs and generated reference/man/PDF/French refreshed; route count 133. Targeted assurance/media/experience/AutoSim/docs suite **201 passed**; full suite **3890 passed, 5 skipped, 1 failed** (pre-existing `test_chat_transport` expecting intentionally stopped Strata on `:8080`); control-plane manifest PASS. Clean-HEAD release artifact `releases/v9.10.118/peerforge-adverge_9.10.118_amd64.deb` sha256 `f03862732bf0e4030be3eae7459215ba7029d086659ee52ad070ce64ac2b57ed`, `RELEASE.json` commit `7348fc4`, extracted `BUILD_INFO` `{"version":"9.10.118","commit":"7348fc4","dirty":false}`. Reinstall is pending polkit approval (requests were dismissed); after approval verify installed package and record it here.


**Latest (2026-12-19, installed multimodal asset ingestion verification):** Installed `4020f5b` (`BUILD_INFO.json` `{"version":"9.10.118","commit":"4020f5b","dirty":false}`), package installed/active, payload diff vs deb clean, `/research` HTTP 200. Installed CLI `peerforge research ingest-asset` ingested real PNG screenshot + MP4 robot capture (poster extracted, provenance credentials redacted, `synthetic: false`), `--add-figure` added a video figure and `research export --format tex_pdf` compiled a 342,983-byte PDF (`compile.status=built`; only missing sample `fig5` asset remained a blocker). Installed HTTP `/api/v3/research/assets/ingest` and `/api/v3/research/assets` returned 200 and persisted/listed assets. Full suite **3,876 passed, 5 skipped**; after guide regeneration targeted checks **46 passed**. Deb sha256 `05e0fda12743276fd4e58cdcbdb11cb6cc5dc172a771f1ea4f0d5851d1c7c3b6`, `RELEASE.json` commit `4020f5b`; release assets and code-rooted snapshot published and verified.

**Latest (2026-12-19, recorded multimodal asset ingestion):** Added `adverge/paper/assets.py` and wired the compiler/CLI/API: real photographs, screenshots, robot captures and videos are copied into `tasks/<id>/assets/` with atomic `assets/manifest.json` (`peerforge.asset-provenance/1`: SHA-256, bytes, MIME, dimensions, video duration/frames, extracted or supplied poster, provenance with credentials-redacted `source_uri`, `synthetic: false`). `figures.py` resolves `asset_id` figures, verifies video/image digests and poster digests, and blocks unknown/tampered/missing-poster assets. CLI `peerforge research ingest-asset` supports `--add-figure/--source-ref`; routes `POST /api/v3/research/assets/ingest` (96 MiB limit) and `POST /api/v3/research/assets` list assets; docs `paper_variants.md`/README/ARCHITECTURE (132 route pairs) updated. New `tests/test_paper_multimodal_assets.py`; targeted paper/docs **45 passed**; build/install/publish next.

**Latest (2026-12-19, GPU 3D viewer verification + interaction fix):** Real GPU verification in headed Chrome 159 on display `:0` (WebGL `ANGLE (NVIDIA Corporation, NVIDIA GeForce RTX 2070/PCIe/SSE2, OpenGL 4.5.0)`) exposed real viewer defects: orbit drag no-op despite `interaction.orbit=true`, Presentation paused, Inspection no-op. Fixed `adverge/experience_runtime.py`: pointer/touch orbit + wheel zoom, raycast Inspection HUD/highlight, animated Presentation/Playback, base-rotation reset, Audio toggle state, clear-highlight on mode change. Added `test_the_player_wires_orbit_and_inspection_controls`; full suite **3873 passed, 5 skipped** before final clear-highlight edit; targeted viewer tests **12 passed** after. Deb `releases/v9.10.118/peerforge-adverge_9.10.118_amd64.deb` sha256 `7ae015c779d9dae10501e6a11a3fc8700943f96ef16d1e78130ec73cd2e8866e`, `RELEASE.json` commit `2d871b5`; `pkexec dpkg -i` succeeded; installed `BUILD_INFO.json` = `{"version":"9.10.118","commit":"2d871b5","dirty":false}`; payload diff vs deb clean; service active. Installed fixture viewer `:8625/tasks/t2` verified live/presentation/playback/teardown/inspection/source/audio, orbit camera `[3,2,4]` → `[-2.7356,3.7892,2.6755]`, wheel zoom → `[-1.8337,2.54,1.7935]`, no page/console errors. **Next:** push code-rooted snapshot, refresh release assets/tag, post-push verify.

**Latest (2026-12-19, architecture diagram distinction):** Redesigned `design/architecture/system-architecture.svg` and `docs/user-guide/images/readme-architecture.svg` as top-down, dark-background architecture diagrams with clear branch structure, leaving the white numbered workflow diagram distinct. Workspace diagram has three branches (research pipeline, providers/trust, state/durability); public diagram has two branches (research pipeline, models/safety). Updated public README alt text. SVG/docs contract tests **19 passed**; rendered both SVGs in Chromium and visually confirmed text/box fit.

**Latest (2026-12-19, final diagram + diagnostics install):** Rebuilt deb from clean `837b4c5`, sha256 `90d85794f622ddb6098b15ff4e9210a42ecea91a33d0574b748748c5bd60c388`; `RELEASE.json` commit `837b4c5`. `pkexec dpkg -i` succeeded; `/usr/lib/peerforge/BUILD_INFO.json` = `{"version":"9.10.118","commit":"837b4c5","dirty":false}`; payload diff vs deb clean (excluding `__pycache__`); service active; `/research` HTTP 200. Installed measured endpoints all 200: `deployment` (`healthy: true`, `built: true`, `measured: true`), `collab`, `security/sbom`, `security/integrity`, `distributed`, `chaos`, `tests`, `docs` (`indexed: 1`, `tutorials_ready: true`), `dx`; installed payload includes `adverge/experience_runtime.py` and the `experience_player` route. **Next:** publish code-rooted snapshot + refresh tag/assets + post-push verification.

**Latest (2026-12-19, measured diagnostics + 3D/simulation viewer):** Replaced the seven declared diagnostic handlers with measured implementations (`h_collab`, `h_security_sbom`, `h_security_integrity`, `h_distributed`, `h_chaos`, `h_tests`, `h_deployment`); `h_deployment` now returns `healthy: true` with build facts, fixing the Docker healthcheck contract. Added `interactive` final-output artifact support for recorded `experience.json` tasks: `artifacts.plan/build` emits `peerforge-experience.html` via `experience_runtime.player_html` with scene digest provenance; the console Artifact viewer opens it with `allow-scripts` and HTML CSP. New tests `tests/test_declared_diagnostics.py`, `tests/test_swarm_map_runs.py`, `tests/test_experience_outcome_viewer.py`. Updated README/workspace docs and generated user-guide references.

**Latest (2026-12-19, trust-model documentation refinement):** Refined README plus `docs/AI_USE_AND_LIMITATIONS.md`, `docs/assurance.md`, and `docs/ROCQ4ALL_SERVICE.md` with the kernel-gated commit-boundary framing: human-review/LLM-as-judge/topology limits, trust-model requirement, spec-first → prove bridge → kernel checks result → benchmark path, topology/AC-mode-agnostic Rocq4All boundary, current shipped scope, and proposed measures zero-bypass safety / cost per solved-or-accepted task / fail-fast speedups with verified caches (explicitly unmeasured). Docs/gap tests **129 passed**; manifest PASS; specs/guides regenerated. **Build/install:** deb built from clean `3a37be4`, sha256 `61146fd5e912992a395d900d04bcef0005f4500fe7a46180291aef1f4014833b`; installed `9.10.118`; `BUILD_INFO.json` commit `3a37be4`, dirty false; service active; `/research` 200; release assets uploaded. **Next:** publish snapshot and verify remote tree/tag/assets.

**Latest (2026-12-19, measured docs/DX + verification direction):** Converted Library docs to a measured report-document count (`tasks/*/report.md`) and shipped-guide presence (`h_docs` measured/declared false/built true); Library hub says `N document(s) available` and Docs shows the measured count/source. Converted DX status to measured PATH tool detection (`ruff`/`mypy`/`pyright`/`pylsp`/`node`) with `format_on_save: null`. Added a Verification direction section to public/workspace READMEs: three trust problems (human review bottleneck, LLM-as-judge non-determinism, topology trap), kernel-gated commit-boundary target, current scope (evidence/citation gates, formal-artifact assurance, fail-closed Rocq4All for exported proofs; not every prose claim proved), and proposed measures (zero-bypass safety, cost per solved/accepted task, fail-fast speedups) explicitly until benchmarked. Full suite **3,867 passed, 5 skipped, 5 warnings in 363.72s**; targeted 114 passed; manifest PASS; specs/guides regenerated.
**Build/install:** deb built from clean `fe4fd3e`, sha256 `aceeae43bd21451b0399a57d2af952be90421be46b5a29e4541ba215b1eee38e`; `peerforge-adverge 9.10.118 install ok installed`; `BUILD_INFO.json` = `{"version":"9.10.118","commit":"fe4fd3e","dirty":false}`; payload diff clean; service active; `/api/v3/docs/status` measured `indexed: 1`/`tutorials_ready: true`; `/api/v3/dx/status` measured tool map. **Next:** publish this snapshot and verify remote tree/tag/assets.

**Latest (2026-12-19, full surface audit + narrative):** Audited all console destinations, declared diagnostics, docs claims, packaging and paper variants end-to-end. Fixed declared handlers to return honest `built: false`/null values instead of invented `indexed: 13`, `signed: true`, `violations: 0`, `healthy: true`, etc.; Library hub now reports "No document index in this build", and the docs panel shows `—`/`built: false`. Updated `docs/ARCHITECTURE.md` to v9.10.118 and the measured 130 route pairs; added `python3-numpy` to the deb `Depends` and dependency docs for generated `scene3d`/`panorama` renders; updated `paper_variants.md` dependencies; replaced the overclaimed Interactive media row with shipped `peerforge animation check`/final-output media behaviour; added evidence-backed Design intent narrative to public/workspace READMEs and ARCHITECTURE. Regenerated specs/guides. Full suite **3,866 passed, 5 skipped, 5 warnings in 364.70s**; targeted audit tests **136 passed**; manifest PASS; isolated source GUI (`:8606`) drove `/research`, `/runs`, `/library`, `/observatory`, `/settings` with no console errors (only expected stream aborts), Library showed "No document index in this build" and `indexed: —`; no fixed 13. Coding repo got parallel README narrative updates (see coding HANDOFF).
**Build/install:** `stage_production.py --check` 663 code files / `problems: []`; deb built from clean `553ac2b`, sha256 `adaccedd61e420d2bd7e8429d0efc422aff4caf50962eaaf3221714632b6e120`; installed `python3-numpy` (`1:1.26.4+ds-6ubuntu1`) to satisfy the new dependency; `peerforge-adverge 9.10.118 install ok installed`; `BUILD_INFO.json` = `{"version":"9.10.118","commit":"553ac2b","dirty":false}`; payload diff clean; service active; `/research` HTTP 200. Installed Library verified in browser: "No document index in this build", `WIKI PAGES not measured`, no fixed 13, no console errors.
**Next:** publish the code-rooted snapshot of `HEAD:development/code`, update tag/release assets, run the post-push verification read-only.

**Latest (2026-12-19, generated synthetic renders):** Added `adverge/paper/renders.py` and wired `figures.py`: `render` figures now deterministically generate PNGs from declarative specs (`scene3d`, `panorama`, `rollout`), with bounded dimensions, atomic writes under the task dir, generator/spec/SHA provenance, and `synthetic: true`; missing/invalid/outside-task/unknown-generator specs are named blockers. `scene3d` ray-traces coloured spheres/plane with lighting/shadows/checker ground; `panorama` renders equirectangular sky/terrain/sun/grid/stars; `rollout` builds a pose-trajectory contact sheet. Relative generated/recorded images are staged by `compile_tex(resource_dir=...)`. Full suite **3,863 passed, 5 skipped, 5 warnings in 362.00s**; targeted **152 passed**. Samples regenerated: method 7pp / 438,894 B / 9 figures / 4 embedded images (recorded + 3 generated); benchmark 4pp. Residual: real photographs/real-world captures still need recorded assets or external producer; SVG blocked; PIL+numpy optional with explicit blocker if absent. Rebuilt/released deb from clean `54f6619` (sha256 `80eb3e2df721c15084c9da1573e64d5aabb682bb368f484dada5fcba68ef82ae`); installed `9.10.118` (`BUILD_INFO` commit `54f6619`, dirty false), payload diff clean, service active, `/research` 200; installed CLI regenerated scene3d/panorama/rollout from specs with no pre-generated render files and produced 7-page 438,894-byte PDF, 4 embedded images, `paper_ready=true`, blockers []. Publication follows.

**Latest (2026-12-19, storage audit hardenings):** End-to-end audit of the storage/paper/UI surfaces found and fixed: strict `TaskSnapshot` reads, directory fsync before generation/CAS visibility, maintenance `tasks/` normalization + CAS root, full `rebuild_index` (clears/rebuilds including `final_artifacts/manifest.json`), bare-state `recover_stale`, `storage.cas.errors` schema entry, and corrected docs overclaims (seven patterns, latency distributions, `--prune-keep` semantics, 3FS reference, `TaskSnapshot` scope); superseded OPEN_GAPS snapshots marked historical. Full suite **3,857 passed, 5 skipped, 5 warnings in 350.85s**; storage tests **19**; targeted docs/storage **138**; manifest PASS; live/archive specs identical. Rebuilt/released deb from clean `95646fc` (sha256 `2af209d3d704f6c9db9e570e09ca34fd6054605ad5f6d4affe11574a72215bbf`); installed `9.10.118` (`BUILD_INFO` commit `95646fc`, dirty false), payload diff clean, service active, `/research` 200; installed-package storage smoke passed (generation pointer, strict snapshot, SQLite index `tasks=1`, rebuild, CAS refs 4); installed CLI lists `tex`/`tex_pdf`. Residual boundary: built artifact files are CAS-addressed but not committed as immutable generations; `TaskSnapshot` is an opt-in pinned-read helper (GUI/report readers use generation-aware `TaskCache` and respect newer direct writes).

**Latest (2026-12-19, 3FS-inspired storage gaps implemented):** Added `adverge/storage/` (atomic generation commits for report+manuscript bundles with one `current.json` pointer, healing/recovery/pruning; SHA-256 CAS with corruption checks and GC; SQLite WAL metadata index; `TaskSnapshot` pinned reader views; `TaskCache` pointer+direct-stat invalidation; `RunLease` heartbeat/run states integrated into `ResearchSession`; maintenance CLI `python3 -m adverge.storage.maintenance gc|recover|index`) and `adverge/observability/typed_metrics.py`; wired `report.write_report`/`load_report`, `manuscript.write_sidecars`/`record_compile`, `artifacts.build` (`cas_sha256`, `final_artifacts/manifest.json`, index), atomic CLI/GUI export writes, and session leases/state. New `tests/test_storage_durability.py` 16 tests (crash before/after pointer, direct-write compatibility, corrupt pointer recovery, manuscript generation, CAS dedup/corruption/GC, artifact manifest/index, WAL queries, child-process cache invalidation, 4 concurrent writer processes, lease heartbeat/state/stale recovery, session lease, typed metric reset semantics, maintenance). Docs: `docs/storage_durability.md`, README tables, ARCHITECTURE, research_workbench, OPEN_GAPS. Full suite first run after code: 3,850 passed, 5 skipped, 4 docs-drift failures only (spec complete copy + generated user guide reference); after regenerating guides/specs and hardening lease lock write: **3,854 passed, 5 skipped, 5 warnings in 374.99s**, manifest PASS, targeted storage/guide/console 104 passed. Docs/guides/spec complete copies regenerated. Built/released `9.10.118` deb from clean `9fd7bb3` (sha256 `20c681cfe7b20b09dd201f2af368c1ae658cddaad4c55389ef2faf8a70231067`, 661 staged code files, problems []); extracted-deb storage smoke passed. Initial two `pkexec dpkg -i` attempts failed polkit authentication; a later authorized attempt succeeded: installed `/usr/lib/peerforge/BUILD_INFO.json` = `{"version":"9.10.118","commit":"9fd7bb3","dirty":false}`, payload diff vs deb clean (excluding `__pycache__`), service active, `/research` HTTP 200; installed-package storage smoke passed (generation pointer, snapshot read, SQLite index tasks=1, GC refs=4). Published storage snapshot/tag/assets; post-push verified.

**Latest (2026-12-18, power recovery + 3FS assessment):** After power interruption, reinstall completed with pkexec approval: installed `/usr/lib/peerforge/BUILD_INFO.json` = `{"version":"9.10.118","commit":"6b93c5c","dirty":false}`; payload diff vs deb clean (excluding `__pycache__`); service active; `/research` HTTP 200; installed CLI sample export (`sample` benchmark bundle) produced 102,616-byte PDF, `paper_ready=true`, blockers [], manifest compile `built`. Working tree clean; published snapshot updated. Assessed `deepseek-ai/3FS` (`vnext`/`main` design notes, chunk-engine README, client docs): not a runtime fit for single-host Python desktop repos (C++20/RDMA/FoundationDB/RocksDB/io_uring, 32 GiB/60 GiB build), but four patterns are directly useful: data-before-atomic-metadata commit, content-addressed chunks with reader snapshots, metadata TTL/invalidation contracts, lease/state machines and typed metrics. Concrete open gaps recorded in `OPEN_GAPS.md`: multi-file report/manuscript writes are not a single atomic generation; no content-addressed artifact store or cross-task metadata index; no crash-injection tests at each commit step. Recommended next: immutable generation dirs + atomic manifest pointer, local CAS + SQLite WAL index (job-search already uses SQLite WAL), crash/multi-process tests.

**Latest (2026-12-18, end-to-end paper audit + samples):** Audited all six paper formats and fixed collisions/empty prose/malformed bundle/manifest compile+release metadata/UI blocker warning. Generated `design/data/paper_samples/` for method (4pp), benchmark (3pp), systems (3pp), theory (3pp, formal-proof warning), review (2pp), prose (1pp); all `paper_ready=true`, `compile=built`, blockers []. CLI audit all six × `{md,pdf,json,claims,tex,tex_pdf}`; final full suite **3,838 passed, 5 skipped** (352.66s), guide artifacts regenerated/resynced. Rebuilt/released deb from clean `6b93c5c`, sha256 `392c7feedf5d3dfa130582a4c6aabc7a036dd60dc9c368fce51ec44c15ad4230`; extracted-deb CLI audit all six samples passed. `pkexec dpkg -i` timed out awaiting user approval; installed package remains `fb4af44`. Publication snapshot/tag/assets done after recording this line.

**Latest (2026-12-18, evidence-backed paper variant compiler installed and published):** Full suite 3,830 passed/5 skipped (411.24s), manifest PASS. Rebuilt/released deb from `fb4af44` (sha256 `bd31290d…`) and installed after pkexec authorization: `/usr/lib/peerforge/BUILD_INFO.json` → `{"version":"9.10.118","commit":"fb4af44","dirty":false}`, payload diff vs deb clean (excluding `__pycache__`), service active, `/research` HTTP 200. Installed CLI+HTTP bundle export verified: 102,614-byte benchmark PDF, `paper_ready=true`, blockers [], `report.tex` 3,230 bytes + `references.bib` + manifest. Published remote main root commit and tag; release deb digest matches local `bd31290d…`; working tree clean. Remaining open items are external evidence/automation gaps recorded in `docs/paper_variants.md` (experiment runner, proof assistant, qualitative assets, human metadata, sentence-level citation support, novelty review, venue templates).

**Latest (2026-12-18, evidence-backed paper variant compiler):** Added `adverge/paper/manuscript.py` + `paper_artifacts.json` integration in tex/tex_pdf exports; method/benchmark/systems/theory/review variants, claim-evidence/numeric/citation/reproducibility/statistics/overclaim/proof/reviewer checks, deterministic tables/data figures and release manifest; `docs/paper_variants.md` records the contract and gaps. Added 5 stress archetypes in `tests/test_paper_variants.py` (360°-JEPA-like, WorldAtlas-like, Recurva-like, Φ-WAM-like, Geometric-like) plus negative blocker tests; 20 tests pass. Remaining limits are external: no experiment runner/model training/human eval/proof assistant/qualitative assets/venue templates/authorship-ethics approval—blockers are explicit, not hallucinated. Full suite/rebuild/push next.

**Latest (2026-12-18, fresh real run with all gaps fixed):** Fresh installed-package run `20261218T135155Z-does-spaced-repetition-improve-long-term` completed in 346.9s: 3 rounds, 247 records/260 stored, 5 cited sources all on-topic (`relevance_gate=lexical`, `off_topic_dropped=0`), 10 grounded claims, refutation done, report **method `synthesis`**, synthesis status ok, 7 paragraphs accepted / 3 sections, entailment 7 checked (3 entailed, 4 withheld), 1 bad block dropped, grounding failed M5/M6 as expected. Fixes: prompt format arg order (40-900 chars/3 blocks), local loopback endpoints skip `response_format`, remote 502 structured_output retry, config timeouts 180/90s, question-aware lexical rank + stopwords. Installed `research export --format tex_pdf` → 5-page 153,577-byte PDF; installed GUI modal showed 7 accepted / 3 Answer sections / 3 paragraphs, grounding failed M5/M6, Download `.tex` 8,235 ASCII bytes with Gate section, `pdflatex` rc 0, Escape closes. Full suite **3,813 passed, 5 skipped in 343.17s**; manifest PASS; installed `f379328` (`BUILD_INFO` dirty false, deb sha256 `0ce03730e9d878030087a915a14e08b096d8cf28f13daa3331f3f734d8f25105`); service active. **Next action:** push snapshot/tag/refreshed assets.

**Latest (2026-12-18, real research-run verification complete):** Ran the actual installed pipeline in `/tmp/pf-real-run` (`20261218T124754Z-does-spaced-repetition-improve-long-term`, `academic`/`standard`/`swarm_solo`, real network retrieval): 3 rounds, 247 records/260 stored, 5 cited sources, 10 grounded claims, report/verification written. First run exposed a real synthesis 404 (`provider_store.policy_records` local URLs missing `/v1`); fixed in `137c63f`, test added, rebuilt/reinstalled (`9.10.118`, `BUILD_INFO` `commit:137c63f`, deb sha256 `8f280c29…`). Post-fix `synthesize.run` over the real claims reached `strata/v1`; local model output failed existing validation (`no_grounded_paragraph`, 15 `too_short` etc.), so extractive fallback remained (quality/model gap, recorded). Installed `research export --format tex_pdf` produced a 4-page/130,348-byte PDF; `--format tex` 5,802 ASCII bytes with Grounding gate; installed GUI modal on the real run (20 markdown blocks, 3 diagrams, grounding failed M5/M6, Download .tex/Escape) verified. Observed relevance weakness: 1 of 5 sources on-topic due neutral rerank + broad stem gate (follow-up). Full suite **3,808 passed, 5 skipped in 338.03s**; manifest PASS; service active. **Next action:** push updated snapshot/tag/release assets; research-quality tuning is separate.

**Latest (2026-12-18, installed-GUI verification complete):** Audited the real installed `:8593` GUI and an isolated installed-package fixture server (`:8601`, temporary state), after rebuilding/reinstalling commit `7465d58`. Real task modal: 18 markdown blocks, 4 diagrams, `Paper grounding` failed M5/M6, Styles pane presets, Download `.tex` 6,110 bytes ASCII with `Grounding gate` and `pdflatex` rc 0. Rich fixture: 1 section with paragraph + 4 blocks, 4 clickable citations, gate passed M1–M6, `.tex` CJK-bearing compiles, `format:"tex_pdf"` produced 165,061-byte PDF. HTML-only fixture: sandbox `allow-scripts`, CSP `connect-src 'none'`/no `https:`, in-frame fetch blocked, click focuses iframe (`IFRAME`), Escape closes modal via iframe bridge; no JS console errors beyond expected stream `ERR_ABORTED`. Installed compiler unavailable path reports `pdflatex_not_installed`. Fixed in this pass: portable ASCII LaTeX folding + gate backfill in export routes/CLI (`7465d58`); regression tests 19 in `test_paper_export_and_rich_blocks.py`. Full suite **3,807 passed, 5 skipped in 342.66s**; manifest PASS; installed tree == deb payload; service active. **Next action:** publish snapshot/tag/refreshed release assets and run post-push verification.

**Current state (authoritative, 2026-12-18, installed-GUI verification complete):** Local `main` at `7465d58` (portable LaTeX + gate backfill) plus this docs-evidence commit; full suite **3,807 passed, 5 skipped in 342.66s**, manifest PASS, installed tree == deb payload, service active, `BUILD_INFO` `{"version":"9.10.118","commit":"7465d58","dirty":false}`. Installed GUI verified end-to-end (real `:8593` + isolated fixture `:8601`): modal, rich blocks/citations, Styles, ASCII `.tex` download compile, `tex_pdf` 165,061-byte PDF, CSP/iframe Escape bridge, compiler unavailable path. **Next action:** push code-rooted snapshot, retag `v9.10.118`, upload refreshed deb/checksum, run post-push verification read-only. Only accepted non-code boundary is research truth (human review; M1–M6 gate makes readiness explicit).

**Latest (2026-12-18, remaining paper/modal gaps closure).**
- Paper grounding: `adverge/paper/readiness.py` bridges report claim map + bibliography + session record store + refutation into `evaluate_bound`; `report.json`/`verification_result.json`/`report.md` carry `paper_grounding`; final-output payloads backfill older reports and the modal renders the gate under **Run details and diagnostics**; LaTeX includes a **Grounding gate** section. `tests/test_paper_export_and_rich_blocks.py` covers honest failure (missing methods), pass with methods/refutation, and route backfill.
- Compiler: `adverge/paper/compiler.py` compiles `.tex` with local `pdflatex -no-shell-escape`, timeout, atomic output; `POST /api/v3/research/export` `format:"tex_pdf"`, CLI `peerforge research export --format tex_pdf`, honest `503 paper_compiler_unavailable`; real compile + unavailable tests.
- Security: `FINAL_OUTPUT_CSP` tightened (`default-src 'none'`, inline script/style only, `connect-src 'none'`, no `https:`); docs/QA residual updated; test pins it.
- Verification: full suite **3,805 passed, 5 skipped**; manifest PASS; specs synced.
- Build/install: `stage_production --check` 649 code files / `problems: []`; deb built from clean `6153406`, sha256 `ff3f13e9b940820bacc28618356463681744f6d03e3031dd23b7ffecb7bc3e6f`; `RELEASE.json` commit `6153406`; installed 9.10.118, `BUILD_INFO` dirty false, installed tree == deb payload, service active + `/research` 200; installed `peerforge research export --help` lists `{md,pdf,json,claims,tex,tex_pdf}`. Next: push snapshot/tag/release assets and run post-push verification.

**Latest (2026-12-18, final-output modal readiness + LaTeX paper export).** (Superseded by the remaining-gap closure entry above; kept as history.)
- Closed: rich synthesis blocks now survive `report._synthesis_block` → `report.json`/`report.md`/modal/styles/client Markdown, with claim ids mapped to source numbers and unknown-claim blocks dropped; modal and export render paragraphs and blocks together with clickable block citations.
- Added `adverge/paper/latex.py::render_latex` (stdlib deterministic paper manuscript from recorded report fields; no invented authors/citations), routes `POST /api/v3/research/export` (`format:"tex"`), `POST /api/v3/research/final-output-tex`, save `format:"tex"`, CLI `research export --format tex`, modal **Download .tex**; `pdflatex` compile regression test.
- Modal fixes: localized action/disclosure labels (11 keys → 598 both locales), sandboxed-frame Escape bridge (`pf-final-key`), honest auto-open error notice, wrapping action row.
- Docs/spec: READMEs, ARCHITECTURE, research_workbench, user-guide index, generated reference/man/PDF/French guide regenerated; complete copies resynced (live/archive identical). Full suite **3,798 passed, 5 skipped**; manifest PASS.
- Verify: `cd development/code && python3 -m pytest -q tests/test_paper_export_and_rich_blocks.py tests/test_final_output_inline_content.py tests/test_rich_output_blocks.py tests/test_part373_research_workbench.py tests/test_part476_final_output_and_run_cell.py tests/test_part345_locale.py tests/test_part341_console_density.py tests/test_user_guide_contract.py tests/test_part346_docs.py`; full suite command above.

**Latest (2026-12-18, full test suite after remaining-gap closure):** **3,805 passed, 5 skipped in 351.13s**; exit 0; README/console/spec complete copies synced (live=archive); manifest PASS.

**Latest (2026-12-18, full test suite after final-output/LaTeX pass):** **3,798 passed, 5 skipped in 358.45s**; exit 0; README and console complete copies synced (live=archive); manifest PASS.

**Latest (2026-12-18, full test suite after Rocq4All service/client fixes):** **3,788 passed, 5 skipped in 346.96s**; exit 0; README spec complete copies synced (live=archive).

**Latest (2026-12-18, Rocq4All service/client fixes + feature tables):** System service `peerforge-rocq4all.service` runs as `peerforge`, publishes `/run/peerforge-rocq4all/token` (0644) and `/var/lib` state; desktop-user and `peerforge` clients both verifiable. Fixed token path override, body base64 limits, health auth fields, client token validity/`wait_ready()`, startup dependencies, docs and README feature tables. Targeted tests 22 passed.

**Latest (2026-12-18, full test suite green):** Full suite **3,788 passed, 5 skipped in 346.96s**; exit 0; README complete copy resynced into live/archive specs after feature-table update; existing warnings only.

**Latest (2026-12-18, final rebuild/reinstall + GUI verification):** Rebuilt/reinstalled `9.10.118`; installed files 656 / 0 differences; release artifacts/checksum/`RELEASE.json` refreshed; GUI verified at `:8593`; services healthy; tree clean.

**Latest (2026-12-18, Rocq4All installation verification + AC-mode agnosticism):** `/opt/rocq4all` toolchain/starter verified (`9.4+alpha`, OCaml 4.14.2, 12 compatibility patches; `ACCEPT` fixture, `DECLINED` crafted export). `peerforge-rocq4all.service` active on `127.0.0.1:8796` (`ready=true`, warm ~55.86 ms; cached ~1.3 ms vs direct ~72.42 ms). Service/client/cache/verdict are AC-mode agnostic; env-agnostic service test passed (3 service tests total). Contract/docs updated; installed deb 656 files / 0 differences; no packaged source changed.

**Latest (2026-12-18, Rocq4All default warm service):** Installed `/opt/rocq4all/bin/rocq4all-service` and enabled user unit `peerforge-rocq4all.service` (`127.0.0.1:8796`, `default.target`); added service/client modules, unit source, docs, and tests (2 passed). Default endpoint, fail-closed, warm/cache; state/token under user state. Full suite 3,785 passed, 5 skipped. Deb `9.10.118` rebuilt/reinstalled (656 files, 0 differences); service active; published to GitHub (tag `v9.10.118` -> main, one release). Cached check ~1.3 ms vs direct ~72 ms. AC-mode agnosticism verified: service ignores AC-mode environment; contract updated.

**Rocq4All verification contract (2026-12-17):** Locked in `design/specs/archive/rocq4all_verification_contract_v1.md` with the four-guarantee table and truth-qualified learnings; documentation-only. Scope clarified: default local verified kernel checker service; Specification/assumptions/proof bridge remain orchestration/human-owned.
**Latest (2026-12-17, adoption rebuild/reinstall + GUI verification).** Rebuilt `9.10.118`; refreshed release artifact/checksum/`RELEASE.json`; reinstalled; installed files matched rebuilt deb (653 files, 0 differences); Research GUI verified; GitHub snapshot/tag/release assets updated.
**Latest (2026-12-17, agent-swarm operations adoption slice).** Bounded live Swarm Map in Runs Agents panel; recent-run list cap 50 with unreadable preservation; declared-not-built honesty for tests/admission/compaction routes; branch delta + state-resolved ledgers; model-based transition test; Verify Before Write in AGENTS; decision record `agent_swarm_operations_adoption_v1.md`. Full suite **3,783 passed, 5 skipped**; spec synced.
**Publication (2026-12-17):** all session fixes pushed to the `peerforge-adverge-research` GitHub repository as a code-rooted root commit touching `HEAD:development/code`; `v9.10.118` retagged and release assets replaced; post-push recipe verified (one tag points main, one non-draft release with deb + sha256, excluded paths absent). Installed parity checked: `9.10.118` reinstalled, 651 files / 0 differences vs committed build.
> Historical entries are append-only. The Current state block at the top of this handoff is authoritative; older `**Latest` entries and "Still open/next repo" lines below are historical and superseded.

**Latest (2026-12-17, full test-suite verification).** Full suite green after final commits: research **3,772 passed, 5 skipped** (355s); job-search 3,740 passed, 11 skipped; supervisor-prep 6,935 passed, 8 skipped, 28 xfailed; study-prep 1,527 passed, 2 skipped; coding 2,479 passed, 22 skipped. No failures; trees clean.

**Latest (2026-12-17, cross-repo real-LLM evaluation verification).** Shared provider/harness routing verified through installed job-search `0.2.87` evaluation of six roles: nonzero scores 17/14/13/13/12/11, all receipts valid (`ran=true`, `abstained`, no failures), Control 100% participation/0 invalid. No separate rescore of this repo's GUI in this pass.

**Latest (2026-12-17, README rebuild/reinstall + GUI verification).** Rebuilt `9.10.118` from the README-rewrite tree; refreshed local release artifact/checksum/`RELEASE.json`; reinstalled; installed files matched rebuilt deb (651 files, 0 differences); services restarted; Chromium verified GUI. GitHub snapshot/tag/release assets updated.

**Latest (2026-12-17, README rewrite + residual audit).** Public README shortened to a 3-column Feature Overview covering all feature groups; workspace README replaced with a concise architect reference; AGENTS/README contract updated; README complete copy synced in live/archive spec. Residual audit: all previously listed AC/config items closed; no constraint break. Full suite **3,772 passed, 5 skipped**.

**Latest (2026-12-17, final residual rebuild + GUI verification).**
Done: rebuilt/reinstalled all five packages (research `9.10.118`); installed files matched checkouts; services restarted; Chromium verified all five GUIs including research utility stage rows (`entailment_judge`, `formalise`, `autosim`). Temporary study web server stopped after verification. All repo trees clean.

**Latest (2026-12-16, remaining AC residuals closed).** Ask composer exposes live utility-mode rows for all `utility_calls` and sends `utility_modes`; `POST /api/v3/agents/matrix/seed` seeds blank matrix cells from operator mappings; ask-composer complete-copy spec synced (live + archive byte-identical). Tests: UI/API/binding targeted **58 passed**; full suite generated-doc drift fixed, **3,772 passed, 5 skipped**.

**Latest (2026-12-16, binding-neutral AutoSim config defaults).**
Done: removed vendor launch pin from `packaging/systemd/peerforge-autosim.service` (now resolves `/var/lib/peerforge` provider state plus optional `/etc/peerforge/autosim.env`); `config/autosim_runtime.json` ships empty `agent`; updated AutoSim tests. Verification: targeted AutoSim/provision tests **67 passed**; full suite **3,770 passed, 5 skipped** after the cross-repo policy cleanup.

**Latest (2026-12-16, AC retrieval routing & utility binding slice).**
Done: `adverge/retrieval/routing.py` shared mode-plan -> harness mapping -> provider/model resolver; synthesis/panel/entailment routes and judge utility route now use it; utility registry expanded with formalise/autosim; formalise default composer binding-neutral; AutoSim inherit/default agent follows operator `pi` binding; `adverge/config.json` matrix cells no longer name a vendor llm; generated guide/man/PDF refreshed; new `tests/test_retrieval_binding_routing.py`.
Verification: full suite **3,769 passed, 5 skipped**; targeted 138 passed; generated-doc and spec complete-copy gates green. Remaining: packaging unit/config launch pin, live GUI utility-mode controls for hidden utilities, optional matrix re-seed from mappings. Operator bindings/state untouched.

**Latest (2026-12-16, AC chat/contract critic robustness).**
Done: `adverge/inference/chat.py` retries truncated/empty `finish_reason=length` completions with doubled `max_tokens` (cap 16384) so critic/contract calls do not fail after an HTTP 200 reasoning-budget miss.
Verification: targeted chat/phased tests 31 passed; added `tests/test_chat_transport.py::test_an_empty_length_completion_retries_with_a_larger_budget` (4 passed). Still open: AC utility plan remains at plan-only; no operator bindings changed.

**Latest (2026-12-16, AC utility & binding-neutral model-call plan).**
Goal: all model calls resolve through selected AC mode → mode pool/roles → harness → `harness_mappings.json` → provider/model; keep the current all-DeepSeek binding valid and untouched; extend the real utility toggle beyond `entailment_judge`.

Done:
- Created `docs/plans/2026-12-16-ac-utility-binding-neutrality.md` with full context, invariants, current audit, steps, acceptance matrix, and verification commands.
- Added the matching OPEN entry to `docs/OPEN_GAPS.md`.
- No code behavior changed in this planning turn.

In progress: none.

Pending: unified binding resolver for `stage_modes`/`ac.py`/`synthesize.py`; register all model-call utilities; replace DeepSeek-default `agent_matrix`/`formalise`/`autosim` assumptions; add fake-binding tests; keep search/fetch adapters separate.

How to resume: from `development/code`, read the plan and `OPEN_GAPS.md`, run `python3 -m pytest -q` to record baseline, then start with the shared resolver and utility registry expansion. Preserve operator state and the current mapping.

**Latest (2026-12-15, README visual layer and screenshots).**
Added badges, product/user-guide screenshots, public architecture/workflow SVGs and HTML/PDF guide links to the public README; architect README carries richer local-only design/architecture SVGs and interface expectations. Screenshots verified private-data-free.

**Open gap (GitHub Packages):** `@damilarelana/peerforge-adverge-research@9.10.117` could not be published locally because the OAuth token lacks `write:packages` and `workflow`; device-flow approval was not completed. Resume after `gh auth refresh -h github.com -s write:packages,read:packages`.

**Latest (2026-12-15, installed-deb UI/UX QA and UI copy sanitation).**
Verified installed packages through running UIs, route crawl, responsive breakpoints, and CLI smoke checks; fixed installed-UI wording (checkout scripts/paths, workspace settings, script-only hints) and refreshed packages/docs/tests/specs. Prior entry remains below.


**Latest (2026-12-15, public docs sanitization and architect-note removal).**
Public end-user docs/diagrams under the application tree were sanitized to the code-root application perspective (no local workspace/spec/owner-workspace scaffolding); the duplicate local architect-notes file was deleted; workspace-root architect README remains local-only. Boundary constraints recorded in workspace agent instructions. Guide/man/PDF/reference editions regenerated; full suites green.

**Prior (2026-12-15, code-root public tree correction).**
GitHub `main` now publishes only tracked files from `development/code` at repository root. Workspace-only `ci/`, `AGENTS.md`, `agents*.yaml`, `design/`, `production/`, `releases/`, `.gitignore`, `.pre-commit-hooks.yaml`, root README are excluded. Restored workspace-root `README.md` as the local-only architect reference; public `development/code/README.md` has code-root source instructions; copied `install.sh` into `development/code`; added `.gitattributes` excluding docs/vendor and marking Rust/Go detectable. Previous `README`/About entry is superseded.

**Prior (2026-12-15, public README + About metadata).**
Public `README.md` is end-user only; former architect README lives only at the local workspace root (not published); code-tree duplicate deleted. GitHub About description set. Internal README tests read the workspace-root architect README when present (local runs only) and skip on a clean clone. Language audit: Rust is reported by GitHub (35,571 bytes); no Go source exists in the repos.

**Prior (2026-12-15, data-location workspace binding implementation).**
Implemented the documented data-location model: `adverge/workspace.py`, shelf/upload routing, Settings workspace API/UI, marker/gitignore/guard, resolver-derived setup notes, tests; docs, guides, diagrams and spec complete copies synced. Full suite 3,759 passed, 5 skipped. Version 9.10.117; Release assets at `https://github.com/damilarelana/peerforge-adverge-research/releases/tag/v9.10.117`.

**Prior (2026-12-15, data-location synopsis and diagrams — docs only).**
Designer workspace binding documented (2026-12-15): **Settings → Data workspace → Open design workspace…** validates `<checkout>/design/data/work` and persists `~/.config/peerforge/workspace.json` (0600, `schema peerforge-workspace/1`, `mode design`, `design_workspace`); CLI `--workspace PATH` is a one-shot override. Precedence: `--workspace` > `workspace.json` mode=design > user mode; no account/admin login; invalid/unwritable path errors explicitly with no fallback. Curated corpus goes to `design/data/work`; runtime state stays outside; historical snapshots and seed promotion are explicit actions. Added Mermaid `classDiagram` `docs/diagrams/data-location-workspace-binding.mmd`; README/ARCHITECTURE/user-guide/UPLOAD_GUIDE/SVG synced. No code changed.
Case study added: the seven-source addition attempt and GUI write-layer test are in README/architecture/Guide/UPLOAD_GUIDE; still docs-only, no code changes.
Added the canonical data-location problem/solution/optimization breakdown to
`README.md`, `docs/ARCHITECTURE.md`, the user guide (EN + FR), and
`docs/UPLOAD_GUIDE.md`, with Mermaid `flowchart LR` and `sequenceDiagram`
sources in `docs/diagrams/` plus the user-guide SVG. No runtime code or path
changed; current gaps and planned optimization are recorded at the top of
`OPEN_GAPS.md`. Resume with the guide tests/checks listed there.

**Latest (2026-12-14, AutoSim refusal + publication closure).** A simulation
task with no ready AutoSim broker now refuses before dispatch
(`task_plan.refusal_for_executor/refusal`; `pipeline.entry` returns blocked
`AUTOSIM_UNAVAILABLE`; `pipeline_hook.pre_generate` returns halted
`autosim_unavailable`), covered by `tests/test_autosim_refusal.py` (4). GitHub
account settings verified closed: remote main commits attribute to the repository
owner's GitHub account and the public contribution calendar includes the five private
repos (3,193 total; 2026-12-14 level 2). Version 9.10.113; Release assets at
`https://github.com/damilarelana/peerforge-adverge-research/releases/tag/v9.10.113`.
Full suite 3,742 passed, 5 skipped. Installed QA
(`docs/qa/INSTALLED_DEB_QA_2026-12-15.md`): installed 9.10.113 service UI
verified light/dark cycle (`#0b1421` dark), Inter Variable 14px, dock 8/8 with
progressbar, primary button, 0 external origins, guide served at
`/docs/user-guide/` with the new **Theme, typography and the progress dock**
section in English and French (213 features).

**Prior (2026-12-15, Magnitude theme, fonts, buttons and progress dock).**
Audited `magnitudedev/magnitude` at commit `1d03f4e` (palette.ts, tailwind.css,
button.tsx, application-update.tsx, chat/activity.tsx) and adopted its slate/blue
dark palette (`#0b1421`/`#0f1826`/`#172131`/`#293548`, accent `#38bdf8`,
primary `#0ea5e9`), self-hosted Inter Variable + Martian Mono Variable
(`gui/frontend/fonts/`, SIL OFL, no remote font request), role sizes
10/12/13/14/16/21 on the unchanged shared ramp, and `.pf-btn` variants with
1px press/disabled/busy-spinner states. Composer settings/actions are separated
(`.pf-ask-controls`/`.pf-ask-actions`); Ask is the only filled blue button.
`gui/frontend/progress-dock.js` mounts at the bottom of the sticky viewport-height
rail and is page/view aware: segmented eight-stage pipeline progress on Ask and
Runs · Pipeline status (fed by `pf:research-state`, `pf:run-activity`, and one
status GET), upload/link progress on Curated sources, quiet destination · panel
labels elsewhere; `shell.js` emits `pf:view-change`, `rail-tiers.js` re-mounts
after rail rebuilds/locale changes, `sw.js` cache `peerforge-v2`, `.woff2` MIME
in `gui/backend/main.py`. Browser QA: `docs/qa/MAGNITUDE_THEME_QA_2026-12-15.md`
+ screenshots under `docs/qa/images/2026-12-15/` (30/30 destination×width cells
no overflow, dock visible, 0 console errors, 0 external resource origins, 1/8
live dock, 50% sources fill, French dock labels, light/dark cycle).
Full suite: **3,737 passed, 5 skipped**; spec copies resynced, archive
byte-identical. Version 9.10.111; Release assets uploaded at
`https://github.com/damilarelana/peerforge-adverge-research/releases/tag/v9.10.111`.
Resume with `python3 -m pytest -q` from `development/code` and re-read
`docs/design_system.md` §11 plus `docs/qa/MAGNITUDE_THEME_QA_2026-12-15.md`.

**Prior (2026-12-15, CI parked, release tool excluded, boot context).** Local
`.github/workflows/` moved to `ci/workflows/`; the root `ci` entry replaces
`.github` in `tests/test_root_surface.py` and the workflow pins resolve
`ci/workflows/`. External CI stays intentionally disabled. `scripts/release_assets.sh`
is removed from the `.deb` staging tree (maintainer-only, source checkout only)
and the publishing/setup notes say so. Local-llm boot context is in `README.md`
and `docs/ARCHITECTURE.md`: `local-llm.service` runs `local-llm boot` for the
engine on record (default `magnitude`); `magnitude-qwen4.service` and
`strata-qwen4.service` are installed disabled; `local-llm use` holds a flock on
`~/.local/share/local-llm/lock`. Version 9.10.110; Release assets uploaded at
`https://github.com/damilarelana/peerforge-adverge-research/releases/tag/v9.10.110`.
Suite: 3,728 passed, 5 skipped.

**Prior (2026-12-14, local engines).** Aligned Magnitude and Strata with the
local-llm briefs (`~/.local/share/local-llm/README.md`, `HARNESS-MAGNITUDE.md`,
`HARNESS-STRATA.md`): Magnitude `http://127.0.0.1:10100/inference/v1` (Qwen4
35B-A3B IQ2_S, 262,144 context), Strata `http://127.0.0.1:8080/v1`
(`qwen4-35b-a3b-compact`, 32,768), llama.cpp moved to 8081.
`scripts/local_engine.py` implements `local-llm use`/`ensure` before a session's
first request (30 min cache, exit 2 lock retry) plus the briefs' failure actions;
`adverge/inference/chat.py` calls it for engine endpoints. `scripts/gpu_lease.py`
marks 8080 and 10100 `heavy`. Version 9.10.109; Release assets uploaded:
`https://github.com/damilarelana/peerforge-adverge-research/releases/tag/v9.10.109`.
Suite: 3,728 passed, 5 skipped. External CI is intentionally not enabled: no
`.github/workflows/` on the published tree.

**Prior (2026-12-14, published).** Private repository:
`https://github.com/damilarelana/peerforge-adverge-research`.

History is the pre-publication backup (`~/Desktop/backup/software-apps`)
rewritten: 991 dated commits with private material removed and builder
paths/identities rewritten, plus one commit carrying this tree. Verified after
upload: remote tip equals local tip; 0 leaking blobs and 0 forbidden paths
anywhere in history (object-level scan, not the text scan).

The CI definitions ship under `ci/workflows/`; external CI is intentionally
disabled (no `.github/workflows/` on the published tree). Move that directory
back only if CI is later wanted and the token has the `workflow` scope.

Closed (2026-12-14): GitHub account settings verified — main commits resolve to
the repository owner's account and the public contribution calendar includes the private
repos (3,193 total; 2026-12-14 level 2), so verified email and "include private
contributions" are already satisfied.


**Latest (2026-12-13, question-gated claims).** `_pick_findings` now needs the
question: a source sharing no five-character stem with it is dropped
(`off_topic_dropped`), sentences inside a surviving source are ordered by overlap
first, and the report counts carry `relevance_gate` (`off` / `lexical` /
`fallback_no_overlap`). `select_claims` and the synthesis claim pass take the
same question, so prose cannot cite a claim the report dropped. This closes the
off-topic finding (the flycatcher study) recorded after live QA. Suite 3,693.
Version 9.10.104, built from a clean tree and installed: `BUILD_INFO.json`
`{"commit":"0f2a75f8","dirty":false}`, `.deb` sha256 `5980dad007df94ce…`, service
`active`, `:8593` 200. Proven on the installed code — the wave question against a
wave paper plus the flycatcher study yields `relevance_gate: lexical`,
`off_topic_dropped: 1`, `sources: ['wave']`. Completed runs keep the evidence
they recorded; the gate governs new selection.

**Prior (2026-12-13, boilerplate + clean stamps).** `clean_page_text()` in
`adverge/retrieval/adapters.py` strips reader/framework markers — render-host
component id, total loading time, render date, PDF size, view counts, `Has…`
flags — from fetched page text before it is stored, on both the search-result
and fetch paths. A marker is removed only when it carries a machine-shaped
value, so prose survives (see `tests/test_page_text_cleaning.py`, 6 tests).
Verified under the installed code on
`references/extracted/dsc-2eb03259caea262a.txt`: marker lines `1 -> 0`. Excerpts
stored before the change are left as recorded — a run records what it read.
Separately, rebuilt from the committed tree as **9.10.103**
(`BUILD_INFO.json` `dirty:false`), closing the dirty-stamp finding. Suite 3,688.

**Prior (2026-12-13, live QA on the installed apps).** Web `:8593` 200 and the
installed native window both render the same completed run (281 records, 4
providers). One quality defect found and recorded: the evidence pane shows
scraped page boilerplate (`Hostname: page-component-…`, `Has data issue: false`)
taken from the stored source excerpts; `report.md` is clean. Also recorded: the
released package was built from a dirty tree (`BUILD_INFO.json` `dirty: true`);
payload otherwise identical to the committed tree. Suites stay green.

**Prior (2026-12-13, portable scrub + cache gate).** The build scrub no longer
names a maintainer: roots derive from `$HOME`, the workspace holding the sibling
checkouts (`dirname` of the script's repo root), and a removable mount root when
the workspace lives on one. New: `check_docs.py` refuses a payload containing a
runtime cache (`.cache`, `__pycache__`, `.git`). Verified: the build script has
zero `/home/user` literals; rebuilt payload byte-identical apart from the commit
stamp; suite 3,682.

**Prior (2026-12-13, documentation packaging gate).** `scripts/check_docs.py`
runs on the staged payload beside `check_secrets.py` and refuses a build that
carries an internal document (`OPEN_GAPS.md`, `HANDOFF.md`, `ARCHITECTURE.md`,
`AGENTS.md`, `GEMINI.md`), a shipped document naming the build machine, or a
shipped documentation page that reaches off the machine. It found one real leak:
`docs/AUTOSIM_SERVICE.md` named `/home/<maintainer>`; it now says "the operator's
own home directory". Covered by `tests/test_doc_packaging.py` (8 tests). Policy:
`docs/ARCHITECTURE.md` → *Documentation packaging: what ships*.

**Artifact (2026-12-13, docs).** Published `releases/v9.10.100/` (sha256 `b0290cb628ddd09a…`, `RELEASE.json` names the commit) and installed `9.10.100`; `peerforge-adverge-research` active. Carries the doc set that describes the policy-seeded provider matrix (README section, ARCHITECTURE item 6 + `flowchart LR`, regenerated features.json / REFERENCE.md / reference.html / `peerforge.1` / USER-GUIDE.md / PDF). Spec complete copies resynced; live and archive byte-identical.

**Latest (2026-12-13, provider parity).** The policy fallback now covers every
repo that has the provider seam, not only this one: coding and supervisor got
`POLICY_FILE`, `policy_records()`, `effective_records()`, `effective_record()`
and `view_effective_records()`, and their consoles read the effective rows.
Job-search keeps its shipped `config/providers.local.yaml` overlay and study
keeps its own routing module, so neither needed the change. This repo also
gained `view_effective_records()` and its AutoSim agent picker now lists policy
providers instead of only saved records.

**Prior (2026-12-13, providers).** A fresh state no longer reports
`providers: 0 configured`. `provider_store.policy_records()` derives records
from the packaged `config/local_model_policy.json`, and `effective_records()`
merges them under saved records (a saved record wins by id; a cloud row is
included only when its key variable is set). Read paths use the effective
records, write paths keep `records()`/`record()` so a packaged default is not
overwritten. Status labels the rows `record_source: policy`; the console prints
`· policy default`. Evidence: no keys -> `configured: 4` (llamacpp, ollama,
strata, vllm); `NVIDIA_API_KEY` set adds `nvidia`; a saved `pi` mapping resolves
to `ollama` / `minicpm5-2b:q4` / `http://127.0.0.1:11434`. Version 9.10.98.

**Latest (2026-12-13, installed providers).** 9.10.98 is built, published
(`releases/v9.10.98/peerforge-adverge_9.10.98_amd64.deb`) and installed. The
installed service now reports 4 providers from the packaged policy and a real
UI-driven run completed (`records 281`). Resolution order is saved store ->
console config -> policy default, so an operator entry is never shadowed.

**Latest (2026-12-13, later).** Prompt understanding now asks the **workflow
model first** (`retrieval.query_understanding.use_workflow_model`, opt-in, 30 s
cap): the AC mode's own model classifies, the unchanged local chain is the
fallback, and every attempt is recorded with `harness: "workflow"`. The
classifier also answers a bounded **`executor`** (`research|simulation|code|
writing`); `task_plan.build` records it and, only for `simulation`, adds one
`autosim` step between routing and verification (`plan.autosim`), whose
availability is reported by the existing coverage probe. The plan now carries a
bounded copy of the understanding (`plan.task.brief`). Spec PART 493 (live +
archive, byte identical). Version 9.10.98.

**Latest (2026-12-13).** AutoSim's agent is now per-run: default `inherit`
(resolved from the workflow `pi` cell at run start and frozen into the run
record), or an explicit `pi:<provider>/<model>` pin that affects AutoSim only,
or `disabled`. `GET`/`POST /api/v3/autosim/agent`; discovery refuses with
`409 agent_unresolved`; unverified models need an explicit override. The
housekeeping/`auxiliary` model remains reverted. Spec (live + archive, byte
identical), README, guide editions and the man page were regenerated.

**Packages (2026-12-12, end of session).** All five sibling packages were
purged (`dpkg --purge`) and rebuilt, then **installed for live QA**: research
**9.10.89**, coding **9.10.73**, job-search **0.2.65**, supervisor **0.1.62**,
study **1.5.71** (`dpkg -i`, rc=0). The four rebuilt artifacts carry the
decision-model read fix (an off-vocabulary domain no longer discards the read).

**Research 9.10.90** is built and published from the routing-evidence pass
(`releases/v9.10.90/peerforge-adverge_9.10.90_amd64.deb`, 9,029,822 B,
`sha256 67a3fc08…`, `RELEASE.json` commit `2c696730`); the installed QA run
above used 9.10.89. The payload difference is the offline `routing_eval.py`
gold set, so installing 9.10.90 is optional until the next QA cycle:
`sudo dpkg -i releases/v9.10.90/peerforge-adverge_9.10.90_*.deb`. The rebuilt
window binary is the stripped profile (7.8 MB).

The resume point for this repository. Written for an agent with no memory of the

## Remaining open items (2026-12-12)

### Goal
Close what the master register still listed as open after the package and
final-output work, without inventing capability the code does not have.

### Done
- **§7 trust plane — the deployment act is measured.** The rebuilt packages are
  installed and their units carry
  `ExecStartPre=… verify_trust_plane.py --require-read-only` with
  `ProtectSystem=strict`: research, coding and job-search system units, and
  supervisor's user unit. The probe on each installed tree prints `READ_ONLY`,
  `0 writable`, rc=0 (`/usr/lib/peerforge` 25 declared; coding and job-search 18
  each). The three installed services are active on the new packages. Study has
  no installed app unit; its guarded unit is the documented `deploy/` example.
  Recorded in `OPEN_GAPS.md` §7.
- **145.3 routing evidence — expanded, not overclaimed.** The offline gold set
  grew from 11 to **15** cases by adding the four prompts observed in the live
  runs (algebraic proof, Lean theorem, spaced repetition, Python-vs-Lean). The
  deterministic floor passes **15/15**. `tests/test_routing_eval.py` pins the
  count and asserts those four ids stay measured. The absence of a
  human-labelled **online** evaluation is still stated as a limitation; the
  model is still a small model and nothing here claims general accuracy.

### Not changed, deliberately
- The 10-name `DOMAINS` vocabulary and the domain→source mapping are unchanged.
  The local model's `"math"` answer is demoted to `general` by the existing
  closed-vocabulary rule; adding a `math` domain would be a spec-free routing
  change, so it was left as the documented boundary.
- §8 provider attestation remains PARTIAL: it needs a provider-issued statement
  and key. No local check can supply that.

### How to resume
```bash
cd development/code
python3 -m adverge.retrieval.routing_eval        # 15/15, exit 0
python3 -m pytest -q tests/test_routing_eval.py
systemctl is-active peerforge-adverge-research peerforge-adverge-coding peerforge-adverge-job-search
```

## Rich final-output content (2026-12-12)

### Goal
The v9.10 specification names formatting, diagram and chart patterns for the
output documents. The reader rendered prose, tables, code and math but no
diagram, chart, stat card or timeline, so a generated answer could not look like
the specification's own documents.

### Done
- `gui/frontend/pf-doc-style.js`: fenced `mermaid`, `chart`/`lieflat`, `stats`
  and `timeline` parse into blocks; `> [!warning]` parses as a toned callout;
  `chartSvg()` draws bar, line, area, pie, donut, scatter and heatmap from a
  validated spec; the document engine renders each block (chart as SVG, mermaid
  as source + caption).
- `gui/frontend/research-workbench.js`: the reader renders the four block types;
  Mermaid lazy-loads `vendor/mermaid.min.js` on the first diagram; a failed
  diagram keeps its source. A paragraph carrying a fence is split so the prose
  keeps its citation pills.
- `adverge/retrieval/synthesize.py`: the prompt offers up to three blocks per
  section; `_rich_blocks()` accepts only a block that cites a known claim and
  introduces no number absent from the cited claims.
- `adverge/retrieval/report.py`: each block exports as its fence.
- Vendored `vendor/mermaid.min.js` + `mermaid.NOTICE`.
- CSP: `style-src 'self' 'unsafe-inline'` for the console (Mermaid's inline SVG
  style); `script-src` unchanged.
- Catalogue: `design/specs/archive/final_output_content_patterns_v1.md`.
- Guide: a "Charts, diagrams, stat cards and timelines" bullet; all editions
  regenerated (reference, PDF, Markdown, man, French).

### Measured
- Browser: bar chart SVG, 3 stat cards, 3 timeline rows, Mermaid flowchart and
  warn callout rendered at 1100 px; high-DPI crop shows clean chart lines and a
  readable legend.
- `tests/test_rich_output_blocks.py` (6), `tests/test_research_synthesis.py` (22).


### Installed live QA (2026-12-12)

Installed **9.10.89** from `releases/v9.10.89/`. The installed console at
`http://127.0.0.1:8593/` loaded the shipped reader and rendered, in one modal:

- **previous patterns** — Temml display math with its LaTeX source disclosure,
  Python code, Lean 4 with the English reading first and source behind a
  summary, a table and an inline SVG figure;
- **new patterns** — a line chart with a distinct legend, two stat cards, a
  two-step timeline, a Mermaid flowchart and a warn callout.

The installed document engine built **all 12** style × format combinations
(doctype, `@page`, grounding meta, chart SVG, no `<script>`), and the style pane
exposed the four design presets (Generic, Claude, GLM, Kimi),
Document/Poster/Slides, Print/Save as PDF,
Download .pptx, Download styled HTML and Open full preview. `/vendor/mermaid.min.js`
served **200, 3,572,661 bytes**; the page CSP is
`style-src 'self' 'unsafe-inline'`.

### Native window QA (2026-12-12)

Both shipped native surfaces were launched from the installed tree.

- **Tauri window** (1440x900) against the installed service `:8593`: printed
  `5 destinations from the contract`; the capture showed the composer, collapsed
  Options/Advanced, pipeline, terminal event log, inspector diagnostics and the
  status strip (`build 4bf5742+dirty · /usr/lib/peerforge`). The installed binary
  `sha256 899900e3…` (8,142,232 B) is byte-identical to the release build.
- **Tk navigation shell** (1440x900): `phase completed`, `round not measured`,
  `records 24`, `refutation done`, `sources 446`, `runtime idle`, five
  destinations, inspector and status row.

### Pending
- None for this change; the residual register is in `OPEN_GAPS.md`.

### Verify
    cd development/code
    python3 -m pytest -q tests/test_rich_output_blocks.py tests/test_research_synthesis.py
    python3 -m pytest -q
session that wrote it. Update it every session (`AGENTS.md`, rule 3).

## Performance pass (2026-12-12)

Goal: take the transferable part of the Ante teardown without splitting the
install package (P0 rejected: one package per app). Done and measured:

- **P1 window profile.** `native-gui/window/Cargo.toml` now sets `strip = true`,
  `lto = "thin"`, `codegen-units = 1`. `cargo build --release`: **13.3 MB ->
  7.8 MB** in 1 m 50 s; launched at 1440x900 against `:8593`, five destinations,
  composer, pipeline and inspector rendered.
- **P2 request compression.** `adverge/inference/chat.py` gzips a Messages
  protocol body above 16 KB for Anthropic, matched on the exact host and path.
  Other endpoints are byte-identical. Gate: `tests/test_chat_transport.py`.
- **P3 incremental replay.** `snapshot_from_events()` replays a log once and
  then reads only appended bytes; replacement/truncation resets, a half-written
  line waits for its newline. Same payload, no semantic change. 1.9 MB log:
  first poll 0.053 s, second 0.00005 s. Gate:
  `tests/test_runtime_surface.py` (three new cases).
- **P4 idle boundary.** Already implemented: SSE heartbeats every 15 s in both
  stream loops; the chat socket timeout is 90 s. No change.

**Package (done later).** The package was rebuilt and installed as **9.10.89**
(later in this file); the installed service and window were driven. Pooling
stays deliberately deferred: `urllib` is the only transport and it honours
proxies and redirects; replacing it would change both silently.

**Release 9.10.89.** Rebuilt, published and installed; full suite 3,643 passed,
11 skipped.

**2026-12-12 — first-user defaults + measured examples.** The composer's source
types now default to the server's `web, academic`, the summary states the other
defaults (prose, live), and the widening sources are unchecked. Inspector
placement/feed facts and the panel's compounding/measurements/cycle controls
are collapsed disclosures; Status, Health and Links stay visible. Two outputs built from the kit were rendered and
measured (`design/data/design-kit/examples/`, `QA.md`); QA caught and fixed the
hero art, three carousel overlaps and the nav tap height.

**2026-12-12 — design kit + status-strip noise.** Design tasks are detected and
carry a bounded skill block from `adverge/design_kit/` (credit: Koladele
Olaitan, free kit); the canonical archive is `design/data/design-kit/` with the
guide, both prompts, structured rules, the carousel template and a nine-version
site study. The status strip's operator diagnostics moved behind one
`Diagnostics` disclosure. Gates: `tests/test_design_kit.py`,
`tests/test_statusbar_diagnostics.py`, `tests/test_part358_vitals.py`.

The long-form programme brief is
`docs/handoffs/ADVERGE_MEDIA_CONJECTURE_HANDOFF.md`; the cross-repo register is
`docs/OPEN_GAPS.md`. This file is the short version and the current state.

The `## Mixed final-output content (2026-12-11)`, `## Formal code rendering
(2026-12-11)`, `## Checked-Lean evaluation (2026-12-11)`, `## Release 9.10.87
(2026-12-11)` and `## Local memory adoption (2026-12-11)` sections plus `## Latest session —
Run feedback and answer-first reader (2026-12-11)` are the current resume point. The
latter's `### Pending` list, the `## How to resume`, the `## AutoSim: complete in
research; coding mirrors it` section and the `## Latest session — document styles
and the docked preview` section are also current; the dated sections below are
the record.

## Real-provider run, native shell, package rebuild (2026-12-11)

**Goal.** Close the three items the prior handoff left open: a real model-backed
run, native-GUI QA, and a rebuilt package.

**Done.**

- DeepSeek is reachable at `https://api.deepseek.com/v1`; `/models` publishes
  `deepseek-flash` and `deepseek-v4-pro`; a direct completion answered `READY`.
  The routed harness record is `deepseek` / `deepseek-flash`.
- Real run `tasks/20261211T215509Z-explain-why-the-sum-of-two-odd-integers-`
  completed with `synthesis.status = ok`, `model = deepseek-flash`,
  `duration_ms = 12532`, `accepted = 4`. It also ran twice at the repo root
  (`20261211T213933Z…` extractive fallback, `20261211T214247Z…` model-written
  answer, 21.9 s).
- Ask→plan fixed: `defaults_plan` now accepts `source_types`, `depth`,
  `breadth` and `output_format`, and `ask_routes` passes them. Before this, the
  request carried `library` but the plan could carry the inferred web pair.
  Regression: `test_ask_writes_the_requests_source_types_into_the_default_plan`.
- Native shell QA: `DISPLAY=:0 python3 native-gui/native_shell.py` opened a
  1280×688 window reading phase completed, records 544, refutation done,
  sources 442, runtime idle, with all five destinations and the inspector.
- Package: `releases/work/peerforge-adverge_9.10.87_amd64.deb` (8.3 MB,
  `sha256 ac8e7c85…`), published to `releases/v9.10.87/` with `RELEASE.json`
  commit `9872caa`; `sha256sum -c` passes. Installed.
- Full suite after the plan fix and generated-guide/spec resync:
  **3613 passed, 5 skipped**. Control plane check is run before commit.

**Library-only retrieval — CLOSED.** The proof note was retrieved but ranked
neutrally; `CuratedAdapter` now carries term overlap in `SourceRecord.rerank`.
`tests/test_curated_ranking.py` pins the order. Live run
`20261211T221443Z-explain-why-the-sum-of-two-odd-integers-` opens with the
algebraic proof and cites the matching note (`synthesis ok`, 7.6 s).

**Tauri window — verified.** `cargo build` succeeded; the window opened at
1440×900, printed `5 destinations from the contract`, and hosted the console.
`cargo build --release` finished in 23 s; the release binary opened at 1440×900
and hosted the live console. The 8.3 MB package carries it.

**Package install — completed.** `pkexec` authenticated once and ran
`dpkg --purge` then `dpkg -i`; both returned **0**. All five packages are `ii`.
The installed window is byte-identical to the release binary
(`sha256 8fa08154…`). The research, coding and job-search services restarted on
the new packages at 23:36:52–23:36:54; job-search reports `0.2.60`.

**Installed live QA.** The installed `:8593` service rendered the Research
composer, pipeline and inspector. The installed
`/usr/lib/peerforge/bin/peerforge-window` hosted it in a 1440×900 window with
`5 destinations from the contract`; footer `9872caa · /usr/lib/peerforge`.

**Full installed audit.** All five installed UIs pass at 1440 and 375 with no
console errors or horizontal overflow; the six research routes pass the
375/768/1440 breakpoint gate. One overlap — the long state badge over
`COLLAPSE` at 375 — was fixed and verified on the installed page. The installed
Tauri window was relaunched at 1440×900 against `:8593`: five destinations,
eight pipeline stages, composer and inspector, badge clear of `COLLAPSE`.
**Open:**
the installed service has no `agents.yaml` under `/var/lib/peerforge`
(`agents_declared = 0`), so it cannot spawn a research harness until the
registry is added.

**Native scope.** Only research has a native GUI. Coding has native Rust
libraries/CLIs, not a GUI; the other three are web/server surfaces.

## Checked-Lean evaluation (2026-12-11)

Not applicable as a checker: research has no Lean statement. Its checked-state is
already `grounded` / `contradicted` / `unverified` with the entailment judge as
the checker, so the checked-Lean pattern is present without a Lean dependency.
The IR Tool is not installed. A Lean fence that a report carries is rendered as
labelled source (see below), but no English gloss is claimed.

## Mixed final-output content (2026-12-11)

`PFDocStyle` and the final modal render `card` blocks recursively and `math`
blocks through the vendored Temml MathML renderer. A Markdown ` ```math ` fence
becomes a math block; the LaTeX source stays in a closed summary.

`tasks/<id>/lean_ir_map.json` maps a formal artifact path to a readings page;
`adverge/lean_ir_client.py` attaches the page text as `gloss` only to that path.
No mapping or a service outage leaves the source.

**Evidence.** Browser document render: 2 cards, 1 MathML node, Lean gloss
visible, Lean/LaTeX sources closed. Full suite is re-run after this change.

## Formal code rendering (2026-12-11)

**Done.** `PFDocStyle` and the final-output modal label formal code: `lean` →
Lean 4, `coq`/`v` → Coq, `isabelle`/`thy` → Isabelle, `agda` → Agda,
`smt2`/`smt` → SMT-LIB, `tla`/`tlaplus` → TLA+. The label appears above the
source in the reader, the final modal and the generated print edition. A formal
artifact the run wrote is read into the payload (64 KiB/8-file bounds) and shown
below the report. This is rendering, not translation; no English gloss or proof
pass is claimed. When an English reading is present it leads and the source is
behind a summary.

**Evidence.** `tests/test_doc_style.py` + `tests/test_final_output_inline_content.py`
→ **20 passed, 1 skipped**; browser document render shows
`data-lang-label="Lean 4"`.

## Release 9.10.87 (2026-12-11)

`bash scripts/build_deb.sh` and `bash scripts/release_deb.sh --no-build`
produced `releases/v9.10.87/peerforge-adverge_9.10.87_amd64.deb` (8.2 MB) from
commit `9872caa`; rebuilt 2026-12-11 (`sha256 ac8e7c85…`);
`sha256sum -c` passes. The package was not installed.

## Local memory adoption (2026-12-11)

**Adopted from deja-vu, not the binary.** `adverge/memory/MEMORY_INDEX.yaml`
holds curated notes, read by the agent at session start through `AGENTS.md`.
There is no runtime prompt injection: the live specification removed externalized
memory as runtime injection (§4.2), and the sequential step-one prompt is pinned
verbatim. The adopt/reject table is `docs/LOCAL_MEMORY.md`.

**Rejected:** the Go binary, 53-harness transcript indexing, runtime injection,
MCP/auto-recall hooks, SSH sync, blame/restore/TUI/stats. The index is the
operator/agent's memory, not a prompt hook; no sealed file changed.

**Verification.** The index parses with an `id` and `text` per entry; the full
suite is green with no prompt change.

## Latest session — Run feedback and answer-first reader (2026-12-11)

### Goal

The operator's report: a click on **Approve and run** produced no visible sign
that anything was running; a later submit said a run was already active with no
way to see it; the final output read like the console's own log (screenshots of
the panes, raw Markdown, identity/error rows, thinking traces); and the UI
surfaced too many metrics. The work makes the click's evidence visible in the
same frame and makes the final reader an answer.

### Tasks completed

- **Run activity strip.** `gui/frontend/index.html` carries
  `[data-role="ask-activity"]` directly under the form; `ask-composer.js` paints
  it from the `202` receipt and the status poll, repaints the pipeline from the
  same status answer (`AdvergeResearchPipeline.fromPayload`), dispatches
  `pf:research-state`, and ticks elapsed once a second. A `409 run_active`
  names the holding task and offers **Follow this run**.
- **Answer-first final reader.** `research-workbench.js`: a text answer wins
  over a self-contained HTML deliverable when both exist; the deliverable is a
  closed disclosure; a synthesis-less Markdown report is rendered through
  `PFDocStyle.markdownBlocks` with provenance as small print, not a `<pre>`;
  source route, task plan and artifact suggestions move into **Run details and
  diagnostics**. The route's HTML branch now carries the report's
  `markdown`/`synthesis`/`question` beside the deliverable, so the client can
  prefer the answer even when an HTML file exists. The Library report reader
  (`panels.js`) uses the same block renderer and separates provenance, so
  reading a saved report is no longer a `<pre>` dump.
- **Metric diet.** Header vitals keep phase/round/records/refutation; pipeline
  telemetry is a closed **Run telemetry** disclosure; report Markdown omits
  identity `title_mismatch` rows and folds repeated research gaps into one
  counted row.
- **Measured browser drive.** 2026-12-11, Chromium against `:8600`: after
  **Approve and run** the strip read `Searching · fake-run-1`,
  `2/4 stages · Adversarial refutation`, `01:05`; the pipeline read `LIVE` and
  `2/4 · Adversarial refutation running`. A forced `409 run_active` became
  `Searching · busy-run-9`, `1/2 stages · Literature review`, `00:12`. The final
  reader had `.pf-final-article`, no `.pf-final-markdown`, and closed
  diagnostics. At 375 px `scrollWidth == clientWidth == 375`.
- **Thinking traces removed.** `adverge/retrieval/synthesize.py` strips
  `<thinking>`/`<analysis>` blocks, fenced `thinking` blocks and labelled trace
  lines before parsing and validation; the report cannot publish a model's
  internal plan as an answer.
- **Settings breakpoint fix.** The provider-record table now sits in
  `.pf-rec-scroll`; `.pf-set-page`, `.pf-set-section` and `.pf-set-row` use
  shrinkable tracks and 2-column rows at ≤900 px. `qa_console_breakpoints.py`
  passes all six console routes at 375/768/1440; `qa_guide_breakpoints.py`
  passes both guides.
- **Tests.** `python3 -m pytest -q tests/test_part365_composer.py
  tests/test_part373_research_workbench.py tests/test_part358_vitals.py
  tests/test_claim_state_rates.py tests/test_part385_pipeline.py`
  → **166 passed, 1 skipped**; the full suite after the spec resync and
  guide regeneration → **3600 passed, 5 skipped**.
- **Docs.** README, ARCHITECTURE, `docs/research_workbench.md`, user-guide source
  plus generated Markdown/PDF/French/man, OPEN_GAPS, this file.

### Tasks in progress

None. The tree is clean after the commit.

### Tasks pending

**Resolved since (2026-12-12):** items 1 and 2 — a real DeepSeek-backed run
completed (`synthesis.status = ok`) and 9.10.89 is built, installed and driven.
Still standing from this historical list:

3. The pre-fix task `20261207T094544Z-…` still has old report Markdown; a new run
   exercises the cleaner renderer end to end.
4. The sibling repos (job-search, supervisor-prep, study-prep, coding) carry
   their own measured receipts from this pass; verify them in their HANDOFF.

### How to resume

```sh
cd development/code
python3 -m pytest -q tests/test_part365_composer.py tests/test_part373_research_workbench.py tests/test_part358_vitals.py tests/test_claim_state_rates.py
python3 scripts/stage_production.py --check
python3 -c 'from gui.backend.main import serve; serve(port=8600)' &
# open http://127.0.0.1:8600/research, submit a prompt, approve the plan
```

Read, in this order: `gui/frontend/ask-composer.js` (`paintRunFromStatus`,
`activityForRefusal`), `gui/frontend/research-workbench.js` (`openFinal`,
markdown fallback), `gui/frontend/pipeline.js` (`renderTerminal`), then
`docs/research_workbench.md`. Traps: the strip is fed by the composer's own
answers, not a new stream; a terminal phase must not present a final artifact
early; the Markdown fallback is for runs with no accepted synthesis, not a
replacement for the structured synthesis.

## Prior session — Handoff assurance policy (2026-12-10)

### Goal

Settle the context for future handoff-grade work before any implementation:
when a generated output deserves a PRD, when it does not, and how to keep the
new assurance layer from weakening the verification already in place. The
trigger was the five-way QA/PRD/spec audit, which found real defects but would
become noise if applied to every script.

### Tasks completed

- Wrote `design/prd/HANDOFF_ASSURANCE_PLAN.md`: strong pre-code PRD, partial
  post-code audit (not a second PRD), none for scripts/no-consumer outputs.
- Added the “additive, never substitutive” rule: the overlay cannot waive,
  replace or downgrade any existing check, including sub-output/sub-agent
  checks.
- Linked the plan from the PRD as **planned, not implemented**, and registered
  it as OPEN in `docs/OPEN_GAPS.md`.
- No production code, no new flag, no new mode, no `.deb`.

### Tasks in progress

None. This is a documentation/design session.

### Tasks pending

None for handoff. Research has no handoff implementation and the plan excludes
reports/evidence outputs; reuse the coding pilot only if a **maintained code
artifact** with a named consumer appears. **Installed:** `peerforge-adverge` 9.10.87 rebuilt from `b637d0e` and installed 2026-12-11; `releases/work/peerforge-adverge_9.10.87_*.deb`, sha256 `92cf3fb40085002185a050eb59d08808fdc3ffa6d54e58df9d66c11f16d91727`.

### How to resume

Read `design/prd/HANDOFF_ASSURANCE_PLAN.md` first, then PRD §10.1 and
`docs/OPEN_GAPS.md`. There is **no** `handoff` flag or audit script yet; do not
claim one exists. The existing verification stack remains mandatory regardless
of tier.

## Latest session — Agent-Executable PRD and staged manual QA (2026-12-10)

### Goal

Write a per-repo PRD that an agent can execute without guessing, then use it to
run the manual QA the repository's `AGENTS.md` requires from a staged copy. The
PRD is also the reproduction contract for this repository; the spec remains the
behavioural authority.

### Tasks completed

- Authored `design/prd/AGENT_EXECUTABLE_PRD.md`: protocol, scope, task/API/
  report contracts, UI state matrix, budgets, negative constraints, Gherkin,
  scorecard, milestones, reproduction and gap register.
- Ran `scripts/stage_production.py --check`: 595 code files, 0 data files,
  `problems: []`.
- Drove the staged console: `/research`, `/runs`, `/library`, `/observatory`,
  `/settings`, `/docs/user-guide/` all 200 at 1440; API status/modes 200;
  malformed ask 400; unknown task 404; seeded final-output reader 200; native
  WebKit print 4 pages A4.
- Fixed diagnostics now declare `declared:true, measured:false`; `tests/test_declared_diagnostics.py` covers all nine.
- The `stages_completed` fallback is explicit and covered by `tests/test_task_plan.py`.
- Full suite: **3594 passed / 5 skipped**.
- **Fix pass 2026-12-10:** `qa_console_breakpoints.py` now passes all six console routes at 375/768/1440 and `qa_guide_breakpoints.py` passes both guides; the live spec's complete copies of `README.md` and `gui/frontend/style.css` were resynced and the archive is byte-identical.

### Tasks in progress

None.

### Tasks pending

- **Installed:** `peerforge-adverge` 9.10.87 rebuilt from `b637d0e` and installed 2026-12-11; `releases/work/peerforge-adverge_9.10.87_*.deb`, sha256 `92cf3fb40085002185a050eb59d08808fdc3ffa6d54e58df9d66c11f16d91727`.

### How to resume

Read `design/prd/AGENT_EXECUTABLE_PRD.md` first, then this file and
`docs/OPEN_GAPS.md`. Run `cd development/code && python3 -m pytest -q`; stage
with `python3 scripts/stage_production.py --check`; start the staged server with
`python3 -c 'from gui.backend.main import serve; serve(port=8600)'`. Both guide and console breakpoint scripts are the narrow-layout gate.

## Latest session — task plan, ArtCraft, SNU and the optimization profile (2026-12-10)

### Goal

The task route described what the prompt meant but not the work the run would do.
This session turned it into a tracked plan, named the skills/tools/services each
step needs, measured the installed pool, and put the locally installed ArtCraft
deterministic suite to work. It also added SNU and the Optimization Bootcamp
profile signal to research's search/matching inputs.

### Tasks completed

| task | evidence |
|---|---|
| plan engine | `adverge/task_plan.py`: ordered steps from the route, required skills/tools/services, measured catalog (`adverge/task_catalog.json`), coverage, evidence-bound tracking; `tasks/<id>/task_plan.json` + `result["task_plan"]` |
| tracking rules | a stage uses a recorded per-stage ledger when present, else `stages_completed`; `verify` only after a verifier ran; skills of completed steps are used, tools/services only on their own result; `not_observed` is named |
| ArtCraft adapter | `adverge/artcraft.py`: 17 apps measured; PdfCraft allowlisted verbs with roots; stdio MCP `tools/list`/`tools/call` |
| ArtCraft CLI | `scripts/artcraft.py`: probe, info, text, check, audit, render, combine, tools, call |
| PDF generation and verification | WordCraft converts the final Markdown to PDF; PdfCraft `info` + `check` verifies it. Measured 25-page user guide and MCP `doc_open` |
| reader surface | shared canvas **Plan** tab; research route-details block; `qa_task_plan_pane.py` pass |
| SNU / profile | The plan is wired into this reader; the optimization/SNU slices are in the sibling repos that own them. |
| full suite | **3594 passed / 5 skipped** |
| docs | README, user-guide source + generated Markdown/PDF/man, architecture, decision record, Mermaid `flowchart` + ASCII twin, OPEN_GAPS, HANDOFF |

### In progress

None. The tree is clean and the suite is green.

### Pending

1. None from this pass. DesignCraft/DeckCraft/VectorCraft remain explicit-call tools; WordCraft and PdfCraft are automatic. A `.deb` release/install is a separate explicit action, not an open defect.

### How to resume

```sh
cd development/code
python3 -m pytest -q tests/test_task_plan.py tests/test_artcraft.py
python3 scripts/task_plan.py show tasks/<id>
python3 scripts/artcraft.py probe
python3 scripts/artcraft.py info docs/user-guide/user-guide.pdf --read-root .
python3 scripts/qa_task_plan_pane.py        # canvas products
python3 -m pytest -q                        # 3594 passed / 5 skipped
```

Read, in this order: `design/specs/archive/task_understanding_and_artcraft_v1.md`,
`adverge/task_plan.py`, `adverge/task_catalog.json`, `adverge/artcraft.py`, the
orchestrator's task-plan block, and the reader's Plan tab. Traps: the plan is
evidence, not a gate; a declared-but-absent provider must stay a missing row; a
completed mode is not proof that `verify` ran; ArtCraft processes are one-call
and terminated; paths are confined to the roots given.

## Latest session — one-sheet poster fit and the reader readout (2026-12-10)

### Goal

A long report printed as an A2 poster spilled to a second sheet; the reader
warned but did not fix it. This session made the poster fit one sheet, then
used the remaining product consoles to drive their final-output readers and
find whatever the isolated pane QA could not see.

### Tasks completed

| task | evidence |
|---|---|
| measured poster fit | `gui/frontend/pf-doc-style.js`: `posterFitFor(estimate)` seeds `--poster-fit` (calibrated 0.80, target 564 mm), the pane binary-searches the largest fit that keeps `article.scrollHeight <= page` (floor 0.55), and the status names the measured scale |
| poster geometry | `tests/test_doc_style.py` → 13 passed + 1 skipped; long fixture `fit 0.863`; 400-paragraph poster clamps at `0.55` with the dense warning; short poster no fit style |
| real print path | `python3 scripts/qa_doc_styles.py --out /tmp/qa-fit5` → 12/12 PDFs, **every poster 1 page** (baseline was 4/4 at 2 pages) |
| pane QA | `scripts/qa_doc_style_pane.py` now also drives the pane direct through `PFDocStyle.createPane` when the product has no shared canvas (research's case); asserts `0 < fit < 1` and `height <= page` |
| supervisor reader drive | staged tree `:9189`, seeded completed run; **View final output → Preview → Poster** → `fit 0.830`, one A2 sheet |
| study reader drive | staged Express + rebuilt client `:9192`, seeded task; `fit 0.619`, one A2 sheet |
| job-search asset bug | its console asked for `/pf-doc-style.js`/`.css`; the server served neither (404), so Preview never rendered. Routes added, `tests/test_final_output_canvas.py` pins the assets the shell names |
| **job-search carries the report** | `_report_row` returns the newest result `.md` as the leading `run-report` row; the re-drive showed 17 cards and **fit 0.662**, one A2 sheet |
| **native print path** | `scripts/qa_native_print.py`: WebKitGTK printed the document through `WebKit2.PrintOperation` to a **4-page A4 PDF**, title present (`pdfinfo` 595 x 842 pts) |
| **image embedding** | `buildPptx` embeds a data-URL image and pane-fetched bytes as `ppt/media/image1.png`; video/animation/SVG remain named. `tests/test_doc_style.py` checks both byte sources and python-pptx finds the picture |
| spec + docs | decision record sequence diagram and poster rows updated; README, user-guide source, generated Markdown/PDF/man, spec complete-copy resynced (README/ARCHITECTURE) and archive byte-identical |
| full suite | **3576 passed / 5 skipped** |

### In progress

None. The tree is clean and the suite is green.

### Pending

1. Keep the style presets honest; no vendor style guide exists to re-ground them.
2. Audio/video/SVG embedding in `.pptx`: images are embedded; the other media stay named unless a real deck needs them.
3. Rebuild and install the `.deb` only if a release is wanted; this pass is source-only.

### How to resume

```sh
cd development/code
python3 -m pytest -q tests/test_doc_style.py
python3 scripts/qa_doc_styles.py --out /tmp/qa-doc-styles
python3 scripts/qa_doc_style_pane.py
python3 scripts/qa_native_print.py --out /tmp/qa-native-print
python3 -m pytest -q                      # 3576 passed / 5 skipped
```

Read, in this order: `design/specs/archive/document_style_and_ui_adoption_v1.md`
(sections 5.2, 7, 9.3 and 11), `gui/frontend/pf-doc-style.js`
(`posterFitFor`, `fitPoster`, `measure`), and the poster rows in
`docs/OPEN_GAPS.md`. Traps: the builder's estimate is deliberately high and
multiplied by 0.80 before the linear fit; the pane measures at 1 first so it
can *raise* a conservatively fitted poster; the fit is inline on the article so
a downloaded styled HTML keeps it; the 400-paragraph floor is 0.55 and must
stay legible; the QA's long fixture is what keeps the 12/12 poster assertion
honest.

## Latest session — document styles and the docked preview (2026-12-10)

> **Superseded in part.** The poster-stress item, the console drives, native
> print and image embedding were closed by the second-pass section above;
> audio/video/SVG `.pptx` media, the presets and the `.deb` still stand.

### Goal

The final-output reader could save Markdown/HTML/JSON and print, but every
product printed the same plain reader. The request was a GLM/Kimi-style side
view: four vendor-shaped design presets (generic, Claude, GLM, Kimi) across
three formats (A4 document, A2 poster, 16:9 slides), with Save/Print/PDF as
menus and a preview before anything is saved. The design constraint was the
product's own **one-overlay** canon, so the preview is a pane inside the
existing final-output dialog, not a second modal. The presets are design
tokens, not vendor harnesses: Claude is an observed design preset; GLM and Kimi
are inferred design presets; Generic is authored. The decision record is
`design/specs/archive/document_style_and_ui_adoption_v1.md`.

### Tasks completed

| task | evidence |
|---|---|
| shared engine `pf-doc-style.{js,css}` | 4 styles × 3 formats; safe markdown, `safeUrl`, SVG sanitiser, WCAG-checked tokens, CSS `@page` page numbers |
| research modal integration | **Styles** action, `researchBlocks`, docked pane, destroyed on close |
| editable `.pptx` | stdlib ZIP + OpenXML; text editable, media named and warned |
| tests | `tests/test_doc_style.py` + `tests/doc_style_harness.mjs`; 10 passed + 1 skipped (11 with python-pptx) in every repo |
| live QA | `scripts/qa_doc_styles.py` 12/12 PDFs; `scripts/qa_doc_style_pane.py` pass in all four shared-canvas products; research modal driven live |
| docs | README, user guide source + generated Markdown/PDF, man page, Mermaid `flowchart` + ASCII twin, decision record |
| full suite | **3573 passed / 5 skipped** |
| audit | purge audit 0; control-plane manifest PASS after reseal |

### In progress

None. The tree is clean and every suite is green.

### Pending

1. Drive the native-shell print path (the browser path is measured).
2. Embed media in the `.pptx` if a real deck needs it; the current warning is explicit.
3. Curate poster content or add a measured auto-fit for one-sheet posters.
4. Drive supervisor, job-search and study through their final-output modal (research's modal was driven live; coding's live console was driven for the CSP).
5. Keep the style presets honest: update the grounding label if a vendor publishes a guide.
6. Rebuild and install the `.deb` only if a release is wanted; this pass is source-only and the installed package predates it.

### How to resume

```sh
cd development/code
python3 -m pytest -q tests/test_doc_style.py
PYTHONPATH=/tmp/pptxlib python3 -m pytest -q tests/test_doc_style.py
python3 scripts/qa_doc_styles.py --out /tmp/qa-doc-styles
python3 scripts/qa_doc_style_pane.py
```

Read, in this order: `design/specs/archive/document_style_and_ui_adoption_v1.md`,
`gui/frontend/pf-doc-style.js`, `research-workbench.js`, and the user-guide
final-output section. Traps: the pane is not a modal (do not add a second
overlay); the style engine's `@page` sizes are explicit mm (the A2 keyword
falls back to Letter in Chromium); the vendor audit exemptions are exact paths,
not directories; the `.pptx` writer does not embed media.

## Goal and motivation

Research is the primary product of the workspace: a local-first research
console (web + native Tk + CLI) that runs multi-agent "AC" pipelines over a
library corpus and produces a cited report. The repository also carries the
cross-repo register, because it is where the four-root layout was designed.

The four-root layout exists so that a reader can tell a **specification** from
**source** from a **staged build** from a **released artifact** by looking at one
directory name, and so that a test run cannot fabricate the old tree.

## Tasks completed

| task | evidence |
|---|---|
| four-root layout, link-free | root is `design/ development/ production/ releases/` + `.git .github .gitignore README.md` and the four spec-pinned files |
| suite harness beside the suite | `cd development/code && pytest` → **3497 passed / 4 skipped** (2026-12-09, after the efficiency/program-artifact pass) |
| spec amendment for the twelve frozen test copies | thirteen complete copies re-mirrored in the live and archive specs (295 214 → 295 143 lines); archive identity holds |
| root de-coupled from application paths | `tests/test_root_surface.py`, 7 gates |
| five tools that still named the app tree from the checkout | `9f18eec` — `make_icons`, `build_multinli_fixture`, `eval_span_band`, `multinli_human_iaa`, `export_nav_contract` |
| control plane resealed | `--check` PASS, 25 files, anchor head |
| package rebuilt after the last change | `releases/work/peerforge-adverge_9.10.87_*.deb` built 2026-12-11 from `b637d0e`; sha256 `92cf3fb40085002185a050eb59d08808fdc3ffa6d54e58df9d66c11f16d91727`; **installed** 2026-12-10 |
| 9.10.86 package (native print fix) | `releases/v9.10.86/peerforge-adverge_9.10.86_amd64.deb` built 2026-12-09 from `a5bac1a`; sha256 `4b6f27073e6add1eb1b1f14c`; 13.9 MB window binary included; superseded |
| **9.10.87 installed with the AutoSim runtime** | final `releases/v9.10.87/…` sha256 `7da12268…`, built from `fd9258e`; installed; `/opt/peerforge-autosim` READY; broker active; `doctor --agent` live; one real run completed (V1, val RMSE 1.43e-8) |
| P2/P3 in the trio | job-search `b7b5eb2` (v0.2.50), supervisor `601a54b` (v0.1.46), study `e3758f9c` (v1.5.54); one seam decision each, recorded in §142.2 and in each repo's register |
| loopback key UX audit | one row per console, §142.6; no console grew a second credential |
| P4 derivation **and data** | `adverge/hardware_envelope.py` + `adverge/hardware_recipe_table.json` + 32 tests: $/M is derived from $/h × measured throughput, a self-supplied $/M is refused, a $0/h row is legal only under `marginal-energy`, `--validate`/`--probe`/`--template`/`--run-cost` ship. The six reference rows are transcribed from `hanxiao/low-budget-high-performance` `catalog.json` @ `1a9add0` (measured 2026-12-01..05); the RTX PRO 6000 ids are corrected to ×¼/×½/×1; the derived value carries `"unit": "output-token"` |
| Magnitude pattern slice | `design/specs/archive/magnitude_pattern_adoption_v1.md` + `docs/diagrams/hardware_envelope.mmd`: the six rows are a read-only Hardware envelope on Connections; `present()` is the only projection, unknown is not zero, no key value | `tests/test_hardware_envelope.py` (32), `tests/test_connections_routes.py` |
| **Magnitude interaction/state slice** (2026-12-08) | in-DOM dialogs replace every native confirm/alert/prompt; `adverge/run_contract.py` + `/api/v3/run-contract`; skeleton geometry on the hardware table | zero-native-dialog UI test, `tests/test_run_contract.py` |
| P6 context spill | `adverge/runner/context_spill.py` + `scripts/context_measurement.py` + 10 tests; threshold 0.70, first spill at 70.7% vs 85.0% (§142.3) |
| AutoSim broker + task handoff (2026-12-09) | `adverge/autosim_service.py`, `adverge/autosim_task.py`, `scripts/autosim_service.py`, `scripts/autosim_task.py` — loopback, token-gated, no auto-run; 10 tests |
| **AutoSim console seam** (2026-12-09) | `adverge/autosim_client.py` (availability vs readiness, token resolution, app names under a root, no token in a payload), `gui/backend/autosim_routes.py` (4 routes) and the Program discovery card on Connections; 47 tests (+ broker 6, task 4, provision 12 = 71) |
| **AutoSim system runtime** (2026-12-09) | `scripts/autosim_provision.py` (`--check/--plan/--install/--verify`, no download), `config/autosim_runtime.json` pins, `packaging/systemd/peerforge-autosim.service` (disabled, `ConditionPathExists`), deb + prerm wiring; 12 tests |
| **AutoSim live QA** (2026-12-09) | staged tree, fake runtime: status → discover → viewer → handoff → Library render → second-write refusal → path refusal; Chrome screenshot; the token never crossed a payload (20 checks) |

| **Manual QA across the five repositories** (2026-12-08) | Library reads the report (`POST /api/v3/research/reports`, `tests/test_research_reports.py`), with a client-side filter and a Refresh control; the header run word and the vitals phase follow `pf:run-state`, the AC-mode select is capped, the Guide has a back link, and `--pf-fs-small` is the canonical 12 px. Driven: five web pages, theme, locale, palette, the Tauri window, a 4-minute solo run (7 126 B report) and the reader. Details and the closed/withdrawn items are §143.3 |

**AutoSim closed (2026-12-12).** The operator approved one metered run. It
completed: `run-732364f9`, `damped_wave`, 1 iteration, **val RMSE 1.916e-8**
(persistence 0.3574), V1 solved at iteration 1, 551 s total. Viewer
`http://127.0.0.1:8780/`; handoff wrote task `autosim-run-732364f9` and
`POST /api/v3/research/final-output` renders it (`external_handoff`, no model
call). The broker is enabled and **active** on this host (it still ships
disabled by default).

Doing it found a real packaging defect, now fixed: the broker died with
`226/NAMESPACE` because `ReadWritePaths=/var/lib/peerforge/autosim/apps` named a
directory nothing created. `packaging/deb/postinst` now creates it (0750
`peerforge`). Seeding the example app needs
`autosim example copy … && python autosim/tools/stage_damped_wave.py autosim/data`
in that tree, because `--stage` requires a recorded `setup` interpreter while the
packaged `/opt/peerforge-autosim/python` already carries numpy 2.5.5 + h5py
3.16.0.

## Program artifact readiness (2026-12-09)

**Completed.** `adverge/program_artifact.py` and `scripts/program_artifact.py`
validate a readable program/simulation artifact — source hash/entrypoint,
equation-to-line ranges, unit-labelled parameters, assumptions, held-out split,
baseline/test metrics, lineage and declared execution evidence — without ever
executing or importing the candidate. 10 tests; no runtime path, route or UI
change. The final canvas already renders code/table/text; the receipt is a
sidecar. Decision record: `design/specs/archive/program_artifact_adoption_v1.md`;
contract: `docs/PROGRAM_ARTIFACT.md`.

**Pending.** None. AutoSim's program-search loop, candidate execution and
sandbox are rejected in the record: there are no physical datasets, no trusted
evaluator holding hidden targets and no kernel sandbox. They were not copied.

**Verify.** `cd development/code && python3 -m pytest -q tests/test_program_artifact.py`
and `python3 scripts/program_artifact.py validate artifacts/<id> --require-ready`.
The current full suite is **3497 passed / 4 skipped**.


## Efficiency gate (2026-12-09)

**Completed.** `adverge/efficiency_receipt.py` and `scripts/efficiency_receipt.py` read the existing
call ledger, result, final output and quality verdict; they write `efficiency.json`
only on request and compare a candidate with a baseline behind a quality gate.
8 tests; no runtime import, route or UI change. Decision record:
`design/specs/archive/efficiency_gate_adoption_v1.md`; contract: `docs/EFFICIENCY_GATE.md`.

**Pending.** None. The source's Tool Search/PTC, prefix-cache, compaction,
coordinator, perception, skills/plugins and model-pairing mechanisms are rejected
in the record because this repository has no matching surface; they were not copied.

**Verify.** `cd development/code && python3 -m pytest -q tests/test_efficiency_receipt.py`
and `python3 scripts/efficiency_receipt.py tasks/<id> [--baseline tasks/<other>]`.
The current full suite is **3497 passed / 4 skipped**.


## Installed-package QA (2026-12-09)

Installed `peerforge-adverge` **9.10.86**: service active on
`http://127.0.0.1:8593/` (HTTP 200), native Tauri window titled
`PeerForge Adverge`. No packaging defect observed. AutoSim runtime/service is
not in this package and remains a separate build task.

## AutoSim: complete in research; coding mirrors it (2026-12-09)

**Decision: option A**, the system broker under `peerforge`. The installed
console cannot traverse `/home/user` (0750), so a user broker (B) would ship a
button the installed service can never use. The decision record, the rejected
alternatives and the safety invariants are in
`docs/plans/2026-12-09-autosim-integration.md`; the contract is
`docs/AUTOSIM_SERVICE.md`.

**Completed this session (research; coding still mirrors the seam):**

* **the console seam** — `adverge/autosim_client.py` separates *available*
  (token + a broker that answers) from *ready* (the AutoSim runtime answers),
  resolves the token (system path first), and resolves an application **name**
  under a configured root (a separator, `..` or a symlinked escape is refused).
  No payload carries the token.
* **four routes** — `GET /api/v3/autosim/status`, `POST /api/v3/autosim/discover`,
  `POST /api/v3/autosim/viewer`, `POST /api/v3/autosim/handoff`. A read never
  starts a search; a refusal is `503 autosim_unavailable` with `missing`,
  `broker`, `token_source` and `operator_path`.
* **the card** — Connections → Program discovery. The form is `hidden` until
  the broker is ready, so there is no dead button; the viewer opens in a
  separate window; a completed run has **Write to Library**.
* **the reader seam** — the handoff now writes `report.json` beside
  `final/stage_output.md`, so the Library's final-output modal renders the
  hand-off (and auto-links the viewer). The report is marked
  `external_handoff: true`, and the read route skips the direct-answer floor for
  it: opening an external hand-off must not spend a model call.
* **the runtime** — `scripts/autosim_provision.py` copies pinned *local*
  artifacts into `/opt/peerforge-autosim`, seals per-tree sha256, and refuses a
  download; `--check` names every missing piece. The unit ships disabled and
  `ConditionPathExists`-gated; prerm stops/disables it.
* **the broker list** — `GET /runs` and a persisted `runs.json` (0600, capped at
  50), so a broker restart does not erase the console's history.

**Verification (measured):** `3563 passed / 4 skipped`; the five AutoSim test
files are 76 tests; `harness_purge_audit.py` PASS (1083 files); the staged live
QA is 20/20 and the installed run is `run-5d12a045` (see `OPEN_GAPS.md`,
*AutoSim integration (2026-12-09, third pass)*).

**Done after the source commit (2026-12-09, root pass):**

* runtime at `/opt/peerforge-autosim`, sealed — `--check` → **READY** (13/13);
* `peerforge-autosim.service` active; `GET :8795/health` → `ready: true`;
* `autosim doctor --agent pi:deepseek/deepseek-flash` as `peerforge` →
  `pass agent live — replied in 6.2 s`, `ready`;
* **9.10.87 installed** (final sha256 `7da12268…`, built from `fd9258e`); the
  installed console's `GET /api/v3/autosim/status` → `available: true`,
  `ready: true`, `token_source: "system broker"`, with the `damped-wave` app;
* `DEEPSEEK_API_KEY` in `/etc/peerforge/secrets.env` (0640 `root:peerforge`);
  the example app copied to `/var/lib/peerforge/autosim/apps/damped-wave`.

Two defects the pass found and fixed (both committed): the unit lacked the
packaged `pi`/`node` on `PATH` and `AUTOSIM_EVAL_PYTHON`; and the console passed
the application **repository** where `--app` takes `<repo>/autosim`.

**The first real discovery run (operator-approved) — completed:**

* `run-5d12a045`, 23:33:54→23:40:05 (6 m 11 s), exit 0, 1 iteration;
* reported version **V1**: val RMSE **1.428e-8** (persistence 0.3574), test
  RMSE 1.697e-8 fitted, solved at iteration 1 of 1;
* viewer `http://127.0.0.1:8780/` → “Complete · 1 version · 6 min”;
  screenshots `docs/qa/images/2026-12-09-autosim-viewer.png` and
  `…-card-completed.png`;
* Library task `autosim-run-5d12a045` renders (three sections, clickable viewer
  link, `floor: external_handoff` — no model call on read).

The run found and forced the fix of four defects: two unit directives that broke
bwrap's proc mount (`ProtectKernelTunables`, `ProtectHostname`), a shared bundle
directory that made AutoSim refuse every run after the first, Pi writing its
trust lock into the read-only home (now `PI_CODING_AGENT_DIR` inside the state
tree, with its own `auth.json`), and a warmed viewer left serving “running” after
completion. Details and the retained failed attempts are in `OPEN_GAPS.md`.

**Housekeeping (2026-12-10):** the architecture document and a new Mermaid
`sequenceDiagram` (`docs/diagrams/autosim-discovery.mmd`) describe the final
system; the spec's carried architecture copy was re-mirrored (archive identical)
and the staged fake-runtime QA re-run 20/20 after re-staging.

**Coding's mirror is closed in source** (shared broker, no second runtime; its
9.10.70 package is installed and verified). Nothing on this host remains open
for AutoSim. The next research release starts above 9.10.87; the final
published artifact is sha256 `7da12268…` built from `fd9258e`.

## In progress

Nothing. Runtime, broker, package, console and one real discovery run are
installed and verified; the tree is clean. Only coding's mirror remains.

## Pending

1. **P5** stays deferred until research trains a model.
2. ~~One paid AutoSim discovery run~~ — **done** (`run-5d12a045`, V1,
   val RMSE 1.43e-8; viewer + Library hand-off verified).
3. ~~Coding mirrors the seam~~ — **done** (2026-12-09): coding uses this
   package's system broker and ships the client, four FastAPI routes, the card
   and the task handoff; its suite is 2286/20 and its 9.10.70 package is built.
   Its 9.10.70 package is installed and verified on `:8765` (status
   available/ready from the shared broker, the card renders, the Library
   hand-off reads back with the viewer link).
4. **The next release starts above 9.10.87** (9.10.87 is installed, not just
   published).

The routing gold set is **fifteen cases** (four original + seven added
2026-12-09 + the four live prompts added 2026-12-12: algebraic proof, Lean
theorem, spaced repetition, Python-vs-Lean); `python3 -m
adverge.retrieval.routing_eval` is 15/15. The classifier is still a small model;
the gold set is not an online evaluation.

**Tauri print — fixed 2026-12-09.** The native shell's Print / PDF button now
calls a Tauri `pf_print` command that runs `WebKitPrintOperation`; the page's
existing `window.print` is shimmed on every load. Pressing the button opened the
GTK print dialog and Print to File produced `~/Documents/output.pdf` (1,367,637 B,
4 pages, Skia/PDF m145). The capability is loopback-only
(`capabilities/main.json`, `permissions/print.toml`); the reference modal is
unchanged.


Two items from the previous list are withdrawn after the 2026-12-09 audit:

* **Cost page.** There is no Cost page. The run's actual cost is already in the
  status bar (`gui/frontend/v96-statusbar.js`) and the hub (`gui/frontend/hub.js`);
  `--run-cost` is a tier-priced ledger CLI and has no page to land on. This was a
  named surface that does not exist, not a missing feature.
* **Merge research's modal onto the shared canvas.** Research is the reference
  modal; the four siblings carry a byte-identical copy (`77946bda…` js (sha256),
  `17171ebc…` css (sha256); CHK-1843). There is **no cross-repo test and no
  shared package**: each copy is independent, and research's reference is not
  changed. Merging the reference into its own copy would invert the direction.

The Print/PDF path is **not a pending product gap**: the reference modal's
control is implemented and was used to produce the 2026-12-08 Chrome PDF
(`~/Downloads/Research — PeerForge Adverge.pdf`, 2 pages, A4). The Tauri window
is a thin WebView host over the same page; its print bridge is **fixed**
(2026-12-09): `pf_print` runs `WebKitPrintOperation`, and the button produced
`~/Documents/output.pdf` (1,367,637 B, 4 pages, Skia/PDF m145). The host is
present (`libwebkit2gtk-4.1`,
`native-gui/window/target/release/peerforge-window`).

**Closed in the third pass (2026-12-07).** The three trio GUI matrices are closed
— every page, the Connections surface, a driven upload and a run started from
the UI (job-search's runbook sweep, supervisor's `start-general.sh`, study's
85-question assessment), each with a `tests/test_gui_matrix_manifest.py` gate
that fails when a route has no screenshot. Two supervisor UI defects surfaced
and were fixed: the confirm dialog threw for every non-sequential mode (Start
did nothing), and a stopped run summarised as "finished cleanly".

**Closed in the second pass (2026-12-07).** job-search's non-loopback bind gate
and staged seed; supervisor's staged seed; study's two Jest failures (a test-root
bug plus a spawned-child env bug), its two timed modes (330 s / 598 s, bound
900 s, with the stage-routing defect fixed) and its staged dependency seed;
coding's console engine-readiness message and its register-vs-spec conflict (a
spec rename in both copies, baselines and register regenerated, purge audit
PASS). Details in `OPEN_GAPS.md` §142.4a.

## Next session — no open plan item

Canonical plan: `docs/plans/2026-12-07-p2-p6-and-trio-port.md`. Steps 1–8 are
executed. P4's data is §142.9; coding's dialogs and live run are in coding's
register. The only deferred item is **P5**, by its own condition (research must
first train a model).

The two optional improvements are done: the derived value is labelled
`"unit": "output-token"`, and `--run-cost LEDGER --tier T` prices output tokens
per stage from a call ledger. There is no Cost page to put that figure on
(2026-12-09 audit); the actual run cost is already in the status bar and the hub,
and the tier-priced breakdown remains CLI-only.

Everything else is closed: P1, the promoted/self-healing chain, P2/P3, the
loopback audit, the P4 derivation, P6, the bind gate, the staged seeds, study's
Jest cases and timed modes, coding's engine message and register conflict, and
the three trio GUI matrices. Each repository's `OPEN_GAPS.md` names its own
evidence. Do not reopen them to make the plan look complete.

The AC matrix is closed in all five (§132, §134, §139). Study's `swarm_sidekick`
and `swarm_convergence` now complete (330 s / 598 s, §142.4a); the bound for the
pair is 900 s.

## How to resume

    cd development/code
    python3 -m pytest -q                  # expect 3563 passed / 4 skipped
    python3 scripts/control_plane_manifest.py --check   # expect 25 files, anchor <commit>
    git status --porcelain                # expect empty
    python3 scripts/autosim_provision.py --check        # expect READY (13/13)
    curl -s http://127.0.0.1:8795/health                # expect ready: true

Web console: `python3 -m gui.backend.main` (port 8593). Native window:
`python3 native-gui/native_shell.py`. The CLI is `python3 -m peerforge.cli`.

Read `AGENTS.md`, then this file, then `docs/OPEN_GAPS.md`. Traps that cost time:

* run pytest from `development/code`; a stray run at the checkout root creates
  `.pytest_cache` there and `test_root_surface.py` fails on it (correctly);
* a module gets one root — `app_root()` for shipped files, `checkout_root()` for
  the repository — and a depth-based `parents[k]` must be checked geometrically,
  not by eye;
* never edit a specification-fenced fixture; run it from a scratch root that
  exposes both trees;
* thirteen test files are carried byte-identical in the live **and archive**
  spec; editing one means re-mirroring both or the gate fails.

## Latest session — AutoSim console seam and system runtime (2026-12-09)

**Goal.** Make AutoSim's program discovery usable from the installed research
console, not just from a shell: pick the service identity the four-root layout
can actually support, then build the trigger, the read path and the packaging
around it — without vendoring the runtime, downloading anything, or adding a
button the installed service cannot reach.

**What was decided.** Option **A**, the system broker under `peerforge`, because
the installed service cannot traverse `/home/user` (0750). The runtime is
**provisioned, not vendored**: `scripts/autosim_provision.py` copies pinned local
trees into `/opt/peerforge-autosim`, seals their hashes, and downloads nothing,
which keeps the repository's "ships no installer, fetches nothing" rule intact
and the deb small.

**What was built.** The console seam (`adverge/autosim_client.py`), four routes
(`gui/backend/autosim_routes.py`), the Program discovery card
(`gui/frontend/connections.*`), the report hand-off (a `report.json` the Library
renders, marked `external_handoff` so a read never spends a model call), the
broker run list/persistence, the provisioner, the pins file, the optional unit,
the deb/prerm wiring, and 71 tests across five files.

**What was measured.** `3558 passed / 4 skipped`; the staged live QA is 20/20
(status → discover → viewer → handoff → Library read → double-write refusal →
path refusal → token never in a payload) with a Chrome screenshot of the card;
`harness_purge_audit.py` PASS, 1083 files.

**What was left open at that point, and how it closed.** The two root/budget
acts were completed later in the same session: the runtime is provisioned and
READY, and `run-5d12a045` completed (V1, val RMSE 1.43e-8) with the viewer and
Library hand-off verified. Only coding's mirror remains; see the current section
above and `OPEN_GAPS.md`.

**Trap recorded.** The first read of the hand-off 404'd in the Library: the
final-output route reads `report.json` or one of four HTML names, not
`final/stage_output.md`. Writing only the mode shape made a completed run
invisible to the reader that the plan named. The fix writes both shapes, and
the report is marked `external_handoff` because a report with no claims would
otherwise make the direct-answer floor call a model on every open.

## Latest session — verification spine (2026-12-09)

**Goal.** Evaluate the two sources the operator named — the poteto list of
concrete agent-engineering techniques and Google's Anneal (`google/anneal`,
`anneal.rs`: formal verification and optimisation of Rust in Lean 4) — against
what this repository already has, and adopt only what closes a real gap without
changing a working path. The evaluation, its seven perspectives and the rejected
patterns are `design/specs/archive/verification_spine_adoption_v1.md`; the register entry
is `docs/OPEN_GAPS.md` § *Verification spine (2026-12-09)*.

The attached image (the BrenBuilds/Neon after/before table) was examined after
the first pass: tests/ 1,645 -> 250, test lines 26,103 -> 4,790, dead legacy LOC
7,400 -> 0. Its ratios are rejected as targets in the record; the direction
(behaviour and safety over implementation-detail tests, no dead code) is what
this slice implements.

**Completed.**

| change | evidence |
|---|---|
| engine import-graph gate | `adverge/architecture/cycle_detector.py` + `tests/test_architecture_engine.py`; **0** module-scope cycles across 340 modules, and the scan must read more than 20. Deferred and `if TYPE_CHECKING:` imports are excluded; `from pkg import submodule` resolves to the submodule |
| contract properties | `tests/property/test_contract_properties.py`: 15 tests, 250 seeded trials over the lifecycle matrix and the envelope arithmetic |
| bounded mutation probe | `scripts/gate_mutation.py` + `tests/test_gate_mutation.py`: 3/3 registered mutations caught, control passed; the receipt names the commit and each exit code |
| fail-closed hardware read | `hardware_envelope.present()` carries the refusal for a missing, unreadable or non-JSON table; three module tests and the route test `tests/test_connections_routes.py::test_a_broken_hardware_table_is_a_refusal_on_the_page` |
| terminal-final sentence | `run_contract.transition_allowed` states that a terminal state is final in both directions; the code already did this, the docstring did not. Behaviour unchanged; the five copies remain byte-identical |
| task-kind preflight on every mode | `run_pipeline` calls `task_kind.preflight` once, before the dispatcher; writes `task_kind.json`; carries `task_route` in the result. Advisory by default; `task_kind.preflight: "refuse"` is the only blocking config. `tests/test_route_plan.py` |
| 9.10.86 package | `releases/v9.10.86/peerforge-adverge_9.10.86_amd64.deb`; `sha256sum -c` green; `RELEASE.json` names `a5bac1a`; the payload carries the rebuilt `peerforge-window`; not installed |
| native print bridge | `pf_print` (Tauri command) runs `WebKitPrintOperation`; the page's `window.print` is shimmed on every load; `capabilities/main.json` + `permissions/print.toml`; button produced `~/Documents/output.pdf` (1,367,637 B, 4 pages, Skia/PDF m145) |
| Magnitude tuned engine | `docs/MAGNITUDE_LOCAL_API.md` + `tests/test_magnitude_contract.py`: Qwen4 35B-A3B IQ2_S (262,144) on `127.0.0.1:10100/inference/v1`; driven through `scripts/local_engine.py` (`local-llm use`/`ensure`, 422 recovery); wired into `chat.py` |
| routing gold set | widened 4 → 11 cases in `adverge/retrieval/routing_eval.py`; `python3 -m adverge.retrieval.routing_eval` is 11/11; the source floor now recognises `openfda`, `pacemaker`, `catheter`, `medical device` |
| guide evidence | Research also carries the user-guide reference; the generator's token match is now whole-word (it used to treat "coding" as a substring of `encoding=`), so the three artifacts were regenerated. |
| spec identity | The spec's complete copies of `README.md` (Part 346.4.1) and `docs/ARCHITECTURE.md` (Part 346.4.2) were re-mirrored; the live and archive specs are byte-identical (296,399 lines). |
| docs | `design/specs/archive/verification_spine_adoption_v1.md`, `docs/ARCHITECTURE.md` § *Verification spine*, `README.md`, `docs/OPEN_GAPS.md`, `docs/MAGNITUDE_LOCAL_API.md`, the 2026-12-08 plan matrix |

**In progress.** Nothing. The tree is clean at this handoff.

**Pending.** None. The Cost-page item is withdrawn: there is no Cost page; the run's actual cost is in the status bar and the hub, and `--run-cost` is a tier-priced CLI ledger.

**How to resume.**

```bash
cd development/code
python3 -m pytest -q                               # expect 3497 passed / 4 skipped
python3 scripts/control_plane_manifest.py --check  # expect 25 files, anchor head
python3 -m pytest -q tests/test_architecture_engine.py tests/property/test_contract_properties.py tests/test_gate_mutation.py
python3 scripts/gate_mutation.py --text
git -C .. status --porcelain                       # expect empty
```

Traps: the mutation probe copies `adverge/` to a temporary directory and never
edits the working tree; it asserts the imported package is the copy. The cycle
gate scopes to `adverge/` — `scripts/`, `src/` and the console trees are entry
points, not the engine graph. A new mutation entry needs a fixture-free test that
fails without the fix; the probe reports a drifted token instead of skipping it.
`README.md` and `docs/ARCHITECTURE.md` are carried complete in the spec; after editing either, re-mirror both fences and copy the live spec to the archive, or the identity gates fail.

## Latest session — sequential chain semantics (2026-12-06)

**Goal.** `swarm_sequential` lengthens a chain to raise quality; it is not a
contest between harnesses. The session removed the false "winner" claim and made
the chain survive a failed step.

**Completed.**

| change | where |
|---|---|
| `result.winner` is `null`; `result.promoted` carries step / agent / ref / commit / reason | `adverge/runner/chain.py` |
| a failed step is skipped; the last usable step is promoted | same |
| every step failed → status `failed`, no `final/stage_output.md` | same |
| a relative `tasks` base is application-relative (chain, dispatcher, CLI) | `chain.py`, `orchestrator`, `cli.py` |
| `--task`, because `--sequence` consumes the positional description | CLI |
| `magnitude` as a fifth local engine | `scripts/local_engine_selection.py` (+ discovery/catalog where present) |
| diagram of the chain | `assets/diagrams/sequential_chain.mmd` |

**In progress.** Nothing; the tree is clean at this handoff.

**Pending.** The AC matrix in the repositories that have not run it, a file upload
and a composer submit driven through the UI, and the P2–P6 proposals in the
research register.

**How to resume.**

    cd development/code
    python3 -m pytest -q                      # expect 3311 passed / 4 skipped
    python3 scripts/control_plane_manifest.py --check
    git -C .. status --porcelain              # expect empty

Read `AGENTS.md` first (folder contract + session protocol), then this file, then
`docs/OPEN_GAPS.md`. The chain's rules are in the "Sequential chain and local
engines" section there; the code comments in `_answer_step` and `_finalise` state
the promotion rules and why a failed step is never promoted.

**Measured at this commit:** 3311 passed / 4 skipped (d7b6e4d).

## Latest session — the trio catches up (2026-12-07)

**Goal.** The promotion rename was in all five, but the self-healing behaviour
was not: job-search, supervisor-prep and study-prep still reported
`no_improvement` for an all-failed chain and wrote a placeholder
`final/stage_output.md`. This session ported the missing behaviour, removed the
last `winner` writes, and closed research's missing test copy.

**Completed.**

| change | evidence |
|---|---|
| the trio's step record now carries `spawned`; all-failed is `failed` with no final | the three suites' `test_every_step_failing_is_failed_without_a_final` / `test_non_mcq_artifacts_end_failed_without_a_final` |
| the trio publishes a non-failed step's report when nothing was accepted | `report only: no step was accepted` in `final/stage_output.md` |
| trio `manifest.json` / `seq.json` name `promoted`, not `winner` | worktree tests assert `winner: null` and `promoted` |
| an abort after accepted work promotes the step, never sets `winner` | research / coding `test_an_abort_after_accepted_work_still_names_the_promoted_step` |
| research's own three-case test file | `tests/test_sequential_self_healing.py` (4 cases) |
| the spec's complete copies of README/ARCHITECTURE re-mirrored | `resync_complete.py`, archive byte-identical, 3311/4 |

**In progress.** Nothing; the tree is clean.

**Pending.** The GUI matrix in the other three consoles; study's
sidekick/convergence latency (`OPEN_GAPS` §139.4); P2–P6.

**How to resume.**

    cd development/code
    python3 -m pytest -q                      # expect 3311 passed / 4 skipped
    python3 scripts/control_plane_manifest.py --check
    git -C .. status --porcelain              # expect empty

**Measured at this commit:** 3311 passed / 4 skipped (2eb1265).

## Latest session — P2/P3: the shim and the Connections page (2026-12-07)

**Goal.** Make the console connectable in the Magnitude sense: an
OpenAI-compatible endpoint that other agents can point at, and one screen that
shows the model, the declared command per harness and the shim URL.

**Completed.**

| change | where |
|---|---|
| `GET /api/v3/models` and `POST /api/v3/chat/completions` over the provider seam; usage normalised to the OpenAI keys | `gui/backend/connections_routes.py` |
| `GET /api/v3/connections` — the one read behind the page; no key value | same |
| standalone `/connections.html` (111 models, 6 harness rows, config paths) linked from Settings | `gui/frontend/connections.*` |
| live curl through the `deepseek-flash` record returned `content: "OK"`, 35/8/43 tokens | QA report |
| 8 unit cases (envelope, resolution, errors, usage, page, routes) | `tests/test_connections_routes.py` |
| README, architecture, user guide and spec copies updated | this pass |

**In progress.** Nothing; the tree is clean.

**Pending.** P4–P6 (P4 blocked on the external recipe data, P5 deferred, P6 a
measurement design); the full GUI matrix in the other three consoles; study's
sidekick/convergence latency; supervisor's cache flake.

**How to resume.**

    cd development/code
    python3 -m pytest -q                      # expect 3322 passed / 4 skipped
    python3 scripts/control_plane_manifest.py --check
    git -C .. status --porcelain              # expect empty

**Measured at this commit:** 3322 passed / 4 skipped.

## Latest session — the trio ports, the loopback audit and the P4 contract (2026-12-07)

**(P6 addendum, same session.)** `adverge/runner/context_spill.py` +
`scripts/context_measurement.py` + `tests/test_part488_context_spill.py` (10):
threshold 0.70 (not INV-5133's 0.85), block cap 2048 tokens, counters
`blocks_spilled` / `tokens_spilled` / `first_spill_ratio` / `peak_ratio` /
`blocked_by_carriers` / `blocked_floor`, and every block written to a spill
directory. Measured: first spill at **70.7%** vs **85.0%**, 14.3 points of
headroom kept; a 400-turn run at a 32,768 window peaks at 70.4%. The runner has
**no transcript** to spill (each step is a fresh prompt via
`context_plan.compose`), so the spill is available and measured but not wired
into a step — stated in §142.3 rather than implied.

**Goal.** Finish the Magnitude-derived work across all five repositories: port the
OpenAI-compatible shim (P2) and a Connections surface (P3) into job-search,
supervisor-prep and study-prep, audit what each console enforces on loopback vs a
non-loopback bind, and close P4 to the extent its data allows. Motivation: the
first implementation was cheapest in research and coding, and the three remaining
consoles had no way for a second agent to point at them.

**Completed.**

* **P2/P3 in the trio**, each with its own seam decision and its own evidence:
  * job-search `b7b5eb2` (v0.2.50) — `gui/connections.py`, three routes,
    Connections **view** under Settings → Providers. Catalogue is saved records
    **plus** config-declared providers (a fresh install has no records).
  * supervisor `601a54b` (v0.1.46) — `scripts/connections.py`,
    `RecordProvider`; `_auth_ok` accepts the same `PF_AUTH_TOKEN` as **Bearer**
    so an OpenAI client can authenticate. Connections **card** on the existing
    page. Its named flake (`test_cache_prevents_repeat_calls`) now stubs the
    model seam: it never tested the cache.
  * study `e3758f9c` (v1.5.54) — Express stays **transport only**; the bridge
    owns the catalogue. `_quiet()` keeps the registry's banner off the bridge's
    JSON channel. `model` names a **provider** (recorded as DIVERGENT).
* **Loopback audit**: one table per console, in each register, and a five-row
  summary in §142.5 here. No console grew a second credential.
* **P4 contract in all five**: `adverge/hardware_envelope.py` + 9 tests each.
  The external recipe table is not on disk anywhere under `PhD/`, so the module
  refuses with a sentence naming the tier and the env var; a supplied table is
  served unchanged and no `$` row is invented.
* Two defects the ports found in job-search, both fixed and pinned: a provider
  record with no `base_url` crashed `_call_ollama` (`None.rstrip`), and Ollama's
  `tokens_used` was `total_duration`.

**In progress.** Nothing.

**Pending.** P4's data; the GUI matrix in the trio; study's two timed modes
(measured 6.0 t/s, so 420 s is unreachable); study's two pre-existing Jest
failures (the stale Vitest duplicate was deleted in study `8f6099ba`, Vitest
104/104); the two staged-tree seeds; coding's register-vs-spec decision.

**How to resume.**

    cd development/code
    python3 -m pytest -q                      # expect 3341 passed / 4 skipped
    python3 scripts/control_plane_manifest.py --check
    git -C .. status --porcelain              # expect empty

**Measured at this commit:** 3341 passed / 4 skipped (9.10.76).

---

## 22. The 2026-12-08 pass — canvas parity, and a route that cannot invent a domain

### 22.1 Goal

Two operator-visible failures motivated the pass:

1. the **final-output modal** in coding, supervisor-prep, job-search and
   study-prep was a plain `<pre>` with Download/Copy. It could not show an
   image, a video, an animation or structured content with media inside it; it
   had no coupled viewer, no per-item save, no print, no pipeline strip, no
   terminal event log, and no findings/activity/gaps panes. Research had all of
   those except media *inside* the answer text.
2. research answered **"summary of the Garou versus Saitama fight"** with
   medical prose. The run's own `research_session.json` records the cause: the
   local classifier returned three "senses", all of them the whole question,
   with three different domains. The router counted that as ambiguity and
   fanned out to every external source, including PubMed, Europe PMC,
   ClinicalTrials.gov and openFDA.

The motivation is the same for both: the workflow must adapt to the question,
and the answer surface must be able to show what the run actually produced.

### 22.2 Completed (with evidence)

| task | evidence |
|---|---|
| shared canvas `pf-final-canvas.js`/`.css` (rich blocks, inline media, coupled viewer, per-item save, md/html/json save, print, pipeline strip with green/amber-blink/grey, terminal log with LIVE/IDLE + stage filter + metrics, findings/activity/gaps 3-pane) | byte-identical copies in four trees (`sha256 77946bda…` js, `17171ebc…` css); `tests/test_final_output_canvas.py` in each |
| wiring without breaking the old readers | coding `surface-work.js` `finalCanvasModel`; supervisor `result-card.js`; job-search `control.js`; study `AcRunsPanel.tsx` `openRunCanvas`; each falls back to the plain dialog when the module is absent |
| research rich reading flow | `renderFinalBlock`, `FINAL_TOKEN`, inline viewer item `src`, per-item fetch-and-save; `tests/test_final_output_inline_content.py` |
| sense validation | `source_router._senses_from` drops question echoes/duplicates; ambiguity needs two labels in two domains; `test_a_model_that_echoes_the_question_does_not_create_ambiguity` |
| medical family is a positive selection | `source_router.medical_evidence` + the withholding rule; `test_an_ambiguous_question_never_adds_medical_sources`, `test_a_model_cannot_add_medicine_to_a_non_medical_question` |
| intent + search brief | `query_understanding._intent/_entities/_brief`; `understand()` returns `intent`, `entities`, `prompt_brief`; `loop.run` lets the brief's query lead |
| route visible in the pipeline | `progress._stage_facts` (domain, intent, coverage, brief) and a `query_understanding` event |
| sibling route plan | `adverge/phases/route_plan.py` in four trees; attached to `task_kind.preflight`/`record`; out-of-domain returns no sources; `tests/test_route_plan.py` each |
| diagrams | `assets/diagrams/final_output_canvas.mmd` + `.txt`, `prompt_routing.mmd` + `.txt` in all five |
| docs | README sections in all five; `OPEN_GAPS.md` §145; this section |

Measured suites: research **3423 passed / 4 skipped**; coding **2173 / 20**;
supervisor **6759 / 7 / 28 xfailed**; job-search **3521 / 7**; study
**1370 / 1** + Vitest **109/109**. Guides regenerated by their scripts and
`user_guide_contract.py --check` is clean in all five.

### 22.3 In progress

Nothing. The tree is clean and the suites are green.

### 22.4 Pending

1. ~~Merge research's modal onto the shared canvas.~~ **Withdrawn 2026-12-09**:
   research is the reference; the four copies are byte-identical (CHK-1843).
   There is no cross-repo test and no shared package; each copy is independent,
   and research's reference is not changed.
2. ~~Call `task_kind.preflight` from the non-sequential modes so their runs carry
   a route record.~~ **Done for the route record:** `query_understanding` calls
   `route_plan` in `run_pipeline` for every mode. Only the *refusal* preflight
   remains sequential.
3. ~~Widen the routing gold set.~~ **Done 2026-12-09:** eleven cases; the
   deterministic floor is 11/11. **Widened again 2026-12-12 to fifteen** by
   adding the four prompts observed in the live runs; 15/15. The classifier is
   still small; this is not an online evaluation.

The native-shell Print/PDF item is **fixed** (2026-12-09): `pf_print` runs
`WebKitPrintOperation`, and the button produced `~/Documents/output.pdf`
(4 pages, Skia/PDF m145). The browser Chrome PDF remains the independent control.

### 22.5 How to resume

```
cd development/code
python3 -m pytest -q                                  # 3423 / 4
python3 -m pytest -q tests/test_query_understanding.py \
                      tests/test_final_output_inline_content.py
python3 scripts/spec/resync_complete.py --check       # carried files identical
python3 scripts/user_guide_contract.py --check
git status --porcelain                                # expect empty
```

Files to read first: `adverge/retrieval/source_router.py` (the medical gate),
`adverge/retrieval/query_understanding.py` (the brief), then
`gui/frontend/research-workbench.js` `renderFinalBlock`/`FINAL_TOKEN`.

Traps: the classifier may return senses whose labels are the question — that is
the exact defect; do not "fix" it by raising a threshold. The medical family is
positive evidence only; an ambiguity is not evidence. `source_router` is
imported by `plan`-adjacent tests that used to assert the five-type fan-out;
those assertions were changed deliberately (§145).

---

## 23. The 2026-12-08 follow-up — decision models, print, and the coding spec

Read `docs/plans/2026-12-08-decision-models-and-print.md` first. This section is
the short state; the register is `OPEN_GAPS.md` §146.

**Goal.** The classifier is on the critical path, and one small local model is
not enough. The user asked for a quality-ranked decision-model failover, a
guaranteed "no worse than a direct LLM call" floor for answers, print/PDF parity
in every product, the missing coding spec Part, and — after measurement — the
removal of the two hosted decision models that would not connect.

**Done.**

- `adverge/retrieval/decision_models.py` — ranked **local** chain:
  `d1-2B` (binary medical probe via `ollama --ask`), `decider-2B` (JSON,
  `think:false`), `minicpm5-2b:q4`, then the deterministic floor. The hosted
  candidates (`perplexity/pplx-decider-v1.3:free`, `google/gemma-4-31b-it:free`)
  are removed from **all five trees** (module, config, scripts, client, docs);
  `tests/test_no_removed_models.py` in each tree scans the shipped surfaces. 12
  tests.
- Medicine is never first-party: `loop._dispatchable` withholds the medical
  family when no selection is recorded; the shipped profile default is
  `general`, the profile follows the question in both directions, and the status
  payload reports the run's chosen profile. Coding ports the same rule to
  `augment.route`. New `test_source_scope.py` and QFT routing tests.
- `direct_answer.py` — the naked-model floor (grounded:false, cached, bannered).
- `scripts/decision_models.py --probe` — measured ranking; live route table in
  `OPEN_GAPS.md` §146.1.
- Print: Chromium rendered a PDF for all five; the button toggles the class and
  calls `window.print()`.
- Coding spec: PART 427, archive byte-identical, gate and baselines moved.

**In progress.** Nothing.

**Pending.**

1. ~~Magnitude's LFM3 1.7B / LFM3 VL 2B: document its local API.~~ **Documented
   2026-12-09** in `docs/MAGNITUDE_LOCAL_API.md`; the models remain candidates,
   not wired.
2. ~~Research modal merge~~: withdrawn; research is the reference and the four
   copies are byte-identical.
3. ~~Route preflight~~: done for every mode (`task_kind.preflight` + `task_route`).
4. ~~Tauri print defect~~: **fixed 2026-12-09** — `pf_print` runs
   `WebKitPrintOperation`; the button produced a 4-page PDF.

**How to resume.**

```
cd development/code
python3 -m pytest -q tests/test_decision_models.py tests/test_source_scope.py
python3 scripts/decision_models.py
python3 -m pytest -q                       # 3423 passed / 4 skipped
```

Traps: `d1-2B` is a binary decision model (Ollama `--ask`), not a JSON
classifier; `decider-2B` needs `think:false`; minicpm returns a contradictory
`biomedical` domain for the anime question (the medical gate demotes it). Do not
re-add medical sources without `medical_evidence.floor`, and do not restore a
cloud decision model without a measured probe.

---

## 24. Hardware envelope — demoted to a reference disclosure (2026-12-08)

The Connections/Settings hardware table was a bare six-row table. It answers
"which model fits this GPU tier and what does a million output tokens cost?" —
it does not change routing. It is now closed behind a **Hardware envelope
(reference)** disclosure on all five surfaces, with that sentence printed. The
module and CLI are unchanged. Full assessment and the cross-repo matrix:
`docs/plans/2026-12-08-cross-repo-implementation-matrix.md` §H.

---

## 25. Query understanding is in every product (2026-12-08)

The local task classifier is no longer research-only. The four siblings carry
`adverge/phases/query_understanding.py` + `decision_models.py`: a deterministic
subject-keyword floor, the ranked local chain (`decider-2B` → `minicpm5-2b`), the
binary `d1-2B --ask` subject probe, and a search brief. `run_pipeline` calls it
once, writes `tasks/<id>/query_understanding.json` and returns
`query_understanding` in the result; `route_plan` recomputes sources/stages from
the understood intent. No cloud decision model; a classifier outage leaves the
floor.

Product vocabularies are in each `adverge/config.json` →
`query_understanding.domains` / `subject_keywords`. The suite disables the models
with `PEERFORGE_QUERY_UNDERSTANDING=off`; each tree has 5 tests.

**Pending.** Tune the keyword tables per product; re-run the classifier after a
misread.

**How to resume.**

```
cd development/code
python3 -m pytest -q tests/test_query_understanding.py
PEERFORGE_QUERY_UNDERSTANDING=off python3 -c "from adverge.phases import query_understanding as q; ..."
```

**Package state (2026-12-08).** `dpkg -l` lists no
`peerforge-adverge`, `peerforge-job-search`, `supervisor-prep`, `study-prep` or
`peerforge-adverge-coding` package on this host: the uninstall step found
nothing to remove. The rebuilt packages are published under
`releases/v<version>/` and were not installed.

## UI copy pass (2026-12-12)

Goal: stop the console explaining itself twice. Primary surfaces keep one clause; the
full contract stays in the Guide.

Done: `index.html`/`i18n.js` mode note and sequence hint shortened; four Settings
tooltips shortened; spec copies resynced. Suite: **3650 passed, 5 skipped**.

Pending: `tests/test_part344_metrics.py` is order-dependent (imports `metrics` via a
path another module inserts) and failed once with `0 >= 1`; rerun green. No code change
made. Resume: run the file with `PYTHONPATH=$PWD:$PWD/gui/backend`.

Trap: editing a spec-fenced file requires `python3 scripts/sync_spec_copies.py` in the
same change; `tests/spec/test_complete_copies.py` enforces it.

**Update:** the UI-copy pass was rebuilt at the same version and installed — research 9.10.90 (`345cc416…`), coding 9.10.73 (`c0d8cf37…`), job-search 0.2.65 (`d685f037…`), supervisor 0.1.62 (`2a2cfb3d…`), study 1.5.71 (`04d9e738…`); `dpkg -i` rc=0. Installed payloads verified by grep for the new strings and the absence of the old ones.

**Update 2:** copy + annotation pass. Hub/Sources/Settings ledes cut to a clause; `locale.hint`
keeps the English boundary; five complete spec copies resynced; French guide rebuilt. All 8
figures (27 labels) rewritten, labels moved to margins with pins + red arrows at 9 px. Focused
contracts **165 passed**; full suite **3650 passed, 5 skipped**. Artifact rebuilt at the same
version.

**Update 3 — purge/install + installed QA.** Purged all five, rebuilt, reinstalled
(`peerforge-adverge 9.10.90`, `sha256 c9ea5c440520`). Installed app QA: research console at :8593 renders the one-line mode note; i18n 45-word note gone. Services: `peerforge-adverge-research.service` active; `http://127.0.0.1:8593/` → 200.
## Ante harness (2026-12-12)

`ante` is the seventh harness in the pool. The roster tuple, `agents.yaml`,
`config.json`, the provider surfaces and the AC mode pools all include it, so no
surface lists six while another lists seven.

`ante --output-format json -p …` answered `OK` headless in ~2 s; the adapter
filters the JSON event stream to its `AgentMessage` so the draft is the answer,
not the envelope.



## Metrics test order dependence (2026-12-12)

The one real open item in the register is closed: `test_part344_metrics.py`
resolved `gui/backend` from the four-root checkout root instead of
`development/code`, so it only imported when another module had already altered
`sys.path`. It now derives the path from its own file; the file alone passes
(8 tests) with an empty `PYTHONPATH`.

## Final state (2026-12-13)

| check | result |
|---|---|
| version | `9.10.104` — installed equals the newest published `releases/v*`, checksum verified |
| build stamp | `BUILD_INFO.json` `dirty:false` naming the commit the artifact was built from |
| suite | 3,693 passed, 5 skipped |
| register | `OPEN_GAPS.md` → *Closeout (2026-12-13)*: nothing open; six carried items closed with evidence, accepted, or stated as the operator's act |
| live QA | installed app re-driven on 2026-12-13 — row below |
| installed surfaces | `:8593` 200; native `peerforge-window` `build: 0f2a75f8`, `providers: 4 configured`, `8/8 complete`, 281 records |

## Provider model tick checkbox accessible names (2026-12-21)

Dynamically rendered provider-model tick checkboxes in `settings-page.js` now
carry model-aware `aria-label`s. `tests/test_ui_skip_links.py`: 5 passed.

## Harness route action names (2026-12-21)

Settings harness route Save/Unbind buttons now include the harness id.
`tests/test_ui_skip_links.py`: 5 passed.

## Dynamic settings and research control names (2026-12-22)

Added accessible names to discovery picker/Use, record Bind, settings and
provider-model filters, research depth select, and agent-plan ordered add
controls. Live/archive spec complete copies resynced. UI/spec/doc suite: 113
passed.

## Swarm topology controls and parallel-path reconciliation (2026-12-22)

`parallel_paths` duplicates the full roster into branch A (`complete`) and
branch B (`mesh`), runs both branches independently, then reconciles per member
from both branches' objections and revised outputs. Scope cleanup removed
topology controls from the fixed deep-research synthesis panel (Ask/Run form,
request field, retrieval CLI, TUI key, and `/modes` list); convergence synthesis
always runs draft-1 + draft-2 independently and chair reconciliation in the
third call. Topology remains on the AC engine path (`run_plan`/`run_pipeline`).
Tests after cleanup: AC panel + ask + locale + docs + TUI suites passed.

## Research matrix/workbench/connections names (2026-12-22)

Matrix toggles name their harness and expose pressed state; final-media,
claim/source, and AutoSim run buttons carry descriptive names. Live/archive spec
complete copies resynced. UI/spec suite: 178 passed.

## Swarm scaling literature learnings (2026-12-22)

Added `adverge/swarm/scaling.py` for the Ord `N**lambda` / `N**(1-lambda)`
scaling vocabulary and guidance (thinking tokens before swarm size), plus
bounded cursor reads on `SwarmStream`. Documented meta-harness composition and
the single remaining optional boundary (no asynchronous blackboard execution
mode yet; the Adverge scaffold already provides the meta-harness /
Swarm-as-Agent facade). `tests/test_swarm_scaling.py`: 5 passed.
Added shared `adverge/swarm/blackboard.py` coordination primitive (messages,
cursors, leases, control state, persistence) with
`tests/test_swarm_blackboard.py`: 4 passed. Decision: PhasePlan engines do
not poll the blackboard by default; polling belongs to a separate opt-in
  execution adapter if a concrete AC mode needs it.
## Housekeeping, manual QA and full-suite closeout (2026-12-22)
Staged production copy verified (692 files); Chromium manual QA confirmed the synthesis console has no topology selector after scope cleanup; TUI `--once` and CLI `research run --help` without `--topology` passed. Fixed benchmark containment, i18n keys/docs, POC map cursor, spec tail/archive, and generated guides. Full suite: **4044 passed, 5 skipped**.
Manual QA deep-link fix: Plan agents now opens `/settings#agents` and selects the Agents tab after SPA navigation; `shell_rail_nav_test.js` 8/8 checks.
## TUI auto-resume and reconnect (2026-12-22)
Verified existing startup session restore (`SessionStore`/`App.restore_session`) and SSE reconnect+backfill; added the checkpoint auto-resume regression test. TUI suites: **68 passed**.
## Engine auto-restart (2026-12-22)
`ask_launch.json` now persists launch args; `recover_interrupted()` restarts active console runs on startup when no receipt/live lock/stop/terminal phase exists, and `_reap()` retries abnormal non-zero exits with persisted session resume. Bounded at 3 restarts; tests `tests/test_part365_ask.py` **33 passed**; TUI suites **87 passed**; full suite **4046 passed, 5 skipped**.
## Native prompt-first TUI redesign (2026-12-22)
Replaced the three-pane GUI-parity layout with the shared transcript-first shell (`adverge_tui/prompt_shell.py`), persistent bottom composer, compact header/footer, on-demand details and slash/overlay view vocabulary; updated the design plan, help output, READMEs and `--once` fixtures. Fixed secret-input masking in the command line. TUI suites **68 passed**; launcher/spec gate passes after complete-copy resync; full suite **4046 passed, 5 skipped**.
## Prompt ownership and shared command grammar (2026-12-22)
Interactive research TUI now focuses the composer by default; typing composes immediately, `/` executes common commands via the prompt (`/runs`, `/settings`, `/status`, `/copy`, `/resume`, `/quit`, `/help`), `:` opens the palette, `?` opens help, Esc clears, and Ctrl-C/Ctrl-D exit. Shared command catalog/parser/key hint added to `prompt_shell.py`; legacy shortcuts remain secondary. New prompt-first interaction test; TUI suites **69 passed**; full suite **4047 passed, 5 skipped**.

## Fable 5.2 scaling learnings (2026-12-24)

1. **Goal.** Apply the non-visual learnings of the Fable 5.2 1,000-agent scaling
   study (five-table coordination, lead/helper task tree, time reminders,
   layered real-time + offline monitoring, containment/human review) to this
   product, beyond the earlier dashboard work. Full extraction and mapping:
   `docs/research/fable-5-2-learnings.md`.
2. **Tasks completed.**
   - Added `adverge/swarm/task_tree.py` (`TaskBoard`: roles/permissions, bounded
     task split/claim lease/land roll-up, assignments, time reminders, atomic
     persistence) + `tests/test_swarm_task_tree.py`.
   - Added `adverge/integrity/action_monitor.py` (`PreSpawnMonitor`, rules,
     classifier hook, fail-closed, team/member containment, `OfflineMonitor`
     cross-agent correlation and report) + backend engine integration + tests
     in `tests/test_action_monitor.py`.
   - Added budget time reminders (`RunBudget.remaining_s/take_reminder`, engine
     prompt injection/stream/result) + `tests/test_budget_reminders.py`.
   - Completed bounded Swarm Activity backend (`adverge/observability/swarm_activity.py`,
     `GET /api/v3/runs/swarm-activity`) and frontend `gui/frontend/swarm-activity.js`
     mounted in Runs → Agents (`tests/test_swarm_activity.py`; route count 135).
   - Updated both README feature tables, `docs/ARCHITECTURE.md`, new diagram
     `docs/diagrams/swarm-coordination-safety.mmd`, `docs/OPEN_GAPS.md` and
     regenerated user-guide reference.
   - Control-plane manifest was regenerated/committed after engine edits (the
     manifest is anchored to HEAD; edit → commit → `scripts/control_plane_manifest.py --write`
     → commit/amend is the working order for trust-plane files).
3. **Tasks in progress.** None; tree should be clean after the local commit.
4. **Tasks pending (explicitly not done).** No push, no release/tag, no `.deb`
   rebuild/install for this change (operator confirmation required); sibling
   propagation of `task_tree.py`/`action_monitor.py`/Swarm Activity not started;
   optional future opt-in asynchronous lead/helper execution adapter over
   `TaskBoard`; harness-level tool-call interception (inside external CLI
   harnesses) remains a boundary.
5. **How to resume.** Read this section, `docs/research/fable-5-2-learnings.md`,
   `docs/OPEN_GAPS.md` final section, then run the full suite from
   `development/code` with `python3 -m pytest -q` (verified **4078 passed,
   5 skipped** after the final doc/spec/guide sync). For trust-plane edits,
   split into two commits or amend after
   `python3 scripts/control_plane_manifest.py --write` because
   `verify_control_plane` compares the manifest to `HEAD`. Complete copies in
   the live spec were resynced with `scripts/spec/resync_complete.py`; archive
   spec copied byte-identically; generated man/reference/PDF/French checks pass.
   Do not push or publish releases until the user explicitly confirms.

## Task-tree integration + selectable `swarm_tasktree` mode (2026-12-24)

1. **Goal.** Follow the Fable 5.2 lead/helper task-tree workflow in two steps:
   (1) use the shared task tree to improve existing engine/phased/pattern runs,
   then (2) ship it as a fully selectable AC mode where the operator sets up
   their own lead/helpers exactly as the blog did.
2. **Tasks completed.** Added `adverge/orchestration/task_coordination.py` and
   wired default-on (opt-out `coordination: false`) task-tree coordination into
   `engine.run_plan`, `swarm_phased` and pattern calls via `TaskTreeRun`
   (`TaskBoard` with deferred roll-up across rounds, claim leaves, honest failed
   notes/releases, budget reminder mirroring, `coordination` result block).
   Added `adverge/modes/swarm_tasktree.py` (lead/helper mode: planning,
   announcements/assignments/notes/subtasks/landed, claim leases, bounded split,
   land/roll-up, lead review/reassignment, synthesis, budget/reminders, monitor,
   resume, gap report), registered as `Swarm · Task Tree` (floor 2) in
   aliases/registry/orchestrator/DEDICATED_RUNNERS/membership/stage-modes/ac/
   TUI/CLI, and added docs (`docs/swarm_tasktree.md`, README, ARCHITECTURE,
   MODE_NAMING, mode-floors, USER-RUNBOOK, SWARM_TOPOLOGIES,
   `docs/research/fable-5-2-learnings.md`).
3. **Tasks in progress.** None after closeout: manifest regenerated and
   committed, complete-copy spec resynced and archive byte-identical, generated
   guide reference/man/PDF/French checks clean, full suite **4089 passed,
   5 skipped** (361 s, `/tmp/opencode/research_full_tasktree.log`), manifest
   **PASS 25 files anchor head**, worktree clean.
4. **Tasks pending (not done).** No push, no release/tag, no rebuild/install
   (operator confirmation required); sibling propagation not started.
5. **How to resume.** Run `python3 -m pytest -q` from `development/code` after
   the manifest commit; targeted suites: `tests/test_swarm_tasktree_mode.py`,
   `tests/test_task_coordination.py`, `tests/test_swarm_task_tree.py`,
   `tests/test_swarm_phased*`/`test_ams_phased*`, `tests/test_mode_*.py`,
   `tests/test_adverge_tui*.py`. Trust-plane notes: engine/aliases/registry/
   orchestrator/membership/policy/stage_modes/ac/TUI files are control-plane or
   complete-copy/contract files; commit code, run
   `scripts/control_plane_manifest.py --write`, amend, then run
   `scripts/spec/resync_complete.py` and copy the archive spec. Do not push or
   publish releases until the user confirms.

## Task Tree roles, harness routing UI and full integration (2026-12-24)

1. **Goal.** Make the selectable Task Tree mode work with the product's diverse
   roster harnesses, provider/model/harness mappings and AC agent-plan UI/UX —
   not an isolated custom-agent list — and bring the full AGENTS.md housekeeping
   set (docs, diagrams, guides, complete copies, tests, manifest) along.
2. **Tasks completed.**
   - `agent_plan.py`: Task Tree roles = `lead` + `helper-1..helper-N-1` bijection
     over selected harnesses; resolver fills missing slots with warnings;
     validation refuses duplicates/unknown/out-of-range/outside-selection and
     team size < 2.
   - `swarm_tasktree.py`: mode plan-derived agents from roster harnesses and
     roles; resolves each role harness route before board creation (refuses
     `tasktree_route_unavailable` naming harness + Settings → Providers &
     routing); records `roles`, `agents`, `routes`, `agent_plan`,
     `agent_attempts`; writes `result.json`; handles operator stop; custom
     `lead`/`helpers`/`agents` retained as advanced/direct form.
   - UI: `agent-plan-panel.js` Task Tree team size, lead/helper slot editor with
     two-slot swap, per-role route preview, providers link, preferred/fallback
     hidden for Task Tree, engine-default preview fixed; `settings-page.js`
     Task Tree role column + team summary + link; `settings-map.js` ledes;
     `ask-composer.js` Task Tree summary/option wording; i18n en+fr key
     (`research.ask.mode_tasktree`, 607 keys each); CSS `.pf-role-route`.
   - Backend: `agent_plan_routes.py` GET includes `routes`/`routes_error`;
     `providers_routes.route_rows/routes_payload` include `task_tree` and
     `task_tree_roles`; `cli.py` dispatches Task Tree via `run_pipeline`
     (`_run_tasktree`) with payload keys and exit code; `pipeline_hook.py`
     delegates; `research_routes.py` reports Task Tree status (`_latest_tasktree_path`,
     `_tasktree_summary`); `ask_routes.py` stop/recovery awareness;
     `run_record.compact` agent count fallback; `run_swarm_tasktree` writes
     `result.json`.
   - Docs/diagrams/guides/complete copies as recorded in `OPEN_GAPS.md` final
     section; user-guide reference/man/PDF/French regenerated; spec complete
     copies resynced, archive byte-identical.
3. **Tasks in progress.** Final closeout: manifest regeneration commit, full
   suite, remaining-test verification, record evidence in OPEN_GAPS/HANDOFF.
4. **Tasks pending (not done).** No push/tag/release/rebuild/install (operator
   confirmation required); sibling propagation not started; Task Tree direct
   calls do not spawn CLI harnesses (documented boundary).
5. **How to resume.** Read this section and `docs/OPEN_GAPS.md` final section;
   run `python3 -m pytest -q` from `development/code` after the manifest commit.
   Targeted suites: `tests/test_tasktree_roles_routing_ui.py`,
   `tests/test_swarm_tasktree_mode.py`, `tests/test_task_coordination.py`,
   `tests/test_agent_plan.py`, `tests/test_provider_harness_routes.py`,
   `tests/test_part341_console_density.py`, `tests/test_part345_locale.py`,
   `tests/test_part346_docs.py`, `tests/test_part373_research_workbench.py`,
   `tests/test_part398_console_closure.py`, `tests/test_part495_launcher_spec.py`,
   `tests/test_sequential_entry.py`. Trust-plane rule: edit → commit →
   `scripts/control_plane_manifest.py --write` → amend/commit. Guide regen after
   code edits: `scripts/user_guide_contract.py`, `scripts/user_guide_man.py`,
   `scripts/user_guide_pdf.py`, `scripts/build_guide_fr.py`; resync spec copies
   with `scripts/spec/resync_complete.py` then copy live spec to archive.
   Do not push or publish releases until the user confirms.

## Mode-neutral visualizations across swarm modes (2026-12-24)

1. **Goal.** Remove the hidden dependency between the new task-tree work and
   the visualization surfaces so Swarm Activity, Live Swarm Map, research status
   and TUI lanes keep working when the operator switches the saved swarm mode
   (convergence/solo/relay/sidekick/verifier ↔ sequential ↔ phased/pattern ↔
   task tree), without adding fabricated data or a second projection store.
2. **Tasks completed.**
   - `swarm_activity.py`: generic attempt normalization (`agent_attempts`,
     `steps`, `phase_calls`, `phases/report.json`, pattern `calls`/report),
     recursive bounded invocation discovery with generic-harness role fallback,
     unmatched-attempt merge, mode-neutral agent seeding, `stage_label` and
     `record_source`; mode guess from task id removed.
   - `swarm_map.py`: lazy activity fallback when graph/runtime units are absent,
     report-aware candidate discovery; `swarm_phased.py` persists `result.json`;
     `run_record.compact` agent-count fallbacks; `research_routes._phased_summary`
     + latest/phased status branch; `ask_routes` generic
     `RESULT_TERMINAL_STATUSES` for stop/recovery; `swarm_tasktree` attempts carry
     phase+kind.
   - Follow-up surgical pass: added mode `verify`/`select` flags to the modes
     API and fixture, TUI `mode_plan` + mode-derived rounds phase line, and
     generic AC-engine result status + latest selection in `research_routes`.
   - `swarm-activity.js`: `stage_label` labels, renders nodes without flows,
     honest no-flow text. TUI: tasktree fixture, coordination fallback, missing
     tree message, cross-mode tests.
   - Docs/diagram/guides/spec complete copies + archive synced; count-marker
     sweep fixed (`agent-plan-panel.js`, `settings-page.js`).
3. **Tasks completed verification / in progress.** Targeted suite **282
   passed** (42.68 s); full suite **4107 passed, 5 skipped** (365.18 s,
   `/tmp/opencode/research_full_vis_robust.log`). Follow-up surgical pass
   targeted **204 passed** (42.15 s); full suite **4108 passed, 5 skipped**
   (367.49 s, `/tmp/opencode/research_full_vis_robust2.log`); guide
   contract/man/PDF/French checks clean; spec complete copies identical
   (78/78) and archive byte-identical. Final closeout: manifest regenerate/check
   and local commit.
4. **Tasks pending (not done).** No push/tag/release/rebuild/install; sibling
   propagation not started.
5. **How to resume.** Read this section + `docs/OPEN_GAPS.md` final section.
   Targeted suites: `tests/test_visualization_robustness.py`,
   `tests/test_swarm_activity.py`, `tests/test_swarm_map_runs.py`,
   `tests/test_adverge_tui.py`, `tests/test_adverge_tui_matrix.py`,
   `tests/test_tasktree_roles_routing_ui.py`, `tests/test_swarm_tasktree_mode.py`,
   `tests/test_ams_phased_mode.py`, `tests/test_sequential_entry.py`,
   `tests/test_part365_ask.py`, `tests/test_part380_plural.py`,
   `tests/test_task_coordination.py`, `tests/test_swarm_task_tree.py`,
   `tests/test_part341_console_density.py`, `tests/test_part345_locale.py`,
   `tests/test_part346_docs.py`. After docs changes regenerate guide scripts,
   run `scripts/spec/resync_complete.py`, copy live spec to archive, and after
   tests run manifest write/amend/check. No push or release until user confirms.

## Naming clarification and cross-repo propagation (2026-12-24)

1. **Goal.** Confirm today's coordination/safety work does not hardcode a model
   named in the source study, and propagate today's improvements to the other
   four sibling repositories per their AGENTS.md files.
2. **Completed here.** Verified no runtime/config/provider/harness/agent-plan
   entry names Fable; reworded code comments and docs to neutral study wording
   and added an explicit naming note to the learnings doc. No routing changed.
   Verification: runtime/config grep no matches; manifest PASS (25 files);
   spec complete copies 78/78 identical; guides clean; full suite **4108
   passed, 5 skipped** (364.05 s, `/tmp/opencode/research_full_naming.log`).
3. **In progress.** Four sibling propagation tracks (coding, job-search,
   supervisor-prep, study-prep) are running; each records its own evidence and
   local commit per its AGENTS.md.
4. **Pending (not done).** No push/tag/release/rebuild/install; workspace-wide
   `verify_release_sync.py` cannot pass until the user explicitly confirms those
   external steps.
5. **How to resume.** Read this section, verify sibling commits with `git -C
   <sibling> log -1` and their OPEN_GAPS/HANDOFF sections; run targeted tests
   for docs/spec after comment/doc edits. Do not push without confirmation.

## Neutral GUI pass + tooltip copy cleanup (2026-12-28)

1. **Goal.** Reduce UI text bloat in all five web/native surfaces without regressing functionality, preserve light/dark switching, and align neutral palette, spacing and typography with the architecture-slide visual system.
2. **Completed here.** Research helper copy moved to short labels/native tooltips; hidden mode/stage notes; agent-plan summary removed from the first view; refreshed README screenshot; spec complete copies resynced (78/78).
3. **In progress.** Sibling GUI passes are complete on disk (coding neutral tokens/purpose titles, job-search graphite tokens/copy trim/native GTK, supervisor graphite tokens/copy trim/native/TUI palette, study graphite tokens/sans UI/trimmed hubs/native theme); verification and package refresh are next.
4. **Pending.** Rebuild/install/publish all five, force-update snapshots/tags/releases, rerun workspace `misc/verify_release_sync.py` to `ALL_OK=True`.
5. **How to resume.** Read this section and each sibling `docs/OPEN_GAPS.md`; run targeted GUI/doc suites, commit docs, rebuild/reinstall/publish all five, then run the workspace gate. Light/dark tokens remain in each theme block; do not change `pf-tokens.css` ramp values.

## Pill/label clipping audit (2026-12-30)

- **DEF-RESEARCH-001** — `.pf-inspector-name` collapsed to 16px (ellipsis) when a long value was present at 1440px; inspector grid now shares tracks and values wrap.
- QA ledger: `docs/qa/EXHAUSTIVE_COMPUTER_USE_QA_2026-12-30.md`.

## Heading de-duplication (2026-12-30, live follow-up)

1. **Goal.** Stop repeating the selected destination label as the hub heading.
2. **Completed.** DEF-RESEARCH-002: visible hub headings use destination descriptors; hidden h1 retains destination title for Part 348 fixture; i18n EN/FR ledes shortened. Part 348 + navigation tests 21 passed; installed live headings verified across `/research`, `/runs`, `/library`, `/observatory`, `/settings`.
3. **In progress.** None.
4. **Pending.** Rebuild/reinstall/publish research and run the five-repo gate.
5. **Resume.** Open the five destinations; run `python3 -m pytest -q tests/test_part348_workbench.py tests/test_part337_navigation.py tests/test_ui_noise_defaults.py`; rebuild/publish.

## Cross-repo AC mode integrity audit (2027-01-01)

1. **Goal.** Make every research AC mode a real synthetic workflow with inspectable call roles, retrieve and persist the effective source route, and make sequential/task-tree operable from a seeded harness registry.
2. **Completed.** Commit `ef78ba2ceb` plus follow-up: `swarm_phased` now runs explorer-1/explorer-2/prover/judge; `swarm_verifier` runs three candidates plus a real verifier call; request record is rewritten with the classified source route (`web` for the open-ended culture prompt); installed launcher seeds `agents.yaml` from the packaged template; config bootstrap repairs an authoritative matrix with no assigned cell; sequential/task-tree receive retrieved evidence; task-tree excludes unrouted harnesses; retrieval state (`references`, `magero_state`) resolves under user state instead of dirtying the caller's git tree.
3. **Evidence.** Focused mode/config/route/doc suites passed (61 + 29 + 112 final); research matrix: solo completed with synthesis (2 sections) after abstention calibration; relay 3 sections, sidekick 2, convergence 4, verifier 1 from 4 roles/calls 10, phased 4 from 4 roles/calls 10; tasktree completed ACCEPT with 7 calls; sequential started retrieval + clean-tree baseline with evidence injected but its external harness step exceeded the 6-minute matrix cap.
4. **Residual.** Research sequential is dependent on external harness latency; the chain itself is unit-tested. Tasktree adversarial gate false positive on retrieved evidence was fixed by parsing the operator task, not retrieved evidence, as spec. Package closeout completed (see below).
5. **Resume.** Read this section and `OPEN_GAPS.md`; run `python3 -m pytest -q tests/test_research_ac_panel.py tests/test_config_bootstrap.py tests/test_sequential_entry.py tests/test_part401_stage_modes.py tests/test_research_mode_contract.py tests/test_part346_docs.py tests/spec/test_complete_copies.py`; `python3 scripts/spec/resync_complete.py --check`; `python3 scripts/control_plane_manifest.py --check`.

## Package closeout (2027-01-01)

- **Completed.** Rebuilt and installed research `9.10.118` from clean HEAD; installed `/usr/lib/peerforge/BUILD_INFO.json` matches HEAD with `dirty:false`; service active and `/research` returned HTTP 200; local release assets refreshed and published as a code-rooted snapshot/tag/release; workspace gate passed `ALL_OK=True`.
- **Verify:** `cat /usr/lib/peerforge/BUILD_INFO.json`; `python3 misc/verify_release_sync.py` (from the workspace root).

## All AC modes matrix + sequential evidence grounding (2027-01-02)

1. **Goal.** Make every AC mode in this repo complete end-to-end on the installed package without weakening adversarial or verification gates.
2. **Tasks completed.** Fixed winner-only adversarial diff scope; labelled retrieved evidence and grounded AC prompts; required sequential `answer.md` and one-source-per-sentence grounded prose; skipped gate repair for sequential/tasktree so chain reports are preserved; synced control-plane manifest. Matrix evidence: all 8 modes completed on installed build `94c3d61` (solo, relay, sidekick, convergence, phased, verifier, tasktree ACCEPT, sequential completed).
3. **Tasks in progress.** None.
4. **Tasks pending.** Package rebuild/install/publish and five-repo gate are executed after this documentation commit; no feature code pending.
5. **How to resume.** `cd development/code && python3 -m pytest -q tests/test_sequential_cli_task.py tests/test_part339_research_hook.py`; `python3 scripts/control_plane_manifest.py --check`; `bash scripts/build_deb.sh`; install, refresh release assets/snapshot, then run `python3 misc/verify_release_sync.py` from the workspace root. Read `OPEN_GAPS.md` and `design/specs/` archive sync rules before spec edits.

## Real-work validation: AC retrieval + official-source answer (2027-01-02)

1. **Goal.** Validate that the product performs real research work, not just toy prompts, using a real official-source question on the installed package.
2. **Tasks completed.** Fixed ranked evidence consumption, numbered-question query planning and lead merging, controller probe scoping to allowed source types, compact query-relevant evidence snippets with adjacent context and a 24-block budget, tasktree long-evidence prompt budgets, and sequential-only `answer.md` guidance. Real `swarm_tasktree` run completed with `ACCEPT`, returning UKRI 2026/27 minimum full-time doctoral stipend **£21,805** and University of Manchester AMBS 2026/27 UKRI maintenance stipend **£21,805** from official UKRI/University of Manchester pages. Focused suite **139 passed**; manifest PASS.
3. **Tasks in progress.** None.
4. **Tasks pending.** Final docs commit, package rebuild/install/publish, and five-repo gate run follow this documentation commit; no feature code pending.
5. **How to resume.** `cd development/code && python3 -m pytest -q tests/test_part373_research_workbench.py tests/test_query_understanding.py tests/test_tool_controller.py tests/test_tool_router.py tests/test_prompt_convergence_audit.py tests/test_sequential_cli_task.py tests/research/test_passage_scorer.py`; rebuild/install/publish and run `python3 misc/verify_release_sync.py` from the workspace root. Boundary: the external search provider may not surface a specific deep GOV.UK page; supply the URL or page content when exact-page retrieval is mandatory.
