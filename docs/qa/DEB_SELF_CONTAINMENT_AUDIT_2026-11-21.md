# Deb self-containment audit — all five applications (2026-11-21)

Question: the packages differ by two orders of magnitude in size. Are the small
ones genuinely self-contained installs, or are they launchers that only work
while the developer checkout exists?

Method: extract every deb with `dpkg-deb -x`; count shipped `.py`/`.js`/`.html`
files; read the maintainer scripts and systemd units; run the installed payload
with `env -i` (clean `PATH`/`HOME`/`PYTHONPATH`) and no checkout on the import
path; grep the payload for build-host paths (`/media/<user>`, `/home/<user>`).

## Findings before the fix

| Package | Size | App code shipped | Verdict |
|---|---|---|---|
| research 9.10.24 | 2.9 MB | 271 py / 37 js | **self-contained** code in `/usr/lib/peerforge`; Depends declare Python/GTK/WebKit; clean-env `serve` returned HTTP 200 |
| coding 9.10.22 | 5.0 MB | 824 py | code + native libs shipped; **but** server runtime packages (`fastapi`, `uvicorn`) were only Recommends, so a clean `dpkg -i` could install a server that cannot start |
| supervisor 0.1.16 | 50 MB | 849 py + `site-packages/` | **self-contained**, including bundled Python dependencies; Depends declare OS libs; clean-env imports OK |
| job-search 0.2.17 | **264 KB** | **0** | **broken**: launcher, system unit and vLLM unit hardcoded `/media/.../job-search` and a developer virtualenv; only worked on this machine |
| study-prep 1.5.23 | **420 KB** | **0** | **broken**: launcher hardcoded `/media/.../study-prep`; vLLM helper fell back to a developer virtualenv |

The user's suspicion was correct for job-search and study-prep: those were
launcher-only packages. Research, coding and supervisor already shipped their
application code (supervisor also ships its Python dependencies); coding was
dependency-incomplete for its server.

## Fixes

- **job-search 0.2.18**: ships `gui/`, `scripts/`, `adverge/`, `src/`, `config/`,
  `prompts/`, `models/`, README/requirements and the built-in wiki seed under
  `/opt/peerforge-job-search`; launcher/unit/default pipeline interpreter point
  at that prefix with `/usr/bin/python3`; developer-only scripts excluded;
  build-host paths scrubbed from the payload; vLLM unit uses `env vllm`.
- **study-prep 1.5.24**: ships `native_gui/`, `peerforge/`, `adverge/`, config,
  prompts, assets and uninstall script under `/opt/study-prep`; launcher uses
  that prefix; no developer-venv fallback; Node/MongoDB/vLLM remain explicit
  optional services.
- **coding 9.10.23**: `python3-fastapi` and `python3-uvicorn` moved from
  Recommends to Depends (both are in the Ubuntu archive), so a plain install can
  start the console server.
- **research 9.10.25, supervisor 0.1.17**: build-host paths scrubbed from the
  staged payload (spec/docs included), so the installed tree never references
  the maintainer's checkout.
- Each repo now has a packaging test that extracts the newest deb and fails if
  the payload lacks application code, points outside the installed prefix, or
  contains this builder's home or mount path.

## Final matrix (measured)

| Package | Size | Payload extracted | Code | Build-host paths | Clean-env check |
|---|---|---|---|---|---|
| research 9.10.25 | 2.9 MB | 18 MB | 271 py / 37 js | 0 | `serve` HTTP 200 with `env -i` |
| coding 9.10.24 | 5.0 MB | 26 MB | 824 py | 0 text (compiled native debug paths ignored) | `serve` HTTP 200 with `env -i` |
| supervisor 0.1.17 | 50 MB | 181 MB | 849 py + bundled deps | 0 | imports OK with `env -i` |
| job-search 0.2.18 | 2.6 MB | 9.7 MB | 222 py / 10 js | 0 | wiki server HTTP 200 with `env -i` |
| study-prep 1.5.24 | 672 KB | 4.2 MB | 64 py | 0 | native modules import with `env -i` |

The remaining size spread is payload, not dev-tree dependence: supervisor
bundles its whole Python dependency tree (~50 MB), job/study are small
stdlib-based apps, research ships a Rust window binary, coding ships native
libraries and the specification.

## Install-time verification (all five installed)

After rebuilding, all five were installed with `dpkg -i` and checked in place:
research 9.10.25, coding 9.10.24, supervisor 0.1.17, job-search 0.2.18,
study-prep 1.5.24. Installed payloads: `/usr/lib/peerforge` (18 MB, 271 py),
`/opt/peerforge-adverge-coding` (26 MB, 824 py), `/opt/supervisor-prep` (180 MB,
849 py + bundled deps), `/opt/peerforge-job-search` (9.3 MB, 222 py),
`/opt/study-prep` (3.5 MB, 64 py); **zero** build-host path strings in any
installed payload. Services: research :8593 200, coding :8765
200, job :9182 200, supervisor user unit active on :9184 (302 to /home).

Two install-only defects were found and fixed by that verification: `cp -a` had
preserved 0600 source modes so the job service user could not read its modules
(payload now `chmod -R a+rX`), and the job postinst picked a `peerforge` account
that might not exist on a host without a sibling package (it now resolves the
invoking user from `SUDO_USER`/`PKEXEC_UID`, creating the system account only as
the root fallback, and prepares the writable state dirs). Job-search and
study-prep were rebuilt and reinstalled after the fix.

## What "self-contained" does and does not mean here

- **Included:** all application code, assets and built-in data; no checkout, no
  developer virtualenv, no network fetch at install or first run.
- **Declared, not bundled:** OS libraries and interpreters (`python3`, GTK,
  WebKit, tkinter) are Debian `Depends`, so `apt`/`dpkg` resolves them. That is
  the Debian packaging model; bundling the OS is out of scope.
- **Optional services:** MongoDB/Node (study web mode), vLLM, Ollama,
  Tesseract and provider API keys are optional features, documented as such;
  the core applications start without them.
- **Optional auto-provisioned service (2026-12-26 update):** a package may
  ship a pinned provisioner and a root systemd oneshot that `postinst` starts
  asynchronously. The runtime is not bundled (`/opt/specdeck` for SpecDeck),
  every download is checksum-verified, the package install remains offline-safe,
  and an absent/failed runtime is a named `unavailable` state. The provision
  unit is retried on a later boot or explicit `systemctl start`; no maintainer
  script runs `apt`, `pip`, `npm` or waits on the network.
- Compiled binaries can retain build paths in debug metadata; the packaging
  test ignores binaries for that reason. That is not a runtime dependency.

## Content, not just code (second pass)

The first pass made the packages code-complete. A second pass covered the
existing end-user content and workflows, because a 672 KB study-prep package
cannot contain the ingested sources, extracted markdown and question banks the
application already serves. The packages now ship the content trees:

| Package | Content shipped | Deb size |
|---|---|---|
| study-prep 1.5.25 | `data/` (question bank, exam wiki, quality sheets, 8.2 MB concept index), `extracted_md/`, `context/` (ingested PDFs/images), `ledger/`, `guidelines/`, `docs/`, `client/dist/` and the `server/` app | **849 MB** |
| coding 9.10.25 | `tasks/` run records, `ledger/`, `reports/`, `design/` specs, `FOUNDATIONS/` | **512 MB** |
| research 9.10.26 | `references/` curated shelf, `tasks/` records, `workspace/`, `design/`, `docs/`, `guidelines/` | **91 MB** |
| job-search 0.2.19 | `data/` (wiki, career graph, chromadb, feedback), `Strata/`, `context/`, `results/`, `tasks/`, `ledger/`, docs/guidelines | **78 MB** |
| supervisor 0.1.18 | `data/` (wiki, opportunities DB, registries), `context/`, `tasks/`, docs/guidelines | **79 MB** |

Deliberately excluded and documented: provider credentials/secrets (`job-search/
credentials/`, `.env`, API keys), build trees (`build/`, `dist/`, `native/`,
Rust `target/`), caches, logs, `node_modules` outside the web server, and the
multi-GB model caches (`study-prep/models/` 6.4 GB, `supervisor-prep/models/`
6.4 GB). The model caches are optional offline OCR/LLM downloads, not app
content; shipping them would make a single package ~7 GB with no user-facing
content gain. They can be added as a separate optional data package if wanted.

Installed content also needs readable permissions: `cp -a` preserved 0600/0700
modes from old run directories, so the job service and native users could not
read some task records. The research, job and coding builds now apply
`chmod -R a+rX` to the staged payload after the content copy (study and
supervisor already normalised permissions). Verified on the installed payloads:
no unreadable files outside explicit runtime state.

All five packages were rebuilt with zstd compression and re-verified: the
packaging tests now also assert the content trees (question index, wiki pages,
reference shelf, task records, specs) are present and that credentials never
are. Installed services still serve their consoles (research :8593, coding
:8765, job :9182, supervisor :9184).

## The API-billed study pool and extraction progress (1.5.26)

study-prep's question/answer/explanation/code pool and its extraction pipeline
state are not just "data": they cost paid API calls. The package therefore now
ships, under `/opt/study-prep/`:

| Artifact | Evidence |
|---|---|
| MongoDB snapshot of `exam_prep` (`db/exam_prep.archive.gz`, 5.3 MB gz) | restored on this install to a separate namespace: **17,294 `questions` + 613 `codingquestions`**; `db/RESTORE.md` gives `mongorestore --gzip --archive=...` |
| Bundled seed pools `server/seeds/` (153 MB) | 17,296 MCQs with explanations/options, 613 coding questions with solutions/test cases, 65 gold-standard samples, 24 MB extraction seeds and 74 MB backups |
| Extraction progress and quality state at the repo root | `additional_sources_status.json` (per-PDF completed/last_chunk/processed/extracted counts), `gold_standard_progress.json`, `gold_standard_upgrade_progress.json`, `negative_cache.json`, `quality_audit_report.json`, `quality_audit_issues.md`, `PROGRESS.md` |

A new end-user can restore the pool with one command instead of re-running the
billed extraction; the extraction backlog/completed state is present and
readable. supervisor-prep's equivalent root state
(`additional_sources_status.json` and the generated `objections_*.json`) is
shipped in 0.1.19. Model caches remain excluded and optional.

