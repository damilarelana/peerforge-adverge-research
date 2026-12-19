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

# Handoff — research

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

**Rocq4All verification contract (2026-12-17):** Locked in `design/specs/rocq4all_verification_contract_v1.md` with the four-guarantee table and truth-qualified learnings; documentation-only. Scope clarified: default local verified kernel checker service; Specification/assumptions/proof bridge remain orchestration/human-owned.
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
- Catalogue: `design/specs/final_output_content_patterns_v1.md`.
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

Read, in this order: `design/specs/task_understanding_and_artcraft_v1.md`,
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

Read, in this order: `design/specs/document_style_and_ui_adoption_v1.md`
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
`design/specs/document_style_and_ui_adoption_v1.md`.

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

Read, in this order: `design/specs/document_style_and_ui_adoption_v1.md`,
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
| Magnitude pattern slice | `design/specs/magnitude_pattern_adoption_v1.md` + `docs/diagrams/hardware_envelope.mmd`: the six rows are a read-only Hardware envelope on Connections; `present()` is the only projection, unknown is not zero, no key value | `tests/test_hardware_envelope.py` (32), `tests/test_connections_routes.py` |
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
sidecar. Decision record: `design/specs/program_artifact_adoption_v1.md`;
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
`design/specs/efficiency_gate_adoption_v1.md`; contract: `docs/EFFICIENCY_GATE.md`.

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
patterns are `design/specs/verification_spine_adoption_v1.md`; the register entry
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
| docs | `design/specs/verification_spine_adoption_v1.md`, `docs/ARCHITECTURE.md` § *Verification spine*, `README.md`, `docs/OPEN_GAPS.md`, `docs/MAGNITUDE_LOCAL_API.md`, the 2026-12-08 plan matrix |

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
