# Clean-up plan — PeerForge Adverge Research (`peerforge-adverge-research`)

**Status: plan v2 executed (2026-12-06).** The four-root migration is complete;
this file is the historical migration brief. The current plan is
`docs/plans/2026-12-07-p2-p6-and-trio-port.md`.

**Reviewed 2026-12-08:** this migration brief is historical; the current
closure state is below and in `docs/OPEN_GAPS.md` / `docs/handoffs/HANDOFF.md`.

## 1. What this repository is

operator research console: source gathering, adversarial research rounds, verification and a curated library.

The runnable POC is the **staged `production/` copy** (assembled from
`development/code`), not the repository root. `design/specs/audits/*_refimpl/`
fixtures are spec assets and stay untouched.

## 2. Four-root layout (the target)

```
peerforge-adverge-research/
  design/
    specs/   end-to-end spec that can rebuild development from scratch: the
             v9.10 spec, architecture/design decisions, diagrams, UX/design
             system, guidelines, API contracts
    data/    persistent canonical data, never deleted:
             historical/  preservation copy of the historical private folders
                          (kept private, gitignored, mode 0700)
             seed/        public-provenance content that may ship (only where
                          the product has any)
  development/
    code/    source of truth: runtime code, tests, FOUNDATIONS, packaging,
             build scripts, dev tooling, native sources, user-guide sources
    data/    developer test uploads/fixtures/outputs (ignored; private local
             test material lives here and nowhere else)
  production/
    code/    assembled staging install copied from development/code by the
             build; the live test target; wiped per test cycle
    data/    disposable test data seeded from design/data (+ development/data
             fixtures); wiped per test cycle
  releases/
    vX.Y.Z/  final .deb(s) + checksums/signatures
    work/    ephemeral build staging (gitignored, wipeable)
  README.md VERSION LICENSE AGENTS.md .gitignore .github/    # root meta files
```

Pipeline: `development/code` → build → `production/code`+`production/data` →
live test → package → `releases/vX.Y.Z/`. Edited source exists only in
`development/code`; `production/` is never hand-edited; `design/` is never read at
runtime; private data never enters a deb.

## 3. Why (measured defects in this repository)

The deb today ships:

| shipped tree | files | why it is wrong |
|---|---|---|
| `design/` | 883 | design/spec material shipped into every install |
| `references/` | 7 593 | operator's curated source shelf (documents) |
| `docs/` | 302 | mixes runtime user guide with plans/tracking |
| `scripts/` | 72 | mixes the runtime verifier with build/QA/spec tooling |
| `tests/` | 9 | development tests |
| `tasks/` | empty dir | runtime state location |
| runtime code (`adverge/`, `peerforge/`, `gui/`, `config/`, `assets/`, `bin/`) | 2 588+ | legitimate |

Tracked/untracked risk material:

- untracked but large: `tasks/` 676 MB (runs), `references/` 88 MB (sources), `build/` 5.4 GB, `native-gui/` target 1.4 GB.
- tracked run/build material: `workspace/` 47 files, `artifacts/` 1, `dist/` 8.
- design→runtime coupling: the observatory reads `design/specs/audits/*.json` (`gui/backend/main.py:467+`) and `adverge/config.json` names `eval_set_path: design/spec/audits/research_eval_set.jsonl`.

Problems this fixes: private documents could be published; debs are far larger
than runtime needs; design/dev material is indistinguishable from runtime; and the
historical folders make it impossible to say what a fresh install needs.

## 4. Historical folders — preservation and privacy isolation

These folders have existed since the project start and are ~80% likely to contain
private data. They must never be packaged and must be isolated like the API keys
(keys live outside the checkout and a fresh install asks the user for them; these
documents are the same kind of operator-supplied material).

Only `scripts/` exists at the repo root among the six historical folders
(103 files, 70 tracked, 1.3 MB). `credentials/`, `context/`, `guidelines/`,
`plans/`, `prompts/` are absent; their historical equivalents are already design
material: `design/` (specs/audits/diagrams), `docs/plans/` (4 files),
`docs/ARCHITECTURE.md`, `docs/MODE_NAMING.md`.

| historical folder | present | likely private | disposition |
|---|---|---|---|
| `scripts/` | yes | mixed (PII scan: 20 name-like tokens, 1 email, 4 home paths) | triage per file: runtime verifier + launcher helpers → `development/code/scripts`; build/QA/spec tools → `development/code/scripts` (dev); historically personal one-offs → preservation vault |
| `docs/plans/` | yes | low | design history → preservation vault copy; current design → `design/specs/` |
| `design/` (existing) | yes | low | specs/audits/diagrams → `design/specs/`; eval harness → development; eval report data → design/data/seed or runtime asset |

**Preservation rule (do this first, before any restructuring):** copy the existing
folders into `design/data/historical/` unchanged, verify the copy byte-for-byte,
and leave the originals in place until the agent's clean-up is verified. Folders
listed as absent are simply skipped; where the historical equivalent lives
elsewhere (e.g. `docs/plans/`, `design/` in the research/coding repos) that
equivalent is preserved instead. The preserved tree is `chmod 700`, gitignored
(never committed), and never packed into a deb.

## 5. Mapping into the four roots

- **`design/specs/`** ← current design material: `design/` (specs, audits, diagrams), `docs/ARCHITECTURE.md`, `docs/MODE_NAMING.md`, `docs/patterns.md`, `docs/POC_MAP.md`
- **`design/data/`** ← preservation vault of the historical folders above, plus
  (where applicable) audited public seed content: no user-generated shippable content; eval report data may move to `design/data/seed` after audit (decision pending)
- **`development/code/`** ← all edited source and development material:
  runtime trees (`adverge/`, `peerforge/`, `gui/`, `config/`, `assets/`, `bin/`, the runtime script subset, `docs/user-guide/`, native-gui sources) plus development material (`tests/`, `packaging/`, `deploy/`, `tools/`, `integrations/`, build/QA/spec scripts, native build output)
- **`production/code` + `production/data`** ← assembled by the build from
  `development/code` (+ `design/data/seed`); disposable test target
- **`releases/vX.Y.Z/`** ← final packages from the packaging step
- **outside the repo** ← private operator data and run state: `tasks/`, `workspace/`, the `references/` shelf, run artifacts and build outputs

## 6. Isolation and re-ingestion after install

The application must run on a fresh install with **empty user data** (only the
audited public seed, if any), just as it runs with no API keys until the user
supplies them:

- private `context/`/`credentials/`-type material stays outside the package in
  `~/.local/share/peerforge/<product>/data/uploads` (0700); the packaged app has a
  `data/` skeleton only;
- the existing onboarding/ingestion UI guides the user: which documents to upload,
  where they go, accepted formats, and an empty-state checklist (no new screens
  needed — extend the existing ingestion/settings pages); ship
  `docs/UPLOAD_GUIDE.md`;
- `postinst` creates the data skeleton (owned by the install user) and prints the
  guide, never copying private files;
- re-ingestion path: There is no user-document ingestion in this product. The preserved
historical material is for audit/provenance only; nothing needs re-ingesting for
the application to run. The runtime needs no private files, so a fresh install
starts with empty `tasks/` and the operator's own `references/` shelf added later
(via its normal source-adding flow).
- the `design/data/historical` vault is the operator's private archive; after a
  fresh install they re-upload the documents they want the new installation to
  use (the vault is not read by the app).

## 7. Step-by-step approach for the AI agent

**Phase 0 — preservation (safe, first).**
1. For each existing historical folder: copy to `design/data/historical/<name>`.
2. Verify with `diff -rq`/hashes and record sizes; `chmod -R 700 design/data`; add
   `design/data/historical/` to `.gitignore` (never commit private copies). If
   `design/data/seed/` exists it is the only committable part, guarded by a
   provenance manifest.
3. Never delete the originals in this phase; only copy.

**Phase A — freeze the boundary (tests only, no moves).**
Add `tests/test_tree_contract.py` (production code must not import/read `design/`
or `development/`; `design/` has no runtime readers) and
`tests/test_deb_payload_allowlist.py` (payload must contain only production code +
user docs + `seed/`; no `design/`, `development/`, historical folders, uploads,
run state, tests). Both should be red on today's layout, with zero behaviour change.

**Phase B — split mixed trees and isolate private data.**
Split `scripts/` (runtime → `development/code/scripts`; dev/QA/build → development;
historical → vault), `prompts/` (generic runtime prompts → development/code;
personal prompt texts → user data/vault), and `docs/` (user docs vs design vs
tracking). Untrack private data (keep local copies), add `.gitignore` entries, and
introduce the data-root env contract (`PF_<PRODUCT>_HOME`/`_DATA`, defaults to XDG;
source checkout keeps historical relative paths). Move run state (tasks/ledger/
results/logs) outside the checkout by copy→verify, never delete.

**Phase C — assemble `production/`.**
Build step copies `development/code` + `design/data/seed` into `production/code`
(+ empty `production/data`); run the app from `production/`; update imports,
launchers, systemd units, GUI static roots, native builds and POC maps; spec
amendment for the layout (research PART 491 / coding PART 427 equivalent).

**Phase D — `development/` and `design/`.**
Move tests/FOUNDATIONS/packaging/build scripts/user-guide sources/dev docs into
`development/code`; move design docs/specs into `design/specs`; keep
`development/data` for local fixtures. `releases/work` replaces `build/`,
`releases/vX.Y.Z` replaces `dist/`; remove build outputs from git.

**Phase E — packaging and release.**
Builders stage only `production/`; package tests enforce the allowlist; `postinst`
creates the empty data dir and prints the upload guide; final debs go to
`releases/vX.Y.Z/` with checksums.

**Phase F — docs, guides, suites, gates, commit.**
Update README/ARCHITECTURE/user guides (all formats), diagrams, POC maps,
registers; run all suites, spec cursor/POC map/mode gates, secrets scan; rebuild
debs (do not reinstall); commit on `main`.

## 8. Acceptance criteria

- Deb payload contains no design/development/historical/private/run-state trees
  (enforced by test); `releases/` holds only versioned packages.
- App runs from `production/` and from a fresh deb with empty data; first run
  seeds only audited public content.
- `design/specs` has no runtime readers; private material exists only in the
  vault (gitignored, 0700) and the operator's XDG data dir.
- Keys unchanged: secrets store outside the repo, loader refuses in-repo stores,
  payload scan clean.
- All existing tests/gates green; shared files byte-identical where pinned.

## 9. Risks

- **Data loss:** copying/moving user documents; mitigation is Phase 0 copy +
  `diff -rq` verification, originals kept until Phase F.
- **Git history:** the historical private files are already in past commits;
  untracking does not remove them from clones. History rewrite (`git filter-repo`)
  is destructive and needs explicit approval.
- **Design/data is private:** if `design/data/historical` is committed, the
  private content enters git. It must be gitignored (or encrypted); the deb build
  must never read it.
- **Breakage:** moving runtime code hits imports, units, GUI paths, native builds
  and spec pins; phased moves + boundary tests + the checkpoint tag
  (`checkpoint/2026-12-04-pre-next-request`) are the rollback path.
- **Old debs:** already-built debs still contain the private/design content; do
  not distribute them until rebuilt from the cleaned tree.
- **Partial state:** resume from the last phase commit; never hand-edit paths.

## 10. Manual steps the operator can do now

Safe and reversible (no code changes, improves privacy immediately):

```bash
# 1. Back up the repository once (exclude giant build dirs), then do the
#    preservation copy below; stop the app before later moves.
tar -C .. -czf ~/peerforge-backup/peerforge-adverge-research-$(date +%F).tgz     --exclude=peerforge-adverge-research/build --exclude=peerforge-adverge-research/dist --exclude=peerforge-adverge-research/.git     --exclude=peerforge-adverge-research/node_modules peerforge-adverge-research
```

**Preservation commands for this repo:**

```bash
cd /opt/peerforge
mkdir -p design/data/historical
# only the folders that actually exist here
cp -a scripts design/data/historical/
cp -a docs/plans design/data/historical/docs-plans 2>/dev/null || true
# design material is already under design/: preserve a copy of it first
cp -a design design/data/historical/design 2>/dev/null || true
# record what was preserved (hashes/sizes), keep it private
chmod -R 700 design/data
```

**Do not do manually:** renaming runtime trees, changing build-script include
lists, moving runtime prompts/tokens/eval data, or rewriting git history — those
need source edits the agent must make.

## 11. Assumptions / decisions the agent will use unless told otherwise

- Four-root layout as in §2; root meta files stay at the repository root.
- `design/data/historical/` is private, gitignored and 0700; public ship-able
  content goes to `design/data/seed/` with a provenance manifest.
- Private documents are supplied by the operator after install (XDG data dir);
  the packaged app ships an empty data skeleton and an upload guide.
- Existing local data is copied, verified, then the operator decides whether to
  delete the originals; the agent never deletes user data.
- Debs are rebuilt after the cleanup and are not reinstalled as part of it.

## 12. Repository-specific notes

POC = the product tree; `design/specs/audits/*_refimpl/` fixtures stay untouched.


## Execution status (2026-12-06)

- **HEAD:** `a442488`; **suite:** 3298 passed / 4 skipped (with compatibility links present); **current package:** 7.3 MB (releases/work; versioned in releases/v9.10.75/).
- **Done:** Phases 0 (preservation vault), B (privacy isolation/untrack), E (clean payload + upload guide), C (runtime/dev trees under development/code), builder output under releases/work, read-only path migration, state-path refactor for non-fenced modules + import-time state overrides for the three spec-fenced modules, link-free tooling bootstraps.
- **Remaining:** Remaining link-removal blocker: convert the residual cwd-/root-relative literals in tests/tools in committed groups (each with resync_complete.py + spec archive copy + guide regeneration + trust reseal), verify green with links present, then remove the 15 compatibility links in groups (OPEN_GAPS §102 R2/R3, §104/§105).

The self-contained cross-repo execution brief lives in the research repository at
`development/code/docs/OPEN_GAPS.md` §102 (and §104/§105 for the research pilot),
with the companion summary in
`development/code/docs/handoffs/ADVERGE_MEDIA_CONJECTURE_HANDOFF.md` §21.79. Read
those first; they carry the invariants (shared pinned files, trust reseal order,
spec/complete-copy/guide regeneration, payload allowlist), the per-repo mappings,
the execution order (research → supervisor → job → study → coding), verification
commands and acceptance criteria.

## Anti-repeat migration checklist (learned the hard way from research)

Apply these rules to every remaining repository BEFORE declaring the migration done.
They exist because the first research pass left scratchpads and spec-pinned files
at the root, which is exactly what must not repeat.

1. **No scratchpads at the root, ever.** `dist/`, `build/`, `stage/`, `test-output*`,
   `results/`, `tasks/`, caches, logs and generated reports must end up in
   `releases/work` (build staging), `releases/shared` (shared artefacts),
   `development/code/.pytest_cache` (pytest cache_dir), or XDG state. Delete them
   before the final commit and verify with `ls -A` after a full test run.
2. **Move and delete in the same pass.** Every old top-level directory is either
   moved into `design/`, `development/code`, `production/` or `releases/`, or
   deleted. Do not leave empty four-root markers or old trees behind (the empty
   markers were themselves confusing and had to be removed from four repos).
3. **Root may keep only four folders + project meta.** Meta = README, VERSION,
   AGENTS/GEMINI docs, `.git`, `.github`, `.gitignore`, pytest/conftest config,
   plus only those root files the **spec pins** (research: `agents.yaml`,
   `agents.example.yaml`, `install.sh`). A file that is not spec-pinned and not
   meta moves. Moving a spec-pinned file requires a spec amendment, not a silent
   move; document the exception in this plan.
4. **No tracked compatibility symlinks.** Tests that still need the historical
   root names get them from a `conftest.py` that creates them at import, removes
   them in `pytest_sessionfinish` and `atexit`, and leaves no link behind. Verify
   `find . -maxdepth 1 -type l` is empty after the suite.
5. **Tests: marker root, not depth.** Replace `Path(__file__)...parents[n]` and
   `.parent.parent` with the marker `_repo_root()` helper; migrate every test
   module in the same commit. A half-migrated test root produces dozens of
   misleading failures.
6. **Builders: app root in, release out.** Builder sources `development/code`,
   reads version/README from the repository root with a fallback, and writes
   `releases/work/<version>`. Never recreate `dist/` or `build/`.
7. **Trust and audit tools need path translation.** `harness_trust` must resolve
   the marker checkout and translate committed paths to `development/code/<rel>`;
   `control_plane_manifest.py --write` must seal the moved files; the audit tool's
   runtime root is the app root while its spec/design root is the checkout. Reseal
   after the final commit and check `--check` prints the HEAD anchor.
8. **Scrub audit-scanned docs.** Vendor identifiers, stale spec paths and hidden tool dirs
   style tokens in moved reports trigger the purge audit. Archive old drafts and
   reports under `design/specs/legacy/` (outside the runtime scan) and keep
   development documentation free of prohibited identifiers.
9. **Cross-repo tests must be layout-aware.** Research/local-model/spec tests read
   sibling trees. Resolve a path as `<sibling>/<rel>` first, then
   `<sibling>/development/code/<rel>` (or create session-only sibling links). Do
   not edit the sibling repos just to satisfy one repo's tests.
10. **State and seeds go to the right root.** Operator state to XDG (or the
    documented data dir); public seed material to `design/data/seed` with manifest
    and provenance; never ship private data or leave it at the root.
11. **Trust/spec order after every change:** commit -> `spec/resync_complete.py`
    -> copy live spec to `archive/` -> regenerate guides -> reseal trust -> commit
    seal -> full suite from the repo root.
12. **Root-owned leftovers:** a `dist/` built with sudo cannot be deleted as the
    user. Prefer non-root builds; if one exists, the operator must run
    `sudo rm -rf dist` and the plan must say so.
13. **Final gate:** full suite green, payload allowlist green, `ls -A` shows only
    the four roots + meta (+ documented spec-pinned files), no symlinks, no
    caches, no `dist/`.

### Research-specific record
- Completed; this repo is the migrated reference. Mistakes corrected here:
  root `dist/` scratchpad (moved to `releases/shared`), tracked compatibility
  symlinks (replaced by session-only conftest links), root caches (pytest cache
  moved under `development/code/.pytest_cache`), loose old handoffs (moved to
  `design/specs/legacy`), audit-flagged docs (scrubbed), cross-repo tests
  (layout-aware + session sibling links).
- Intentional root exceptions: `agents.yaml`, `agents.example.yaml`, `install.sh`
  (spec-pinned) and project meta. `releases/shared/` holds the signed shared
  artefact.

## production/ policy — disposable QA only

`production/` is **only** the temporary install/stage area for testing and QA of
the application. It is not a source tree, and nothing in it persists:

- `production/code/` and `production/data/` are generated staging and gitignored.
- Stage/install there, run QA, then delete the contents. Research:
  `python3 development/code/scripts/stage_production.py --clean`; other repos:
  delete `production/code` and `production/data`.
- Release build staging belongs in `releases/work/`; final packages in
  `releases/v<version>/`; operator state in XDG. No QA copy belongs in
  `development/`, `design/` or the repository root.
- Only `production/README.md` is committed. After QA, `production/` contains just
  that README (verify with `ls -A production`).

## Manual QA / security status (2026-12-06)

- Security: shared secrets and API keys are loaded only from
  `~/.config/peerforge/secrets.env` (0600) and per-product
  `~/.config/peerforge/env/*.env` (0600, dir 0700); the loaders refuse a path
  inside a checkout and never read a checkout `.env`. Rebuilt-packaged content was
  scanned: no secrets, credentials or private keys ship.
- QA: research's console was smoke-tested for real from `production/` (staged app,
  backend started, `/` 200 with the full page and `/api/v3/admission/status` 200
  JSON); `production/` was cleaned afterwards. Exhaustive click/theme/dropdown/
  navigation and multi-monitor testing of every page in every GUI is **not yet
  done** and must not be claimed; do it from `production/` next, then clean it.
- Font audit: keep the shared `--pf-fs-*` tokens; the known literal outliers are
  research (tokens only), coding (15x `13px`), job-search (many `11px`/`12px`),
  study (`12px`/`1em`), supervisor (legacy `--pf-c-*`). Normalise only after the
  visual QA pass so a styling change cannot break a window again.
- Debs: all five rebuilt and published in their release folders; no peerforge deb
  was installed, so there was nothing to uninstall.

## Final status (2026-12-06, second pass)

The repository is four-root and link-free: `design/`, `development/`,
`production/`, `releases/` plus root meta (`README.md`, `pytest.ini`,
`conftest.py`, `.gitignore`, `.github/`, `.pre-commit-hooks.yaml`) and the three
spec-pinned root files (`agents.yaml`, `agents.example.yaml`, `install.sh`).
`production/` holds only `README.md`. `find . -maxdepth 1 -type l` is empty.

Runtime state is outside the checkout: `state_location()` and the curated shelf
resolve under XDG (`~/.local/state/peerforge/adverge-research`,
`~/.local/share/peerforge/adverge-research`); the tracked sample shelf was
removed. The private preservation vault remains `design/data/historical/`
(gitignored, 0700).

Verification: full suite **3298 passed / 4 skipped**; guide reference, PDF, man
page and French page regenerated; spec complete copies resynced and archived;
trust resealed after the commit; the deb is rebuilt into `releases/work` and
published under `releases/v<version>/`. QA drove the real console, not a
simulation: theme, locale, all six destinations, AC-mode selection, plan
approval, a completed `swarm_solo` run with a final output, and the job/study/
supervisor sibling surfaces. Secrets are loaded only from `~/.config/peerforge/`
and an in-repo path is refused.

## Close-out (2026-12-06, final documentation pass)

- **Code HEAD:** `d1ae1b7` (this documentation commit follows it on `main`).
- **Root:** `design/ development/ production/ releases/` plus `.git`, `.github`,
  `.gitignore`, `.pre-commit-hooks.yaml`, `README.md`, `pytest.ini`,
  `conftest.py`, and the three spec-pinned root files (`agents.yaml`,
  `agents.example.yaml`, `install.sh`). `find . -maxdepth 1 -type l` is empty;
  `production/` contains only `README.md`.
- **Suite:** 3298 passed / 4 skipped. **Trust:** `PASS: 25 file(s) checked,
  anchor head`. **Payload:** 556 staged files, no design/development/state,
  no host path, no key-shaped string.
- **Package:** `releases/v9.10.75/peerforge-adverge_9.10.75_amd64.deb`,
  7,665,734 bytes, sha256 `fa15ee83f41e00dbfa1caf5958a795c71e077dc39bc35d91501933cc478c7159`.
  Not installed.
- **State:** XDG (`~/.local/state/peerforge/adverge-research`,
  `~/.local/share/peerforge/adverge-research`); the tracked sample shelf was
  removed; `state_location()` no longer falls back into the checkout.

## Remaining work (2026-12-06, third pass) — this supersedes "COMPLETE" above

The tree is four-root and the suite is green, but the **test harness is still at the
checkout root**: `pytest.ini` and `conftest.py`. That conftest re-creates the
historical tree as session symlinks, so the root is only "four roots plus project
meta" *between* runs. Removing it is the last structural step, and it is the one
the operator sees.

**Method — read OPEN_GAPS §119.1 before editing anything.** Before the four-root
move the checkout root *was* the application root, so `ROOT`, `_REPO_ROOT`,
`PROJECT_ROOT`, `_repo_root()` and bare relative paths all named one directory and
modules mix them freely. Convert **one module at a time** until it has a single
marker root and no bare relative path, then move the harness. Never rewrite by
pattern across the tree: the pattern is ambiguous precisely because the two roots
used to be one, and a blanket rewrite produces `development/code/development/code/…`
(measured cost: 98 failures across ~40 modules, OPEN_GAPS §118.4).

Steps, in order:

1. per-module marker conversion, with a green run after each group of modules;
2. `pytest.ini` → `development/code/pytest.ini`; delete the root `conftest.py`;
   put the `sys.path` bootstrap in `development/code/tests/conftest.py`; document
   `cd development/code && pytest` as the command;
3. add `tests/test_root_surface.py` — a root allowlist contract that fails on an
   unexpected entry, a symlink, a historical tree name, or a stray root harness
   (study ships the reference implementation);
4. reseal the control plane: commit → `control_plane_manifest.py --write` → commit;
5. rebuild the package afterwards so it matches HEAD (register §120, item 6).

**Do not lose a file while moving it.** The backup cross-check found **0 lost code
files** in this repository (OPEN_GAPS §119.2), and §119.3 is the destination map —
use it rather than inventing a location.

**Repo-specific:** ~266 path sites across ~54 modules; measured suite 3298 passed /
4 skipped at `f233159`. Four root files are **spec-pinned and stay**:
`agents.yaml`, `agents.example.yaml`, `install.sh`, `.pre-commit-hooks.yaml`. Moving
any of them requires a spec amendment, and `tools/spec/linter.py` checks
`.pre-commit-hooks.yaml` at the application root — so if it moves, that check moves
with it. Root meta after the harness leaves: the four roots plus `.gitignore`,
`.github`, `README.md`, and those four pinned files.

### Progress after the section above (2026-12-06, sixth pass) — DONE

Research is migrated. The checkout root is the four roots plus `.git`, `.github`,
`.gitignore`, `README.md`, and the four spec-pinned files; `pytest.ini` and the
import bootstrap live in `development/code`; the root `conftest.py` and its
sibling links are gone.

`cd development/code && pytest` -> **3305 passed / 4 skipped** (273 s);
`git status` empty after the run; `control_plane_manifest.py --check` PASS at
`6e85608`.

The work §122.3 called a blocker was the spec amendment: thirteen complete
copies re-mirrored in the live and archive specifications. It is recorded in
OPEN_GAPS §122.6 with the five remaining failure classes and their fixes.

### Final state (2026-12-06, seventh pass) — MIGRATION CLOSED

The checkout root is the four-root directory. The test harness lives beside the
suite, and nothing is resolved by depth, by cwd, or through a link.

| | |
|---|---|
| run command | `cd development/code && pytest` |
| suite | **3305 passed / 4 skipped** (273 s) |
| checkout root | `design/ development/ production/ releases/` plus `.git .github .gitignore README.md` and the four spec-pinned files (`agents.yaml`, `agents.example.yaml`, `install.sh`, `.pre-commit-hooks.yaml`). |
| symlinks at root | none |
| package | `releases/v9.10.75 (7.7 MB)`, payload allowlist green, not installed |
| trust | `control_plane_manifest.py --check` prints the HEAD anchor |

`pytest.ini` is at `development/code/pytest.ini`; the import bootstrap is the
`application/checkout import bootstrap` block at the end of
`development/code/tests/conftest.py` (import paths only — it contains no
`symlink_to`). `tests/test_root_surface.py` freezes the shape: the four roots and
the documented meta, no symlink, no historical name, no root harness, and a
bootstrap that creates no link.

The spec-carried complete copies of thirteen test/tooling files were re-mirrored in both
`design/specs/adverge_research_creation_plan_v9.10-spec.md` and its archive copy
(295 214 → 295 143 lines); `test_part386_spec.py::test_archive_is_byte_identical` holds.

**Verified after the migration.** All five suites were re-run at the final
commits — research 3305 / coding 2093 / study 1272 / job-search 3381 /
supervisor 6663, with 42 skips and 28 xfails and no failure (OPEN_GAPS §124).

**GUI and AC modes (closed 2026-12-08).** Every page was driven in Chromium and
the Tauri window, the report reader was added, and all six AC modes were measured
in §132 (159–390 s, each with a report or final output). Final suite 3388/4;
package `releases/v9.10.79`.
