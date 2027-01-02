# Application folder dependency & data-lifecycle map — brainstorm (2026-12-05)

Status: **brainstorm / static audit only. Nothing moved or changed.** Purpose: find
out, per application, which files/folders are needed for it to run self-contained,
which are consumed once to create data, and therefore how to define a clean
`code/` + `data/` boundary so that **no private data is ever published in a deb**.

Three applications in scope: `supervisor-prep`, `job-search`, `exam-prep/study-prep`
(the content-heavy ones). `peerforge-adverge-research`/`-coding` are operator-tool
repos with workspace/tasks state; they will follow the same contract once agreed.

## 1. How each app runs self-contained today (evidence)

| app | local run | root resolution | env overrides already present |
|---|---|---|---|
| supervisor-prep | `start-gui.sh` / `start-all.sh`; `PYTHONPATH=$PWD`; runs `scripts/wiki_server.py` (serves `gui/frontend` + wiki), `scripts/gui_launcher.py`, `scripts/execute_prompt.py`, `scripts/ingestion_service.py` | everything relative to repo root (`PROJECT_ROOT`); `data/`, `context/`, `results/`, `logs/` under it | **yes, complete**: `SUPERVISOR_PREP_HOME`, `_DATA`, `_WORK`, `_CONTEXT`, `_WIKI`, `_RESULTS`, `PF_INGEST_RESULTS_DIR` — the installed wrapper already sets them to an XDG user dir |
| job-search | `start.sh`; `PYTHONPATH=$PWD`; `scripts/wiki_server.py`, `gui/` (GTK shell/server), `scripts/run_discovery.py`, `scripts/run_recruiter.py`, `src/ingestion.py` | repo root; `data/wiki`, `data/cache`, `data/chromadb`, `results/`, `logs/` | **partly**: `PEERFORGE_JOB_SEARCH_DATA` (profile/data root) exists; `data/wiki` server path and ingestion paths are still repo-relative; installed unit runs with `WorkingDirectory=/opt/peerforge-job-search` and postinst chowns `/opt/.../data` |
| study-prep | `start.sh` (mongod + Express `server/` + React `client/`); native GUI `native_gui/`; ingestion API `scripts/ingestion_gui_api.py` → `native_gui/ingestion/` | repo root (`REPO_ROOT`); `context/`, `data/exam-wiki`, `server/seeds/ingestion/`, MongoDB | **no** data-root override in the ingestion/GUI bridge (`CONTEXT_DIR = REPO_ROOT/"context"`, `LEDGER_FILE = REPO_ROOT/"data/..."`); installed unit has no `WorkingDirectory` data split |

**Conclusion:** all three already run from the checkout without installing, because
the code resolves paths relative to the repo root. Supervisor has already proved the
code/data split in its installed wrapper (read-only `/opt` app + XDG user data +
copy-once seeding). Job and study need the same env contract.

## 2. Folder-level dependency trees

### supervisor-prep
```
start-gui.sh / start-all.sh (cwd=repo, PYTHONPATH=.)
├── scripts/wiki_server.py ──▶ gui/frontend (static UI), data/wiki/{concepts,researchers,labs}, data/registries, data/deep_match_cache
├── scripts/gui_launcher.py ─▶ wiki_server + native webview (optional)
├── scripts/ingestion_service.py ─▶ context/ (read+write, .ingestion state), data/profiles/<slug>/{uploads,reports,runs,vectors}, data/wiki (generated), logs/
├── scripts/execute_prompt.py / discovery ─▶ prompts/*.md (runtime prompt text), adverge/runner, config/, results/, data/wiki
├── adverge/ (orchestration, ledger, security) ─▶ data/*, results/, tasks/
└── optional: prompts, models/ (local vLLM/Ollama), config/
```
Inputs consumed **only during ingestion**: `context/`, legacy `credentials/`
(copied once into `data/profiles/<slug>/uploads` when a profile is created).
Generated/needed afterwards: `data/wiki/*.md`, `data/researchers`, `data/labs`,
`data/concepts`, `data/registries/*.json`, `data/profiles/<slug>/*`,
`data/deep_match_cache`, `data/provider_state`, SQLite stores.

### job-search
```
start.sh (cwd=repo, PYTHONPATH=.)
├── scripts/wiki_server.py ──▶ gui/assets (static UI), data/wiki/{concepts,researchers,labs,images}
├── gui/ (GTK/native shell, server) ─▶ data/, results/, config/, scripts/
├── scripts/run_discovery.py / run_recruiter.py ─▶ src/recruiter.py ─▶ prompts/find-a-job-prompt.md, prompts/personal-considerations.md, data/wiki, data/chromadb
├── src/ingestion.py ─▶ credentials/ (legacy) or data/profiles/<slug>/uploads (new), data/structured_profile.json / profile-scoped file, data/wiki (generated)
└── adverge/ (ledger, profile_context, runner) ─▶ data/, results/, ledger/
```
Inputs consumed **only during ingestion/profile build**: `credentials/`, `context/`
(both legacy; the new model is `data/profiles/<slug>/uploads/`). Generated and
read afterwards: `data/wiki`, `data/chromadb`, `data/structured_profile.json`
(profile-scoped), `data/deep_match_cache`, `data/cache`, `data/trajectories`,
`data/ac_runs`, `results/`, `ledger/`.

### study-prep
```
start.sh ──▶ mongod + server/ (Express) + client/ (React) + native_gui/
├── server/ ──▶ Mongo (questions seeded from server/seeds/ingestion/questions.json), context/ read+write via ingestion API
├── client/src ─▶ server API + static data
├── native_gui/ingestion ─▶ context/ (categories: mbzuai, general, iccp, sail, curriculum, dsa-sim, seeds; .trash), data/exam-wiki (generated), data/ingestion_jobs, scripts/process_additional_sources.py
└── scripts/ ──▶ context/ + data/exam-wiki + MongoDB seed scripts
```
Inputs consumed **only during ingestion**: `context/**` (uploaded PDFs, markdown,
images, audio, links via URL fetch). Generated and read afterwards:
`data/exam-wiki/**` (raw/sources, curriculum, coverage, concepts), MongoDB
question bank, `data/native-sessions`, `data/ingestion_jobs`, `db/` archive.

## 3. Lifecycle classification (the core question)

| folder/class | examples (product) | when consumed | needed after ingestion? | deletable/movable? |
|---|---|---|---|---|
| **runtime code** | `adverge/`, `gui/`, `scripts/` runtime subset, `native_gui/`, `client/`+`server/` sources, `config/`, `assets/`, `prompts/` | every run | yes | must ship (code) |
| **bundled defaults/seeds** | supervisor `data/registries` + bundled wiki seed; study `server/seeds/ingestion/*.json`; job `data/wiki` seed | first run (copy-once) | yes as defaults, but user copy is authoritative | ship as `seed/` inside code, copy once to data, never overwrite |
| **user upload inputs** | `context/`, `credentials/`, `data/profiles/<slug>/uploads` | ingestion only (files stay for re-ingestion/audit) | **no** for the working app; only for re-ingestion | safe to move out of repo/package; keep for the user (never delete) |
| **generated data** | `data/wiki/**`, `data/profiles/<slug>/*`, `data/chromadb`, `data/structured_profile.json`, `data/exam-wiki/**`, Mongo question bank | every run | yes | must be in the user data dir; **never** in deb/git |
| **caches** | `deep_match_cache`, `provider_state`, `data/cache`, `.cache`, chroma | performance | not strictly (rebuildable) | safe to ship empty; never package |
| **state/logs/ledger/results** | `tasks/`, `ledger/`, `results/`, `logs/`, `data/ac_runs`, `data/ingestion_jobs`, `.ingestion`, `.trash` | written during runs | no | user data dir; never package |
| **design/dev** | `design/`, `guidelines/` (design copies), `docs/plans`, tests, packaging, `dist/`, `build/` | development only | no | `design/` + `development/`, never in deb |

**Direct answer to “if I remove `context/`/`credentials/`, will the app still work?”**
- **Yes for the core app**: the wiki server, search, profile display, matching and
  question bank read the *generated* stores (`data/wiki`, profile files, chroma,
  exam-wiki, Mongo), not the upload folders. Removing the inputs does not break
  those features.
- **No for ingestion/browse/re-generation**: the ingestion pages list/upload from
  `context/` (supervisor/job/study) and profile adoption copies `credentials/`.
  With the folders absent those views show empty and re-ingestion/profile rebuild
  is impossible — so the correct operation is **move, not delete** (archive into
  the user data dir), and the UI must show an empty state instead of breaking.
- Legacy fallbacks (`credentials/`, repo `data/structured_profile.json`) only apply
  when no profile-scoped data exists; once `data/profiles/<slug>/` exists the
  legacy folders are not read (job `_uploads_dir()` + `_profile_target()`).

## 4. Content-type, storage and naming audit (current reality)

Uploaded/accepted formats per app:

- **supervisor ingest** extension allow-list (`ingestion_service.py`):
  text `.md .txt .csv .tsv .json .jsonl .yaml .yml .bib .tex .log .url .weblink
  .link .xml`; documents `.pdf .docx .doc .odt .rtf .epub`; images `.png .jpg
  .jpeg .gif .webp .bmp .svg`; media `.mp3 .wav .ogg .m4a .mp4 .webm .mov .mkv`.
  Magic-byte sniffing, 25 MB/file cap, 2 GB / 20 000 files context quota, state in
  `context/.ingestion`, collision suffix `__N` before the extension, links as
  `.link.json` records.
- **job ingest**: images `.png .jpg .jpeg .webp .gif .bmp` + `.svg`, video
  `.mp4 .webm .mov .m4v`, documents `.pdf .docx .doc .odt .rtf`, text `.md
  .markdown .txt .rst .csv .tsv .json .jsonl .yaml .yml .ipynb`, audio `.mp3 .wav
  .m4a .ogg .flac`; profile extraction currently reads only `.pdf`/`.docx`
  (`src/ingestion.py:120-122`).
- **study ingest**: upload via `native_gui.ingestion.upload_file` into writable
  categories `mbzuai, general, iccp, sail, curriculum, dsa-sim, seeds`; URL fetch;
  delete goes to `context/.trash/<utc>`; API limit 48 MB; current context holds
  pdf (143), md (60), png (59), jpg/jpeg, epub, webp, mp4, odt, txt, mp3.

Current content inventory (private material):

| folder | supervisor | job | study |
|---|---|---|---|
| `context/` | 31 MB: 22 png, 11 md, 10 json, 9 pdf, 4 jpeg, 2 mp4, 2 html, logs | 31 MB: 22 png, 7 jpeg, 6 md, 2 mp4, 2 html | **2.8 GB**: 143 pdf, 60 md, 59 png, 6 jpg, 5 jpeg, 3 epub, 2 webp, 2 mp4, odt, txt, mp3 |
| `credentials/` | none | 12 MB: 8 pdf (CV, transcripts, cover letter, proposal) | none |
| git-tracked? | context 56 files, data 24 | context 40, data 18 | context 173, data 29 |

Storage/naming today: uploads keep their original filename (collision suffix);
generated wiki pages are `data/wiki/<type>/<slug>.md` with frontmatter; profiles
are `data/profiles/<slug>/{uploads,reports,runs,vectors}` + `index.json` +
`active`; study generated content is `data/exam-wiki/{raw/sources,curriculum,
coverage,concepts}` markdown; MongoDB is the question bank; caches/logs/ledgers
use JSON/JSONL, SQLite, pickle/chroma binary formats.

## 5. Proposed target: one application folder = `code/` + `data/` (brainstorm)

```
<product>/
  code/                     # comes from the deb; read-only at runtime; no user content
    app/                    # runtime code (adverge/, gui/, server/, client/dist, native_gui/)
    config/                 # shipped config templates (seeded to data/config on first run)
    seed/                   # bundled generic defaults (wiki seeds, registries, ingestion examples)
  data/                     # user content; created empty at install/first run; 0700
    uploads/                # what the user uploads via UI or filesystem
      documents/  images/  audio/  video/  links/   (or per-app categories: curriculum/, mbauai/, iccp/, ...)
    generated/              # wiki, profiles, chroma, exam-wiki, structured profiles (derived)
    state/                  # jobs, .ingestion, logs, trash, sessions, ledgers about runs
    config/                 # per-user overrides
```

- **Env contract**: `PF_<PRODUCT>_HOME` (code root) and `PF_<PRODUCT>_DATA`
  (data root), defaulting to the installed XDG dirs; the local POC simply points
  both at the repo (`production/code`, `production/data`) — same binary, different
  roots. Supervisor already implements this (`SUPERVISOR_PREP_APP/HOME/DATA/…`).
- **Deb rule**: the package contains `code/` + user docs only; **no** `data/`,
  `context/`, `credentials/`, generated wiki/chroma/wiki pages, logs or ledgers.
  A build test asserts the payload has zero files under `data/` beyond an empty
  skeleton + `seed/` (generic only) and no private document extensions.
  `postinst` creates `data/` (0700, owned by the install user), prints the upload
  guide, and never copies private files.
- **First run**: `code/seed/**` is copied once into `data/` (never overwrite user
  edits) — exactly the existing `seed_files`/`wiki_seed` policy in supervisor.
- **UI guidance**: the existing ingestion pages already know the categories; add
  (a) an empty-state checklist (“upload your CV, transcripts, statement of
  purpose … here”), (b) the accepted formats per destination, (c) a “what goes
  where” mapping visible before upload, (d) a link to the filesystem path for
  manual drop-in. No new screens needed — extend the existing ingestion settings
  page, matching the anti-noise rule.
- **Filesystem guidance doc** per product: a short checklist of which document
  types belong in which `data/uploads/<category>/` directory, generated into the
  user guide and shipped as `docs/UPLOAD_GUIDE.md`.

## 6. What this means for the folder clean-up

1. **Private inputs leave the repos and packages** (highest priority): `context/`
   (personal PDFs/screenshots; tracked in git today), `credentials/` (CV PDFs),
   personal generated `data/wiki`/`data/exam-wiki`/`data/profiles` are user data
   and must live under `data/` outside git and outside debs. Missing after
   ingestion is fine for the app; keep them for re-ingestion.
2. **Generated data must never be packaged**: supervisor’s wrapper currently
   seeds `$APP/context` into the user dir — with personal context bundled this is
   how private data would leak to every installed user; the seed must become
   generic/empty.
3. **Code/data split is already proven** by supervisor’s wrapper; adopt it for job
   and study (they currently run with `/opt` as data root and `chown` the app
   tree). Study needs the env contract added to `native_gui/ingestion` and the
   Express bridge.
4. **Design/dev folders** (`design/`, `development/`) are never in `code/` and
   never in debs — the earlier `production/development/design` plan stands.

## 7. Open questions for the operator

1. Data layout: `data/uploads/`, `data/generated/`, `data/state/`, `data/config/`
   as above, or flat per-app categories (`data/mbzuai`, `data/curriculum`, …)?
2. Should the deb ship a **generic demo seed** (non-private sample wiki/questions)
   or start with empty data and empty-state guidance only?
3. Install-time data location: XDG `~/.local/share/peerforge/<product>/data`
   (supervisor pattern, recommended) vs `/var/lib/<product>` vs user-chosen path?
4. Should `data/` be one folder per product, or one shared
   `~/.local/share/peerforge/data/<product>/` with a common layout?
5. For the local POC in the repo: keep `production/code` + `production/data`
   (gitignored data) as the runnable tree, or run code from the repo and point
   `PF_*_DATA` at an external folder (simpler, less duplication)?
6. Upload guidance scope: only documentation + empty-state hints, or also hard
   validation (required documents checklist blocking “run” until present)?
7. Existing tracked `context/` files: stop tracking and move to `data/uploads`
   (preserving them locally), or keep a sanitized generic subset as demo seed?

## 8. Refinement: generated content is shippable; sources are the private part

Operator clarification: in study-prep the **already generated** questions/answers/
explanations/coding-questions/wikis are **not private** and may be bundled in the
deb; the pdfs/websites/links/md/text/images/videos used to generate them *might*
be private depending on their source. This changes the packaging rule from
"never ship generated data" to a **provenance-based** rule.

### 8.1 Three content classes (replaces the earlier two-way split)

| class | examples | private? | where it lives/goes | in deb? |
|---|---|---|---|---|
| **shippable base content** | study question bank (21 MB JSON, 17 296 questions), exam-wiki (1.4 MB), coding questions, generic wiki seeds, config templates | no (per operator) | `code/seed/` (read-only), copied once to `data/` on first run | **yes** |
| **user sources** | `context/**`, `credentials/**`, uploaded pdf/md/txt/img/video/audio, links/websites | **maybe** (depends on source) | `data/uploads/` (private, 0700, gitignored) | **no** |
| **derived from user sources** | candidate profile / structured_profile.json, matching results, generated wiki pages, study items generated from the user's private uploads | yes (derived from private inputs) | `data/generated/` | **no** |

Rule: **shipped content must have public provenance**; anything whose source
chain touches `data/uploads/` stays in `data/` and is never packaged.

### 8.2 Provenance is the missing piece (evidence)

- `server/seeds/ingestion/questions.json`: 17 296 questions, **21 MB**;
  `sourceFile` present on only **1 822 (10.5%)** — 15 474 questions have no
  provenance record (fields available: examType, category, topic, questionText,
  options, correctOptionId, explanation, difficulty, mockId, iccpDomain,
  sourceFile).
- `data/exam-wiki/` is 1.4 MB of markdown (raw/sources, curriculum, coverage,
  concepts) with partial provenance (index/log notes names of the books/sites
  used).
- A conservative scan of generated study content found: **7 question items**
  (3 explanations, 4 options) with email-like strings, and **7 exam-wiki source
  summaries** with a name-like token; the rest clean. These are almost certainly
  incidental (book examples, DevOps code samples), but they show the class
  needs a sanitization check before it is declared shippable.
- `server/seeds/` totals **174 MB** (study deb already ships it inside
  `server/`), so bundling generated content is size-viable; the current 865 MB
  study deb is dominated by `node_modules` + ledger/context, not by the seeds.

### 8.3 Packaging rule with provenance

1. Generated content is bundled under `code/seed/` **only** when its provenance
   is public (or operator-declared public). Seed files carry a manifest:
   `seed/manifest.json` listing each artifact, its source URL(s)/book(s), a
   `visibility: public` flag, a content hash and the build version.
2. Build gate before packaging: a `scripts/audit_seed_content.py` scans seed
   artifacts for email/phone/name/ID/personal-path patterns, requires the
   manifest to cover every seed file, and fails on findings above an agreed
   threshold (or an explicit allowlist entry). A packaging test also asserts no
   file from `data/uploads/`, `context/`, `credentials/`, `data/generated/` or
   any ledger/task/log tree is present.
3. `sourceFile` backfill: for the 15 474 questions without provenance, derive the
   source from the generation logs/recipe used (or mark `unknown` and exclude them
   from the shipped seed until proven public). This is a data-quality task, not
   a code one.
4. On first run `code/seed/**` is copied once into `data/` (never overwriting user
   edits) — the existing `seed_files`/`wiki_seed` policy, now with a manifest.
5. UI distinction: the ingestion page shows “bundled base content” vs “your
   uploads”, so a user can tell what they added from what shipped.

### 8.4 What stays private and must never ship (per product)

| product | private / never packaged | public/shippable candidates |
|---|---|---|
| supervisor-prep | `context/**`, `credentials/**`, `data/profiles/<slug>/**` (candidate), matching/results, `tasks/`, logs | generic wiki seed pages if sourced from public researcher/lab pages; config templates |
| job-search | `credentials/**` (CV/transcripts), `context/**`, profile JSON, chroma, runs/ledger/results | public wiki seed pages; question-style prompts? (authored prompt docs are design, not data) |
| study-prep | `context/**` (2.8 GB sources), anything generated **from those uploads**, Mongo user answers/progress, sessions, ledgers | **question bank, exam-wiki, coding questions, explanations** (after provenance + sanitization audit) |

### 8.5 Revised open questions (add to §7)

8. Provenance policy: who may mark a source as public (operator-only flag at
   upload?), and do we accept `visibility: public` as sufficient for packaging?
9. Sanitization threshold/allowlist for the seed audit (e.g., zero emails/phones
   in shipped seeds; name-like tokens allowed with an allowlist for book
   examples)?
10. Backfill strategy for the 15 474 questions without `sourceFile`: derive from
    generation logs, mark `unknown` and exclude, or ship with "operator-declared
    public" provenance?
11. Are supervisor/job wiki seed pages (researchers/labs from public web) also
    shippable base content, or only study's generated content?
