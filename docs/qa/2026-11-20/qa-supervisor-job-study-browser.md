# Browser computer-use QA — supervisor-prep, job-search, study-prep web GUIs

- **Date:** 2026-11-20 (Africa/Lagos) · **Agent:** `qa-sjs` · **Mode:** real Playwright/Chromium runs, not simulated
- **Interpreter / browser:** `/usr/bin/python3`, Playwright Chromium (build 1248), headless, viewport 1440×900 (plus 1280×800 / 1024×800 overflow passes)
- **Rules honoured:** product files read-only; every start/confirm dialog **cancelled**; no destructive control confirmed; no paid model run started; only loopback servers touched.
- **Raw evidence:** `/tmp/qa-final/supervisor.json`, `/tmp/qa-final/supervisor_extra.json`, `/tmp/qa-final/jobsearch.json`, `/tmp/qa-final/study.json`; screenshots in `/tmp/qa-final/shots/`.

---

## 0. Targets as found

| App | Version | How it was served | Status |
|---|---|---|---|
| supervisor-prep | **0.1.13** (BUILD_INFO `commit 02ffedb`) | installed payload `/opt/supervisor-prep/scripts/wiki_server.py --host 127.0.0.1 --port 9184` (pre-existing) | running, Python `BaseHTTP` server |
| job-search | **0.2.14** | checkout `job-search/scripts/wiki_server.py --host 127.0.0.1 --port 9182` (pre-existing) | running, Python `BaseHTTP` server |
| study-prep | **1.5.20** (`.deb` installed; launcher reuses checkout) | started for this QA: Express `server/src/server.js` :5000 + Vite :5173 from `/opt/peerforge`; MongoDB already running :27017 | started → tested → **stopped, ports proved free** |

Navigation contract source: `supervisor-prep/config/navigation.json` (installed and checkout copies are byte-identical; routes list matches served pages). study-prep nav is `config/navigation.json` `items` + `secondary`.

---

## 1. supervisor-prep 0.1.13 — http://127.0.0.1:9184

### 1.1 Routes/pages tested (20 unique URLs, all 200 except the deliberate 404)

`/home`, `/mission-control`, `/settings`, `/workflow`, `/results`, `/wiki`, `/links`, `/stats`, `/health`, `/contradictions`, `/receipts`, `/abstain`, `/critique-matrix`, `/convergence`, `/run-log`, `/search?q=supervisor`, `/wiki/concepts/`, `/wiki/researchers/`, `/wiki/labs/`, `/no-such-route-qa` (404).

> Note: no `/wiki/<type>/<slug>` detail pages could be reached because the **running** wiki is empty (§1.6 S-3); the three category listings were exercised instead. `/results/<run>` report pages are also unreachable in this install because `/results` renders the empty state ("No results found. Run the pipeline first").

### 1.2 Header/nav — config-driven and identical on every page ✅

Every one of the 20 loads had the **same header anchor set**, in the same order, matching `config/navigation.json`:

`primary: /home, /mission-control, /settings` · `more: /workflow, /settings#ingestion, /settings#observability, /results, /wiki`

Header also carries a `pf-brand-home` `/home` link, so `/home` appears twice (`S-4`, cosmetic). The `⋯ More` disclosure must be opened before its 5 destinations are clickable — verified click-through of all 8 destinations (`supervisor_extra.json` → header nav click-through PASS).

### 1.3 Controls exercised (20 recorded checks, all PASS where deterministic)

| Control | Page | Expected | Actual | Verdict |
|---|---|---|---|---|
| `details` disclosures `pf-more`, `pf-glance`, `pf-advanced` | /home | open then close | open=True/close=True each | ✅ |
| Ask input `#pf-ask-q` | /home | accepts text | value set | ✅ |
| `▶ Start run` confirm (`.pf-run-confirm-backdrop`) | /home | dialog opens, Cancel closes, no run | opened, `Cancel` → gone, no run started | ✅ |
| `⚙ Drawer` (aria-expanded, opens `#pf-advanced`) | /mission-control | false→true + drawer expands | aria false→true, details open=True | ✅ |
| 5 section tabs (Chat/Trace/Live Map/Metrics/Opportunities) | /mission-control | each click aria-selected=true | all 5 true | ✅ |
| selects `pf-run-target` (4 opts), `pf-run-mode` (6), `pf-task-select` | /mission-control | value changes | changed | ✅ |
| provider/model selects `pf-fp-left-{reason,extract,free}` (after opening disclosures) | /mission-control | 4 options each, selection sticks | changed | ✅ |
| Start-run confirm | /mission-control | cancelled | cancelled, no run | ✅ |
| 4 workbench tabs (`pf-set-nav-*`) + panels | /settings | aria-selected + panel `display:block` | all true/block | ✅ |
| `↻ Refresh` | /settings | no console error | 0 errors, page intact | ✅ |
| ingestion filter `#pf-ing-filter` | /settings | accepts + clears | typed "pdf" | ✅ |
| destination select `#pf-ing-dest` (10 opts) | /settings | value changes | `applicant` selected | ✅ |
| `Re-read` + disclosure expand/collapse | /workflow | no errors, open/close | open=True/close=True | ✅ |
| filter chips + `Re-read` | /links | clickable, no errors | 3 chips, re-read 0 errors | ✅ |
| wiki search box | /wiki | filter/submit | client-side filter present; **no items to filter** (empty wiki, see S-3) | ⚠ N/A |
| ingestion tree expand/collapse | /settings | folder rows + toggle | **empty state** ("This folder is empty"; `GET /api/ingestion/tree` → `entries: []`, runtime `context/` empty) | ⚠ N/A (data) |
| theme / colour-theme persistence | all | theme control exists | **none exists**; `color-scheme: dark`, static dark tokens — dark-only by design | ⚠ N/A |
| 404 page | /no-such-route | designed error page | `404 — Page not found`, one h1, back link | ✅ |

### 1.4 Console errors

**0 errors and 0 warnings on all 20 in-app pages.** The only console error is the browser's unavoidable *document-level* 404 log on the deliberately missing URL (`/no-such-route-qa`). No CSP/fetch errors.

### 1.5 Typography / h1 / overflow

- **h1: exactly 1 on every page** (including 404). ✅
- **Font-size table** (visible text nodes, aggregated over all pages):
  `8.5px:8 · 9px:696 · 9.8px:2 · 10px:807 · 10.4px:1 · 11px:278 · 11.1px:4 · 12px:52 · 13px:161 · 15px:2 · 18px:18 · 20px:20 · 21px:1`
- Token ramp (`gui/frontend/pf-design-system.css`): micro 9 · label 10 · control 11 · card-title 11 · body 13 · page-title 18 · kpi 20 · hero 21.
  - Deviations: 8.5 / 9.8 / 10.4 / 11.1 px are `em`-derived sub-token sizes; 12 px appears on wiki-page footer/`<code>`; 15 px is the `/stats` `h2`; 19.5 px is Mission Control's content `h2` (see S-5).
- **Overflow: none.** `documentElement.scrollWidth == innerWidth` on all 20 pages at 1440; also 0 overflow at 1280 and 1024 for /home, /settings, /mission-control, /workflow (element-level scan also clean).
- **Theme:** no light/dark control; the whole console is a fixed dark token set (`--bg:#07070a`). Theme persistence is therefore not applicable to this version (not a defect).

### 1.6 supervisor-prep defects

**S-1 · P2 · Dead control — "Use free-pool failover" checkbox does nothing.**
`#pf-fp-enable` inside Mission Control's Advanced drawer (reveal: `⋯ Drawer`). Mouse click and keyboard Space both leave `checked === false`; the companion note stays "Free LLM pool: **disabled** (default safe)"; **no request is emitted and no console error appears**. A user cannot enable free-pool failover from the UI although the copy claims the switch does it. (`gui/frontend/free_pool_settings.js` binds a `change` listener; the rendered control never reaches it.) Evidence: probe sequence, repeated 3×.

**S-2 · P2 · Wiki surface renders light-on-dark — looks like a broken window.**
The app shell/nav header is dark (`#07070a`) but every server-rendered wiki page paints a light "paper" body (`--bg:#f8f9fa`, `--surface:#fff`): `/wiki`, `/results`, `/stats`, `/health`, `/contradictions`, `/receipts`, `/abstain`, `/critique-matrix`, `/convergence`, `/run-log`, `/search`, and the three category listings. The abrupt dark-strip/white-page seam makes these pages look unstyled next to /home and /settings. The sibling job-search app renders the same class of wiki pages dark and states "Dark-only by design … one theme, not two near-misses" — so supervisor-prep is the outlier. Screenshot: `shots/supervisor__wiki.png`, `shots/supervisor__results.png`.

**S-3 · P2 · Wiki index contradicts itself: "0 pages across 3 categories" vs "Authority Tiers (140 pages)".**
Same page shows both numbers; category pages say "No pages yet" while the sidebar/section list is empty. Root cause verified: the service runs with `SUPERVISOR_PREP_WIKI=/home/user/.local/share/supervisor-prep/data/wiki`, which is **empty** (0 md files), while the installed payload ships **134** wiki pages under `/opt/supervisor-prep/data/wiki` (78 concepts + 33 researchers + 23 labs) and a 140-entry `wiki_validation_tracker.json` one directory up that the tier bar still reads. So the bundle's wiki content is never seeded into the runtime data dir and the runtime mixes two roots. Affects: /wiki, /wiki/*/, /results, and every wiki panel (all empty).

**S-4 · P3 · Brand link duplicates the Home destination** in the header (`/home` twice in the anchor list — brand + nav). Cosmetic, no broken navigation.

**S-5 · P3 · Two page-title scales + out-of-ramp sizes.** `/mission-control`, `/settings`, `/links` render their `h1` as the 11 px `pf-brand-title` in the status strip, while `/workflow`, `/results`, `/wiki`, `/stats`, … render the `h1` at the 18 px `--pf-fs-page-title`. On Mission Control the content `h2` "Chat — operator steering" is **19.5 px**, i.e. visually larger than the page's own `h1` (hierarchy inversion for assistive tech). `8.5 px` stat numbers on /wiki fall below the 9 px micro floor.

### 1.7 Wiki-server hardening — installed payload (`/opt/supervisor-prep`) ✅

| Check | Result |
|---|---|
| Bind | 127.0.0.1:9184 only; `--host 0.0.0.0` without opt-in → `ERROR: refusing non-loopback bind; this server has no authentication.` (exits before socket) |
| Security headers on `/wiki` | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, CSP `default-src 'self'; … connect-src 'self'; frame-ancestors 'none'` ✅ |
| Traversal (7 vectors incl. `%2e%2e%2f`, `..%2f`, `/gui/../../../etc/passwd`, `/image/../../etc/passwd`) | all **404, no `root:x:` leak** ✅ |

---

## 2. job-search 0.2.14 — http://127.0.0.1:9182

### 2.1 Routes/pages tested (24 unique URLs; 27 loads)

`/home`, `/control`, `/ingestion`, `/observability`, `/research`, `/results`, `/review`, `/matrix`, `/settings`, `/settings/providers`, `/providers`, `/settings/profiles`, `/profiles`, `/settings/sources`, `/search?q=test`, `/wiki/concepts`, `/wiki/researchers`, `/wiki/labs`, `/wiki/concepts/action_chunking_with_transformers`, `/wiki/researchers/arjun_virk`, `/wiki/labs/ami_labs`, `/results-raw/academic/high/unknown/Unknown/Additional_Verification_Required.md`, plus 2 deliberate 404s. All 200 except the 404s.

### 2.2 Two shells (characterised, both internally consistent)

- **Console shell** — `/home`, `/control`, `/ingestion`, `/observability`, `/settings*`, `/providers`, `/profiles`, `/settings/sources`: `header.pf-header` + status strip; body `nav.pf-workflow` (Control/Review/Results/Research/Sources/Providers) and `nav.pf-tabbar` (Control · Ingestion · Observability · Providers · Sources). Home is hero+runbar only (destinations in body).
- **Wiki shell** — `/research`, `/results`, `/review`, `/matrix`, `/search`, `/wiki/*`: `header.pf-header` (Home · Control · Settings) + `nav.pf-rail` with 13 wiki destinations.

The two shells intentionally differ; the only caveat is that a console user sees 5 destinations and a wiki user sees 13 (`J-4`, P3).

### 2.3 Controls exercised (26 checks; all functional controls PASS)

| Control | Page | Result |
|---|---|---|
| `Advanced` disclosure; `Options ▾` popover (`aria-expanded` false→true, `.pf-run-pop` visible) | /home | ✅ |
| `▶ Start pipeline` confirm (`.pf-run-confirm`) → **Cancel** | /home | ✅ opens then cancels, no run started |
| scenario select (13 options) / mode select (7 options) | /home | ✅ selection sticks |
| 4 section tabs Chat/Trace/Live Map/Metrics | /control | ✅ all switch |
| `map-speed` select (4×) | /control | ✅ |
| chat input (typed, **not sent**) + map zoom `+ − ⟲` | /control | ✅ |
| 4 ingestion tabs (Files/Curation/Routines/Runs) | /ingestion | ✅ |
| file filter, move-target select, `＋ Folder` dialog → **Cancel** | /ingestion | ✅ |
| 4 observability tabs (Overview/ETL artefacts/Runs/Events) | /observability | ✅ |
| `pin-provider` (6 opts) / `pin-model` (5 opts) selects, credential filter, `▦ Matrix` | /settings/providers | ✅ 0 errors |
| sources filter tabs (All / Lab & program / Monitored) + `↻ Refresh` | /settings/sources | ✅ 0 errors |
| `+ New profile` dialog → **Cancel**; `Reload` visible | /profiles, /settings/profiles | ✅ |
| review filter chips `?flag=` (Accept/Reject/Abstain deliberately **not** clicked) | /review | ✅ nav to `?flag=ac_not_run` |
| results `?strip=` toggle | /results | link exists but is not visible at 1440 (nothing to toggle in empty/strip mode); not a defect |
| wiki client-side search filter | /research | ✅ visible items 67 → 0 for "attention" |
| console tabbar click-through (5 destinations) | /ingestion | ✅ all load |
| theme / colour-theme persistence | all | **none exists** (dark-only) — N/A |

### 2.4 Console errors / h1 / overflow / fonts

- **Console: 0 errors and 0 warnings** on all 24 unique pages; only the expected document-404 logs.
- **h1:** exactly 1 on 21 of 24 pages. **0 h1** on `/profiles`, `/settings/profiles`, and the `/results-raw/…` report viewer (`J-1`, `J-2`).
- **Overflow: none** at 1440 (all 24), 1280 and 1024 (6 key pages). At 1024 the providers table extends 3 px into its scroll container but the document does not overflow.
- **Font-size table:** `9px:1165 · 10px:1581 · 11px:240 · 12px:610 · 13px:766 · 14px:27 · 15px:30 · 16px:6 · 17px:36 · 18px:23 · 19.5px:6 · 21px:1`.
  Ramp (`gui/assets/control.css`): page-title **18**, body 13, section 10, control 11 (+ tile values 16/17). 14 px/15 px are wiki-shell list headings and a hero sub-line; **19.5 px** is the `pf-subhead` "Model roles (API dispatch)" h2 (`J-3`).

### 2.5 job-search defects

**J-1 · P2 · Missing h1 on both Profile pages.** `/profiles` and its alias `/settings/profiles` render 0 `<h1>` in the DOM ("Candidate Profiles" content starts at h2). Violates one-h1-per-page and leaves the page unlabelled for AT. Other 21 pages are correct.

**J-2 · P3 · `/results-raw/…` report viewer has no h1** (raw Markdown file view; heading hierarchy starts at body text). Minor because it is a file viewer, not a page.

**J-3 · P3 · Typography outliers.** `19.5px` h2 on `/settings/providers` ("Model roles") sits above the 18 px page-title scale and next to 18 px sibling h2s; KPI tile values use 16/17 px outside the documented ramp. Cosmetic.

**J-4 · P3 · Two headers / two destination sets** (console tabbar vs wiki rail, 5 vs 13 destinations). Working as implemented; flagged only as cross-shell inconsistency.

**Theme:** none; the CSS comment states "Dark-only by design: the native shell and every browser surface render the same theme." Colour-theme persistence N/A.

### 2.6 Wiki-server hardening — job-search service ✅ (with one difference)

| Check | Result |
|---|---|
| Security headers on `/research` | nosniff, `X-Frame-Options: DENY`, no-referrer, CSP `default-src 'self'; … connect-src 'self'; frame-ancestors 'none'` ✅ |
| Traversal (5 vectors) | all 404, no leak ✅ |
| Non-loopback | allows an **explicit** `--host 0.0.0.0` (default 127.0.0.1) instead of refusing like its siblings; compensates by refusing non-loopback **clients** for run start (`403 "runs can only be started from this machine"`). Acceptable opt-in model, but different from the supervisor/study guard — noted P3 hygiene divergence. |

---

## 3. study-prep 1.5.20 — Express :5000 + Vite :5173 (checkout, Mongo up)

### 3.1 Startup evidence (as per docs/APP_SERVICE_CONTRACT.md)

- `GET http://127.0.0.1:5000/api/monitor/health` → `200 {"status":"healthy","uptime":…,"nodeVersion":"v22.23.1"}`
- `GET /api/gui/version` → `{"ok":true,"app":"study-prep","version":"1.5.20"}`
- Vite 5.4.21 ready on `http://127.0.0.1:5173` (serves `<div id="root">`), MongoDB reachable on 27017.
- Both processes started only for this QA and **stopped afterwards** (§3.7).

### 3.2 Routes/pages tested (20 URLs, all HTTP 200 SPA responses)

`/`, `/practice`, `/library`, `/assessments`, `/coding`, `/wiki`, `/handbook`, `/maintain`, `/maintain/questions`, `/maintain/sources`, `/maintain/system`, `/settings`, `/settings/ingestion`, `/settings/routing`, `/settings/observability`, `/monitor`, `/results`, `/exam` (redirect), `/ingestion` (redirect), `/no-such-route` (catch-all → home).

### 3.3 Controls exercised

| Control | Page | Result |
|---|---|---|
| nav rail (5 entries) click-through | all | ✅ every destination renders (`/`, /practice, /library, /maintain) |
| nav derives from `config/navigation.json` | all | ✅ `items` + `secondary` = `/`, /practice, /library, /maintain |
| 4 exam-mode cards (Mock/Learning/Amazon/Google/Meta) | /assessments | ✅ 5 rendered |
| Settings 4 tabs (Current Mappings / Provider Defaults / Provider Matrix / Failover & Policies) | /settings | ✅ switch without crash |
| `Refresh` | /maintain/system | ✅ no crash (data blocked — see D-1) |
| `Add link`, `Upload files`, `Find` | /maintain/sources | ⚠ dialog not observed because the page's data layer is blocked by D-1 |
| `Return Home` empty-state button | /results | ✅ navigates to `/` |
| theme / persistence | all | **none exists**; `color-scheme: dark`, body `rgb(7,7,10)` — dark-only design system, N/A |

### 3.4 D-1 · **P1 · CSP blocks the whole API layer — the web GUI reports "Backend offline" while the backend is healthy**

**Expected:** start.sh opens `http://localhost:5173`; panels read the Express API. **Actual:** the Vite dev server sends `config/security-headers.json` verbatim:

```
Content-Security-Policy: default-src 'self'; … connect-src 'self' https://cdn.jsdelivr.net; …
```

but 14 client components hard-code **absolute** `http://localhost:5000/api/...` URLs (bypassing the `/api` Vite proxy). `connect-src 'self'` = `http://localhost:5173` only → every cross-origin API fetch is refused before it leaves the browser.

Observed (fresh page per route, 1440×900):

- **232 CSP violations** across 20 page loads (4–24 per page; `/settings/observability`, `/maintain/system`, `/maintain/sources`, `/ingestion` worst at 24). Zero non-CSP page errors.
- Home renders **"BACKEND unreachable"**, "WIKI loading…", "CODING loading…", footer **"Backend offline"** — despite `/api/monitor/health` returning `200 healthy` and `/api/wiki/stats` returning `{"counts":{"concepts":260,…}}`, `/api/coding` returning 613 problems.
- Data surfaces are empty: Wiki/Coding/Settings/Observability/Monitor/Ingestion panels never populate; `#maintain/system` text length stays 611 chars before/after Refresh.

**Differential proof that this is policy, not the UI** (same browser, CSP header stripped *and* Chromium's loopback policy relaxed for the control run):

| Page | Shipped stack | Control run |
|---|---|---|
| `/` | `BACKEND unreachable` | `BACKEND v22.23.1 · up 28m 14s · 211 requests`, "Backend online" |
| `/wiki` | empty, 198 chars | 9,477 chars (Study Wiki content) |
| `/coding` | empty shell | 32,128 chars (613 problems) |
| `/settings/observability` | empty panels | 5,715 chars populated |
| console | 232 CSP errors | **0 errors** |

Screenshots: `shots/study_home.png` (shipped, "Backend offline") vs `shots/study_control.png` (control, fully populated).

**Fix direction:** switch the 14 components to relative `/api/*` (the proxy exists and is the documented intent) **or** add the API origin to `connect-src`; note Vite is only one origin — the Express-served production envelope must allow the same origin too. Secondary environment risk: current Chromium additionally enforces Local Network Access and blocks cross-origin `localhost:5000` fetches (`ERR_BLOCKED_BY_LOCAL_NETWORK_ACCESS_CHECKS`, CORS "loopback address space" denial) even with CSP removed; a same-origin/relative-URL fix avoids that class of failure entirely.

### 3.5 Other study-prep defects

- **D-2 · P2 · Empty/error states without an h1.** `/results` (direct visit, no navigation state) renders a "Return Home" empty state with **0 h1** (the `Exam Results` h1 only exists when exam state is present). `/wiki` also showed 0 h1 **in the shipped state because D-1 keeps it in its loading/error branch** (the component's h1 only renders once data arrives) — the wiki h1 gap disappears with the control run; the `/results` one is an empty-state heading gap.
- **D-3 · P3 · Typography outliers.** Ramp = micro 9 / label 10 / control 11 / body 12 / page-title 18 / kpi 20 / hero 21 (legacy remap 22→10). Observed across all pages: `9px:609 · 10px:356 · 11px:157 · 12px:44 · 13px:11 · 14px:1 · 16px:5 · 17px:2 · 18px:14 · 20px:8` — 13/14/16/17 px values sit outside the ramp (some are KPI digits). Minor.
- **h1:** 1 on 18 of 20 pages; 0 on `/wiki` and `/results` (see D-2). **Overflow: none** at 1440/1280/1024 for `/`, `/assessments`, `/settings`, `/settings/observability`, `/maintain/system`.

### 3.6 Study-prep wiki server (installed payload path, started on 127.0.0.1:8080) ✅

| Check | Result |
|---|---|
| Bind | loopback-only; `--host 0.0.0.0` without opt-in → `ERROR: refusing to serve the wiki: '0.0.0.0' is not loopback; re-run with --allow-non-loopback…` (exits before socket) |
| Headers (`/`) | `X-Content-Type-Options nosniff`, `X-Frame-Options DENY`, `Referrer-Policy no-referrer`, strict CSP (`script-src 'self' 'sha256-…'`, `object-src 'none'`, `frame-ancestors 'none'`), no interpreter build in `Server:` header ✅ |
| Valid page | `/concept/ab_testing` → 200 (real content), `HEAD /` → 200 ✅ |
| Traversal | `/concept/../../etc/passwd`, `%2e%2e%2f`, `..%2f`, unknown slugs → all **404**, no leak, single-decode slug guard ✅ |

### 3.7 Clean stop — proved

Started as managed jobs; stopped with job kill (SIGTERM to `node src/server.js`, `node vite.js`, `wiki_server.py`).

```
ss -ltn | grep -E ':(5000|5173|8080)\b'   → ALL FREE
pgrep -af "vite.js --port 5173|node src/server.js|scripts/wiki_server.py --port 8080" → none
```
The two pre-existing services (9184 supervisor-prep, 9182 job-search) were left untouched and still listening.

---

## 4. Consolidated defect register

| ID | Priority | App | Defect | Evidence |
|---|---|---|---|---|
| **D-1** | **P1** | study-prep 1.5.20 | CSP `connect-src 'self'` + hard-coded `http://localhost:5000` URLs → all API calls blocked; UI shows Backend offline / empty panels (232 CSP console errors on 20 loads; control run fully populated) | `study.json`, `study_diff*.py` output, `shots/study_home.png` vs `shots/study_control.png` |
| **S-1** | P2 | supervisor-prep 0.1.13 | "Use free-pool failover" checkbox is inert (click/Space: no state change, note stays disabled, no request) | `supervisor_extra` probe; `pf-fp-enable` |
| **S-2** | P2 | supervisor-prep 0.1.13 | Wiki pages light "paper" theme under dark console header — broken-window look; sibling app is dark | `shots/supervisor__wiki.png`, `…__results.png` |
| **S-3** | P2 | supervisor-prep 0.1.13 | Wiki index says "0 pages across 3 categories" while tier bar says "Authority Tiers (140 pages)"; runtime `SUPERVISOR_PREP_WIKI` dir empty, bundled 134 pages not seeded | curl `/wiki`, `get_tier_stats`, env of pid 1275 |
| **J-1** | P2 | job-search 0.2.14 | `/profiles` and `/settings/profiles` have no h1 (0 `<h1>`) | `jobsearch.json` |
| **S-4** | P3 | supervisor-prep | brand `/home` duplicates Home nav link | nav dump |
| **S-5** | P3 | supervisor-prep | two page-title scales (11 px strip vs 18 px); 19.5 px h2 > h1 on Mission Control; 8.5 px stats | font probe |
| **J-2** | P3 | job-search | `/results-raw/…` viewer has no h1 | `jobsearch.json` |
| **J-3** | P3 | job-search | 19.5 px `pf-subhead` h2 outlier; 16/17 px tile values off-ramp | font probe |
| **J-4** | P3 | job-search | console shell (5 destinations) vs wiki shell (13) use different headers | `jobsearch.json shells` |
| **D-2** | P2 | study-prep | `/results` empty state has no h1 (and `/wiki` loading/error state has none) | h1 DOM probe |
| **D-3** | P3 | study-prep | off-ramp 13/14/16/17 px sizes | font table |

No **P0** was found (no data loss, no crash, no destructive surprise). No app wrote data during QA; all start/confirm paths were exercised only up to **Cancel**.

---

## 5. Evidence index

- JSON: `supervisor.json` (20 pages, 20 interaction checks, nav report), `supervisor_extra.json` (nav click-through, selects, 1280/1024 overflow), `jobsearch.json` (24 pages, 26 checks, shells, overflow), `study.json` (20 pages, 14 checks, overflow), plus probe scripts in `/tmp/qa-final/*.py`.
- Screenshots: 28 `supervisor_*.png`, 34 `jobsearch_*.png`, 41 `study_*.png` under `/tmp/qa-final/shots/` (full-page, 1440×900; includes interact-state shots and the control-run contrast).
- Key files: `shots/supervisor__home.png`, `shots/supervisor__settings.png`, `shots/supervisor__wiki.png`, `shots/jobsearch__profiles.png`, `shots/jobsearch_providers_select.png`, `shots/study_home.png`, `shots/study_control.png`, `shots/study__settings_observability.png`.

---

## 6. Ten-line summary

1. **supervisor-prep 0.1.13 (9184):** all 20 served routes render, header nav is config-driven and **byte-identical on every page**, 1 h1/page, no overflow 1440/1280/1024, **0 console errors** other than the deliberate 404.
2. Its controls work (theme-less dark console): disclosures, tabs (5 MC + 4 settings), refresh, filters, selects, run-confirm dialogs **cancelled** without starting anything — except one dead switch (S-1).
3. **S-1 P2:** Mission Control "Use free-pool failover" checkbox is inert (no state change, no request, no error).
4. **S-2/S-3 P2:** the wiki surface flips to a light paper theme under the dark shell (broken-window look), and its index shows "0 pages" beside "140 authority pages" because the runtime wiki dir is empty while 134 bundled pages sit unseeded in `/opt`.
5. **job-search 0.2.14 (9182):** 24 unique pages across two coherent shells, **0 console errors**, no overflow, every interactive control I opened worked, run-confirm and folder/profile dialogs cancelled safely.
6. **J-1 P2:** `/profiles` + `/settings/profiles` have no h1 (21/24 other pages are correct); minor typography outliers on providers.
7. **study-prep 1.5.20 (5000+5173):** started exactly per APP_SERVICE_CONTRACT (health `healthy`, version `1.5.20`), 20 routes render.
8. **D-1 P1 (headline):** the shipped web stack's CSP forbids the API origin its client hard-codes (`connect-src 'self'` vs `http://localhost:5000`) — 232 CSP errors, "Backend offline", all data panels empty; a control run with CSP stripped proves the UI itself is fine (backend/wikis/coding all populate).
9. **D-2 P2:** `/results` empty state lacks an h1; `/wiki` h1 only appears once data loads. All three wiki servers are genuinely hardened (loopback-only or loopback-client guarded, security headers, traversal → 404 with no leak).
10. **All three apps were stopped cleanly after QA: ports 5000/5173/8080 are free, no leftover processes; pre-existing 9182/9184 services untouched.** Report: **/tmp/qa-final/qa-sjs.md**.
