# Fix report — study-prep / supervisor-prep / job-search (QA defects D-1, D-2, S-1, S-2, S-3, J-1)

Date 2026-11-20 · agent fix-sjs-qa · no commits/branches/version bumps.
Raw browser evidence JSON: `/tmp/qa-fixes/{study,supervisor,jobsearch}_browser.json`
Screenshots: `/tmp/qa-fixes/shots/`.

## STUDY-PREP (exam-prep/study-prep) — D-1 (P1), D-2 (P2)

Root cause D-1: the page is served by Vite (`:5173`) but 14 client components hard-coded
`http://localhost:5000/api/...`; the shipped CSP (`connect-src 'self'`) refused every call
before it left the tab (232 violations in QA). Fix = same-origin API:
- `client/src/api.ts` (new): single `API_BASE = '/api'` (optionally `VITE_API_BASE` path prefix;
  absolute origins throw), `apiUrl()`.
- 14 components switched to it (`HomePage`, `IngestionPage`, `AcRunsPanel`, `SettingsPage`,
  `MonitoringDashboard`, `ObservabilityPage`, `DevOpsHandbook`, `WikiIndex`, `WikiPage`,
  `SwarmModeSelector`, `ExamEngine`, `AppShell`, `QuestionList`, `CodingWorkspace`).
- `client/vite.config.ts`: dev proxy reused for `preview` too (built client on :4173).
- Guard that CSP ↔ client origin cannot drift: `scripts/check_api_origin.mjs` (reads
  config/security-headers.json connect-src, effective client base, scans sources for absolute
  loopback API literals) + `tests/test_client_api_origin.py` (8 tests, incl. failure cases) +
  `client/src/api.test.ts`.
D-2: `Exam/ResultsPage.tsx` empty state gets an h1 "Exam Results"; `WikiIndex` loading/error
branches keep one h1; `headings.test.tsx` extended.

Tests: pytest 624 → **632 passed**; client `tsc --noEmit` clean; vitest **87 passed**;
`scripts/app_service_smoke.sh --cycles 1` PASS (health + version + clean stop).
Browser (Vite :5173 + Express :5000, shipped CSP): 0 CSP console errors (only 12 React-Router
future-flag warnings), home shows "Backend online"/BACKEND v22.23.1, wiki 9,483 chars,
coding 32,130 chars, observability 5,726 chars populated; 54 API calls all same-origin
(`/api/...`), 0 cross-origin; /results h1 "EXAM RESULTS"; stack stopped, :5000/:5173 free.

## SUPERVISOR-PREP — S-1 (P2), S-2 (P2), S-3 (P2)

S-1: `gui/frontend/free_pool_settings.js` switch was local-only and its handler re-rendered from
the stale localStorage copy (click reverted, no request). Now: reads state from
`GET /api/settings/config` (editable `free_llm_pool.enabled`), writes via
`POST /api/settings/config {"edits":{"free_llm_pool.enabled":bool}}` (the same atomic allowlisted
API Settings ▸ Providers uses; key consumed by `adverge/routing/free_pool.py`), reverts + inline
error on failure, and disables itself read-only when the endpoint is unreachable.
Tests: `tests/test_free_pool_switch_contract.py` (5).
Browser: click → checked, POST body `{"edits":{"free_llm_pool.enabled":true}}`, note "enabled",
config file true; reload still checked; Space → off; blocked POST → reverts with visible error.

S-2: wiki content CSS rethemed to console tokens (`--bg:#07070a`, `--surface:#0d0d13`,
`--text:#f5f5f8`, dark `color-scheme`), light media query removed, provenance/authority badges
and inline status colours moved to console tone vars / dark-safe values.
Browser 1440×900: /wiki, /results, /stats, /health, /convergence all body bg rgb(7,7,10),
content rgb(13,13,19), header dark, 1 h1, 0 console errors.

S-3: `scripts/wiki_seed.py` (new) copy-once recursive seed of bundled `data/wiki` into the
writable `SUPERVISOR_PREP_WIKI` root; `wiki_server.main()` seeds an existing empty runtime root,
falls back to the read-only bundled root (and states so on /wiki) if the seed cannot land;
`_authority_tracker()` now binds AuthorityTracker to `WIKI_ROOT` so pages, tier bar and health
log share one root. `tests/test_wiki_seed.py` (8) + 7 stub factories in
`tests/test_wiki_server_pages.py` updated for the `tracker_path=` seam.
Browser: fresh empty runtime root → stderr "Seeded 147 missing bundled wiki file(s)", /wiki
"134 pages across 3 categories" (no "0 pages"), 134 category links, tier bar present; read-only
root → WARNING + serves bundled copy with honest note.
Tests: **6056 passed, 38 xfailed** (baseline 6043 + 13 new); navigation contract OK.

## JOB-SEARCH — J-1 (P2)

`gui/assets/profiles.html` (serves `/profiles` and `/settings/profiles`): added page h1
"Candidate profiles" in a `.pf-center-head`; because the page reuses the fixed-shell
`body.pf-providers-body { overflow:hidden }`, it got `pf-profiles-body { overflow:auto }` so the
added title cannot clip the last card (verified scrollY 0→31, bottom table reachable).
Tests: `tests/test_page_headings.py` (8) pins one non-empty h1 on every console page.
Browser: both routes exactly 1 visible h1 "Candidate profiles"; other pages still 1 h1.

Tests: job **2736 passed, 8 skipped** (baseline 2728 + 8 new).

## Left un-fixed (out of scope, P3 from QA register)
S-4 brand/Home duplicate; S-5 two page-title scales + 19.5px h2; J-2 /results-raw viewer h1;
J-3 typography outliers; J-4 two nav shells; D-3 off-ramp font sizes.
Observation: /wiki now says 134 pages while "Authority Tiers (140 pages)" counts tracker entries
(the bundled tracker has 13 stale test slugs and 7 pages are untracked) — both numbers now come
from the same root; the 6-entry delta is stale tracker data, not a second wiki source.
Observation: job-search /profiles cards use `.pf-set-*` classes with no CSS rule (pre-existing;
page is legible, dark, no overflow) — left untouched to keep the J-1 fix minimal.
Installed payloads (/opt/supervisor-prep, deb-installed study-prep) are not modified; fixes are
in the source repos and take effect on the next package build/install.
