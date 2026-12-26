# PeerForge Adverge — Browser QA Report (research 8593 / coding 8765)

**Author:** qa-rc (browser computer-use QA, Playwright + Chromium, real clicks)
**Date:** 2026-11-20 (Africa/Lagos)
**Method:** Playwright 1.64.1, Chromium headless 1248, viewport 1440×900. Every control below was clicked/typed in a real browser; DOM and computed styles were read from the live page. No product file was edited. POSTs were limited to read/validate endpoints (`/api/v3/agents/matrix`, `/api/v3/agents/health/axes`, `/api/v3/research/plan` — the plan builder is documented as model-free and the app shows the plan before any run starts). Every mutating request was either never sent (route-aborted) or refused by a `confirm()` that was dismissed. `/api/v3/research/status` was `phase=absent` before and after the session and no `POST /ask`, `/run`, `/stop`, `/review`, `/upload`, `/sources` was ever observed (`research_interact.json` → `no-run-start-check`; `coding_interact.json` → `RISKY POSTS: []`).

**Artifacts:** all screenshots in `/tmp/qa-final/shots/`; raw per-run evidence in `/tmp/qa-final/*.json` (cited inline).

---

## 1. Verdict

| App | Build | Coverage | Verdict |
|---|---|---|---|
| **research** `http://127.0.0.1:8593` | v9.10.18, commit 41a3636 (installed `/usr/lib/peerforge`) | 5/5 destinations mount, 57/57 rail entries verified (18 mount, 39 show an honest "declared but not mounted" notice), 6-mode selector, workbench, sequence strip, plan step, palette, i18n, theme, 404 | **RC FAIL — 4 P1 defects.** Navigation, empty states and the one paid path (plan) are sound, but English locale leaks French, the command palette dies after one use, the theme resets on every reload, and unknown URLs dump raw JSON. |
| **coding** `http://127.0.0.1:8765` | v9.10.20 | 8/8 surfaces, 39/39 routes mount with the correct single `<h1>`, 0 console/page errors, 0 horizontal overflow, all 10 modes selectable, sequential chain honest empty state, composer validation, filters, settings, help, inspector, theme persist | **RC PASS with P2 backlog.** No P0/P1 found. Remaining items are accessibility semantics, light-theme contrast nits and two label inconsistencies. |

No P0 (crash / blank view / data loss) was found in either app. No view was ever rendered on top of an unrelated view (max 1 active `.pf-view`, max 1 mounted panel per click; verified for all 57 research rail clicks and all 39 coding routes). No nav item leads to a blank surface.

---

## 2. Prioritized defect list

### P0 — none

### P1

| ID | App | URL | Control | Expected | Actual | Screenshot | Console error |
|---|---|---|---|---|---|---|---|
| R-01 | research | `/research`, `/runs`, `/library`, `/observatory`, `/settings` | Header vitals band (`.pf-vital-label`) with locale = English | Labels in English | **Labels are French on every destination** in the English locale: `PHASE`, `TOUR`, `ENREGISTREMENTS`, `DÉPENSE`, `RÉFUTATION`, `PROFONDEUR`, `BUDGET DE RÉCUPÉRATION`, `MOTIFS` (research); `SESSION EN COURS`, `EXÉCUTIONS ENREGISTRÉES`, `ILLISIBLE` (runs); `SOURCES`, `PRÊT`, `PAS PRÊT`, `PAGES DU WIKI`, `SHELF SIZE` (library); `ACTIVÉ`, `ROUTABLE`, `EFFECTIF`, `CLÉS PRÉSENTES`, `CLÉS MANQUANTES`, `ROUTAGE` (settings); `P50`, `ERREURS`, `DÉBIT`, `ÉCHANTILLONS` (observatory). Root cause is in the shipped dictionary: the `en` block of `gui/frontend/i18n.js` carries the French `vitals.label.*` strings. | `shots/research-00-home.png`, `shots/research-10-destination-runs.png`, `shots/light-research-settings.png` | none |
| R-02 | research | `/research` | Command palette: header `Ctrl K` button and `Ctrl/Cmd+K` | Opens/closes on every use | **Opens once, then can never be reopened in the same page load.** Click → open; `Escape` or click-outside → close; click button again → nothing (`window.AdvergePalette.isOpen()` stays `false`, overlay stays `hidden`). `Ctrl+K` behaves identically (3rd press does nothing). Cause: `Palette.prototype.open()` calls `build()`, which returns `false` once the root exists, so the early-return fires before `hidden=false`. | `shots/research-palette-open.png`, `shots/research-palette-reopen-failed.png` | none |
| R-03 | research | any deep link / reload, e.g. `/research` → toggle light → reload | Header `Theme` button | Theme persists across reload (its own tooltip says "stored in this browser only"; localStorage `pf-theme=light` is written) | **After reload the page is dark again**, `document.documentElement` has no `data-theme`, while `localStorage.pf-theme = "light"`. The stored theme is never applied at boot (`AdvergeNav.initTheme()` exists but is never called by `boot.js`). Reproduced with 1.5 s and 4.5 s settle time. | `shots/theme-research-light.png` (light applied), `shots/theme-research-reload-light.png` (dark after reload with `pf-theme=light`) | none |
| R-04 | research | `/does-not-exist` (any unknown top-level route) | Direct URL / dead link | App-rendered "Not found" view with navigation (the coding build does this) | **Raw JSON in the browser's JSON viewer**: `{"status": 404, "error": "not_found", "path": "/does-not-exist"}`. No shell, no `<h1>`, no nav, no status strip — user is stranded and must use browser Back. | `shots/research-404.png` | `Failed to load resource: the server responded with a status of 404 (Not Found)` (console.error) |


### P2

| ID | App | URL | Control | Expected | Actual | Screenshot | Console |
|---|---|---|---|---|---|---|---|
| R-05 | research | `/research` | `Ask and run` submit | Disabled until a task is written — this is the button's own `title`/`aria-disabled` | With an **empty** textarea the button is **enabled** (`disabled=false`, `aria-disabled` removed). `sequenceSubmitGate()` force-enables it on every render; only the sequence-count gate is implemented. A click is stopped by a later JS check, but the visual/ARIA gate lies. | `shots/research-00-home.png`; `research_interact.json` → `sequential-submit-gate-empty-task` | none |
| R-06 | research | `/research` | Workbench `Toggle` collapse button | Label/ARIA flips Collapse → Expand | Height does change (1244→870 px) but the button text stays **`TOGGLE`** and `aria-label` stays **`Collapse research panel`** while collapsed — a screen reader is told to collapse something already collapsed. Generic text "TOGGLE" is not an action label. | `shots/research-collapsed.png` | none |
| R-07 | research | `/research#ingest` (and any unbuilt rail item) | Rail `Declared, not in this build` disclosure | Group stays open so the next declared item can be chosen | Selecting an unbuilt item **re-renders the rail with the group collapsed** (`details.open` false). The next 4 unbuilt items became unclickable (4 × 6 s click timeouts in the walk) until the group is re-expanded. | `shots/research-rail-Research-UNBUILT-notice.png`; `research_walk.json` (4 `CLICK FAILED` rows) | none |
| R-08 | research | `/research` → Mode `Swarm · Sequential` | Sequence strip `Add harness` picker / pool loader | Pool = matrix-schedulable harnesses (API returns `["opencode","prime-agent"]`) with Add/Remove/reorder and duplicate prevention | Strip says **"POOL UNAVAILABLE: THE ACTIVE POOL HAS NO SCHEDULABLE HARNESS"** and never renders the Add-harness row or chips; the follow-on advice **"select at least two harnesses"** is self-contradictory when nothing is selectable. Cause: the second read `/api/v3/agents/status` returns `entries: []` because the installed data dir has no `agents.yaml` (`/var/lib/peerforge/agents.yaml exists:false`), so `accepted = pool ∩ declared = []`. Typed sequences do work: chips, ↑/↓ reorder (both directions), × remove, `E_SEQ_DUPLICATE_HARNESS` refusal and the <2-chip submit gate all verified. | `shots/research-sequential-strip.png` | none |
| R-09 | research | `/research` | `Rotate cycle` button; `Refuse on a high-confidence blind spot` checkbox | Mutating controls ask for confirmation | Both **fire a write immediately with no dialog**: `POST /api/v3/research/magero/rotate` and `POST /api/v3/research/blind-spots/refuse` were observed (route-aborted in QA) with zero `dialog` events recorded. The checkbox persists server state on a single click. | `shots/research-00-home.png` | none |
| R-10 | research | `/research`, `/settings` | Data tables | Accessible name (caption/aria-label) | All 4 research tables (measurements table, 3 settings matrix/provider tables) have `<th>` headers but **no `caption`, no `aria-label`, no `role`** — an unnamed table to assistive tech. (The coding app captions every table; this is a research-only gap.) | `shots/research-10-destination-settings.png` | none |
| R-11 | research | `/settings`, `/research/sources` | 6 × provider `model id` inputs; sources "paste links" textarea; sources shelf filter | Programmatic label | Settings inputs have only `placeholder="model id"`, **no `<label for>`, no `aria-label`, no `title`** (`focusablesWithoutName: 6`). The Sources paste-links textarea and the shelf filter are likewise placeholder-only (no `aria-label`/label/`title`). | `shots/research-10-destination-settings.png` | none |
| R-12 | research | light theme, `/research` | `Ask and run` button text | WCAG AA ≥ 4.5:1 (10.5 px text) | **4.48:1** — `#0B6BCB` on `#ECECF2`. Marginal but below AA. (Dark theme is ~8:1.) | `shots/theme-research-light.png` | none |
| R-13 | research | `/research` locale `fr` | Language switch | Consistent French, or documented English | Mostly translated (nav, rail, h1, status strip, 4 hub steps), but mixed: hub advice sentence stays English ("Choose how much scrutiny this needs") — documented partial scope — and the status strip says **"fournisseurs: 1 configurés"** (should be "1 configuré"). `meta`/build text remains English. | `shots/research-i18n-fr.png` | none |
| R-14 | research | `/research` | Mode select | Title says mode "is also the URL" | URL never changes when selecting any of the 6 modes (`location.href` stays `/research` for all). Documentation/UI promise mismatch. | — (JSON: interaction probe) | none |
| C-01 | coding | every surface, e.g. `#/overview/home`, `#/sources/library` | Surface sub-nav tabs (`Home/Activity/Fleet`, `Library/Add/Patterns`, `All/Graph/Experiments/…`) | `role=tablist` + `role=tab` + `aria-selected` | Sub-nav is `<div role="group">` with plain `<button class="pf-tab">`; **no role, no aria-selected, no aria-current**. (Settings section tabs *do* implement the ARIA pattern correctly, so the gap is the shared `.pf-tab` component.) | `shots/coding-overview-home.png` | none |
| C-02 | coding | `#/runs/all`, `#/review/queue`, `#/sources/add` | Runs status `<select>` + "Search runs"; review "Filter ref, agent, risk"; sources file input | Programmatic name | All have **no label/aria-label/title** (placeholder only, `aria:null, label:null`). | `shots/coding-runs-all.png`, `shots/coding-review-queue.png`, `shots/coding-sources-add.png` | none |
| C-03 | coding | light theme | Muted micro-labels, breadcrumb separator, skip-link focus | AA 4.5:1 (pervasive text) | `--pf-muted #6A6A80` on `#ECECF2` = **4.48:1** on every micro label (`.pf-micro` × dozens per page); breadcrumb `/` = **2.37:1**; focused skip link = **3.17:1** (`#0B0B14` on `#0B5FBF`). Dark theme passes. | `shots/theme-coding-light.png`, `shots/light-coding-#_overview_home.png` | none |
| C-04 | coding | `#/runs/all` + a selected run | Registry/inspector primary action "Open run" | A control labelled "Open run" | After selecting a row the actual open control is **"Open in Work"**; no "Open run" control exists. Functionally equivalent, but the inspector's primary-action promise and label differ. | `shots/coding-runs-all.png`, `shots/probe-runs-row-detail.png` | none |
| C-05 | coding | `#/work/swarm_sequential` | Disabled `Submit task` | Disabled control explains why (aria-describedby/title) | Button is correctly disabled in sequential mode, but has **no `title`, no `aria-describedby`, no `aria-disabled`**; the CLI explanation is only nearby prose. Screen-reader users get an unexplained disabled control. | `shots/coding-work-swarm_sequential.png` | none |
| C-06 | coding | `#/settings/providers` (narrow card layout) | Provider card meta line | Truncated value discoverable | `OpenAI Chat Completions · https://openrouter.ai/api/v1` clipped (scrollWidth 292 vs clientWidth 262) with **no `title`** (unlike research's clipped rows, which all carry `title`). Reproduced in the typography sweep; not clipped at the widest layout. | `shots/coding-settings-providers.png` | none |

**Deliberate non-defects (checked, no action):** research's 39 "declared, not in this build" rail entries are not dead links — each renders a clear, honest notice ("… IS DECLARED BUT NOT MOUNTED IN THIS BUILD") with the inspector marking `mount: declared, not mounted`; the coding build's empty views are honest ("no blind-spot store is wired in this build", "No chain recorded.", "Nothing extracted yet."); both apps' clipped text is truncated with full text in `title` (research) except C-06.

---

## 3. Coverage — every destination and rail item clicked

### research (5 destinations, 57 rail entries, 90 declared routes)

| Destination | Rail entries | Built / mounted | Declared-not-built notice | Blank/dead | Console/page errors |
|---|---|---|---|---|---|
| Research | 7 (Ask and run, Curated sources, + 5 declared) | 2 (`research` workbench, `sources` workspace) | 5 | 0 | 0 |
| Runs | 12 | 3 (`agents-view`, `collab`, `admission`) | 9 | 0 | 0 (only SSE `ERR_ABORTED` on navigation) |
| Library | 11 | 2 (`docs`, `scheduled-compaction`) | 9 | 0 | 0 |
| Observatory | 23 | 7 (`observability`, `integrity`, `architecture`, `distributed`, `chaos`, `testing`, `security-supply-chain`) | 16 | 0 | 0 |
| Settings | 4 | 4 (`settings`, `matrix-config`, `dx`, `deployment`) | 0 | 0 | 0 |
| **Total** | **57** | **18** | **39** | **0** | 11 requestfailed, all `net::ERR_ABORTED` (EventSource streams aborted by navigation — benign) |

- Every built panel replaces the previous mount (max 1 active panel; no stacking). Every unbuilt panel shows the notice, not a blank panel.
- Header nav: all 5 destinations click through to the right path, `pf-active` follows, `<h1>` matches destination.
- Rail filter (`Filter surfaces`): typing "source" → 1 of 7 visible ("Curated sources"); "zzzz" → live "No surface here matches that."; `Escape` clears and restores 7.
- Palette: opens (role=dialog, aria-modal, aria-label "Command palette", focused search input), filters contextually ("admission" → Admission control/RUNS + Admission and fitness/OBSERVATORY), Enter navigates to `/runs#admission`, Escape/click-outside closes — but see R-02.
- Deep links work: `/observatory#pattern-observatory` renders the Observatory view + honest unbuilt notice; `/research/sources` mounts the Curated sources workspace; clicking the hub "Open" link for Patterns goes to the unbuilt notice (honest).

### coding (8 surfaces, 39 sub-routes + not-found)

| Surface | Sub-routes tested | Result |
|---|---|---|
| Overview | home, activity, fleet | mount, `<h1>Overview`, tabs switch, no errors |
| Work | all 10 modes (`swarm_solo`, `relay`, `sequential`, `convergence`, `sidekick`, `verifier`, `reviewer`, `batch`, `rsi`, `system`) | 10/10 selectable via `select[data-testid=mode-select]` and via URL; header MODE + route update; `<h1>Work` |
| Sources | library, add, patterns | mount; empty states honest; tabs Files/Images/Links/Text switch |
| Review | queue, history, conversations | mount; 0 pending, page size 100 |
| Runs | all, graph, experiments, time-travel | mount; filters + search + paging work; row selection + Enter works |
| Quality | invariants, checks, blind-spots, ablation, calibration, research | mount; honest "no … recorded in this build" |
| Cost | today, modes, budget, pareto | mount |
| Settings | appearance, behaviour, providers, data, advanced, about | mount; section tabs have proper ARIA tabs |
| Not found | `#/does-not-exist/xyz`, `#/nope/deep` | styled "Not found · route" view, keeps the address, gives Overview/Work/Help links |

39/39 routes: correct single `<h1>`, non-empty surface host, **0 console errors, 0 page errors, 0 HTTP≥400, 0 horizontal overflow** (`coding_walk.json`).

---

## 4. Buttons / selects / form verification

**research**
- Working: `Add files` (opens a multi-file chooser), `Add links` (opens "PASTE LINKS, ONE PER LINE" + `Fetch and add`/`Cancel`), `More` (opens Reload shelf / Show removed / Extract patterns), `Theme` (dark→light→auto→dark; applies to body/panels/rail/header; persisted value written), locale select (en↔fr, persisted `peerforge-locale`, survives reload), `Ctrl K` button (first open only), `Refresh` (POST status + GET facts, re-renders state), hub `Open` links, vitals route link (`standard` → `/research#research`), status-strip links, `Options` disclosure, `Toggle` collapse, rail filter, `Stop`/`Inject` correctly hidden when idle, `Ask and run` (opens plan, see below), `Approve and run`/`Cancel` plan buttons, sequence strip Remove/↑/↓/duplicate-refusal/submit gate.
- **Plan-before-run verified without starting a run:** with a task typed, `Ask and run` POSTs `/api/v3/research/plan` (model-free builder) and renders **"PLAN FOR THIS RUN"** with 2 contextual questions (population, time horizon), defaults shown, and `Approve and run` / `Cancel`. `Cancel` dismisses; no `/ask` request is sent (`research_interact.json`).
- Sequence strip (Swarm·Sequential): strip appears, `Options` auto-opens, order label "Ordered sequence (blank: none; step 1 first)", typed `opencode, prime-agent` renders `Step 1 · opencode unknown pending ↑ ↓ ×` / `Step 2 · prime-agent …`; reorder up/down updates both chips and the hidden/visible input; `×` removes and the gate disables submit at 1 chip; duplicate `opencode, opencode` marks `#2 … duplicate` and submit refuses with `E_SEQ_DUPLICATE_HARNESS: opencode is already step 1; it cannot also be step 2`; switching back to Convergence hides the strip.
- Mode select: 6 contextual modes, each title explains agents/critique; selection persists; page reacts (strip on sequential) — but URL does not change (R-14).
- Depth/Output/Run-mode selects: all options select and persist in the form; no page-level reaction until a run (expected).
- Source types: 7 checkboxes, toggle reactively; 5 default checked.
- Destructive presence verified, never confirmed: `Stop` (hidden, "ends the active run…"), `Inject` (hidden), `Pause` on Agents ("Holds at the round boundary; drafts are kept"), matrix on/off toggles, `Rotate cycle` (R-09), `Refuse…` (R-09), `Stop chain`/`Apply` (hidden/disabled).
- 404: see R-04.

**coding**
- Working: `Theme` (dark↔light; html `data-theme`; persisted in `pf.preferences`; survives reload; aria-label flips "Switch to light theme"/"Switch to dark theme"), `Inspector` (hides/shows; aria-label flips Hide/Show), `Help` (dialog with `aria-labelledby`, 14 topics, topic click renders content, Close button, `Alt+H` opens/closes, `Escape` closes), sub-nav tabs, `Start a run`/`Open quality` (navigate), row selection (click + keyboard `Enter`), `Show all runs`, `Previous/Next`, `Graph metrics`, `Open in Work`, `Refresh`, `Refresh chain` (honest empty state retained), `Save budget`/`Clear budget`/`Export preferences` presence-only, run filters + search, Settings section tabs, the four appearance selects.
- **Composer (never submitted):** empty → click `Submit task` shows inline "Task description is required." and sends nothing; typing 82 chars updates `82 / 20000`, checklist flips `[—] required → [OK] 82 / 20000 chars`, submit stays enabled; clearing resets count/checklist. `Add references` navigates to Sources/Add. Session draft is kept in `sessionStorage`.
- **Sequential Work:** `Submit task` correctly disabled; visible CLI note "The ordered sequence is a CLI input: adverge run --sequence a,b,c --mode swarm_sequential…"; `SEQUENTIAL CHAIN · no chain` region renders "No chain recorded. No sequential run has written a chain record yet…" — honest empty state, no fake status.
- **Confirmations:** `Stop run` (danger) is disabled for a BLOCKED run (correct, nothing to confirm); `Clear local data` opens native confirm "Clear local preferences and the saved Work draft?" → dismissed in QA, preferences unchanged. `Clear budget` has no confirm (observed in source; not clicked).
- `ADVANCED` in the Runs/Quality sub-nav is a `<details>` disclosure whose menu exposes "Time travel" (and the four quality overflow routes) — opening it and choosing a menu item was verified. `Got it` dismisses the Overview explainer and stores `orientationDismissed:true` (re-checked after reload: stays dismissed).
- Per-surface control inventory: Review queue = 0 pending, filters only, no Approve/Reject offered (correct); Sources = Mine/Discovered/Add references; Cost = Today/Modes/Budget + Save/Clear budget; Work = Add references/Submit task.

---

## 5. Colour theme

| Check | research | coding |
|---|---|---|
| Toggle applies to body/panels/text | ✅ dark `#1E1E24/#E8E8F0` → light `#F4F4F7/#17171F`, panels `#282834`→`#FFFFFF`, rail/header follow | ✅ dark `#0F0F1A/#F8F8F2` → light `#F6F6FA/#1A1A2E` |
| No unstyled/mismatched element | ✅ scan of all visible text leaves found no dark surface left in light mode (only intentional active-nav blue) | ✅ same; only active-nav/skip-link blue |
| Persists across reload | ❌ **R-03** | ✅ reload stays light (`pf.preferences` re-applied before first paint) |
| Readable contrast | ✅ except 4.48:1 on `Ask and run` (R-12) | ⚠️ light theme: micro labels 4.48:1, crumb `/` 2.37:1, focused skip link 3.17:1 (C-03) |
| Density / motion / contrast (coding) | — | ✅ Compact → `--pf-fs-body` 11→10 px, `body` 10 px; Contrast "More" → `data-contrast=more`, `--pf-muted` raised to `#F8F8F2`; Motion "Reduced" → `data-reduced-motion=true`; all persisted |

Evidence: `theme_research.json`, `theme_coding.json`, `light_audit.json`, `shots/theme-*`.

---

## 6. Typography

Declared ramps — research: **9.5 / 10.5 / 12.5 / 15 / 21 px** (`density.css`); coding: **9 / 10 / 11 / 13 / 18 px** (+ compact override body 10/data 9; `shell.css`). Measured with computed `font-size` on every visible leaf (`typo_research.json`, `typo_coding.json`).

| App | Page | Leaves | Size distribution | Off-ramp | Clipped (with `title`?) | Genuine glyph overlap | Button text > control |
|---|---|---|---|---|---|---|---|
| research | `/research` | 120 | 9.5:44 · 10.5:38 · 12.5:32 · 15:5 · 21:1 | 0 | 1 (build stamp — title ✅) | 0 | 0 |
| research | `/runs` | 148 | 9.5:45 · 10.5:74 · 12.5:23 · 15:5 · 21:1 | 0 | 2 (row-meta + build stamp — titles ✅) | 0 | 0 |
| research | `/library` | 84 | 9.5:38 · 10.5:24 · 12.5:17 · 15:4 · 21:1 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/observatory` | 163 | 9.5:80 · 10.5:46 · 12.5:19 · 15:11 · 21:7 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/settings` | 233 | 9.5:71 · 10.5:139 · 12.5:14 · 15:8 · 21:1 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/research#sources` | 65 | 9.5:22 · 10.5:21 · 12.5:17 · 15:4 · 21:1 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/runs#agents-view` | 161 | 9.5:45 · 10.5:75 · 12.5:35 · 15:5 · 21:1 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/runs#admission` | 96 | 9.5:38 · 10.5:25 · 12.5:28 · 15:4 · 21:1 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/observatory#observability` | 185 | 9.5:80 · 10.5:49 · 12.5:38 · 15:11 · 21:7 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/observatory#integrity` | 120 | 9.5:44 · 10.5:35 · 12.5:34 · 15:6 · 21:1 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/settings#matrix-config` | 126 | 9.5:37 · 10.5:58 · 12.5:22 · 15:8 · 21:1 | 0 | 2 (titles ✅) | 0 | 0 |
| research | `/library#docs` | 95 | 9.5:38 · 10.5:27 · 12.5:25 · 15:4 · 21:1 | 0 | 2 (titles ✅) | 0 | 0 |
| coding | `#/overview/home` | 204 | 9:154 · 10:29 · 11:12 · 18:9 | 0 | 2 (`.pf-visually-hidden` captions — expected) | 0 | 0 |
| coding | `#/work/swarm_sequential` | 260 | 9:190 · 10:47 · 11:18 · 18:5 | 0 | 3 (visually-hidden) | 0 | 0 |
| coding | `#/sources/add` | 171 | 9:134 · 10:20 · 11:15 · 18:1 | 1 `13.33px` on a **visually-hidden file input** (UA default — not visible text) | 2 (visually-hidden) | 0 | 0 |
| coding | `#/review/queue` | 183 | 9:152 · 10:12 · 11:13 · 18:6 | 0 | 1 (visually-hidden) | 0 | 0 |
| coding | `#/runs/all` | 198 | 9:153 · 10:23 · 11:17 · 18:5 | 0 | 2 (visually-hidden) | 0 | 0 |
| coding | `#/quality/invariants` | 211 | 9:154 · 10:40 · 11:12 · 18:5 | 0 | 2 (visually-hidden) | 0 | 0 |
| coding | `#/cost/today` | 178 | 9:144 · 10:15 · 11:13 · 18:6 | 0 | 1 (visually-hidden) | 0 | 0 |
| coding | `#/settings/appearance` | 226 | 9:165 · 10:32 · 11:21 · 13:1 · 18:7 | 0 | 3 (visually-hidden) | 0 | 0 |
| coding | `#/settings/providers` | 209 | 9:166 · 10:16 · 11:19 · 13:1 · 18:7 | 0 | 2 (visually-hidden; plus provider-meta clip, C-06) | 0 | 0 |

**Reading:** both ramps are respected on every page — research uses exactly its five sizes, coding exactly its five (13 px only where a title token is declared). No button text overflows its control, no control clips its label. The 4 research "overlaps" detected by the geometry scan in `/settings` and similar are box-level overlaps from (a) the native `title` tooltip that the automation cursor leaves on screen and (b) full-width `<h2>` boxes that contain their right-aligned state badge; screenshots confirm no glyph collision. Page titles/ledes sit flush with their page container by design (no padding failure). The only truncations are the status-strip build stamp and inspector meta rows, all of which expose the full string in `title`.

---

## 7. Accessibility sanity

| Check | research | coding |
|---|---|---|
| Exactly one visible `<h1>` per view | ✅ 1 on /research, /runs, /library, /observatory, /settings and every mounted surface | ✅ 1 on all 39 routes + not-found (other destination `<h1>`s exist in DOM but are `[hidden]`/`display:none`, excluded from the a11y tree) |
| Focus visible on Tab | ✅ every stop has a 2 px solid outline (skip link → brand → destinations → Ctrl K → Theme → locale → vitals → filter → rail links → disclosure) | ✅ every stop has 2 px solid `rgb(88,166,255)`; the shell focuses `main#pf-surface-host` on mount, so Tab starts at the sub-nav (skip link remains a valid programmatic target, off-screen `-9999px`, reveals on focus) |
| Composer labelled | ✅ `<label for="pf-ask-task">What should it investigate?</label>` + `title` | ✅ textarea `aria-label="Task description"` + visible `TASK DESCRIPTION` label |
| Sequence strip ARIA | ✅ `role=list` "Selected harnesses in order", chips with named buttons, two `aria-live=polite` status/error lines, `role=alert` error | n/a (CLI-only note; chain region is a labelled region with `role=status` strip) |
| Tables | ⚠️ headers only; **no caption/aria-label** (R-10) | ✅ every table has a `<caption>` ("Five most recent runs", "Harness routes", "Recent runs", …) |
| Live regions | ✅ `aria-live=polite` on run indicator, rail filter count, panel state, sequence status; `role=alert` on sequence error | ✅ `role=status aria-live=polite` present on overview; status bar `role=contentinfo` |
| Landmarks | ✅ main ×1, nav ×2, header; skip link `#main` | ✅ main ×1, nav ×1, banner; skip link `#pf-surface-host` |
| Tabs semantics | n/a | ⚠️ settings sections correct; **surface sub-navs missing role/aria-selected** (C-01) |
| Unnamed controls | ⚠️ 6 model-id inputs on /settings (R-11) | ⚠️ runs search/select, review search, sources file input (C-02) |
| Duplicate ids | 0 | 0 |
| Help dialog | n/a | ✅ `role=dialog aria-modal aria-labelledby=pf-help-title`, Close, Escape/Alt+H |

---

## 8. Console / network errors observed

| App | Where | Text | Verdict |
|---|---|---|---|
| research | every rail navigation | `http://127.0.0.1:8593/api/v3/{…}/stream :: net::ERR_ABORTED` (11 events) | Benign: EventSource aborted by the next navigation; no user-visible error |
| research | `/does-not-exist` | `Failed to load resource: the server responded with a status of 404 (Not Found)` + `requestfailed` for the document | Part of R-04 |
| coding | all 39 routes + all interactions | **none** (0 console, 0 pageerror, 0 HTTP≥400) | Clean |

No uncaught page exceptions occurred in either app.

---

## 9. Screenshot index (each distinct view)

- research: `research-00-home.png`; `research-10-destination-{research,runs,library,observatory,settings}.png`; `research-rail-<Dest>-<panel>.png` for all 18 mounted panels (e.g. `research-rail-Runs-agents-view.png`, `research-rail-Observatory-observability.png`, `research-rail-Settings-matrix-config.png`, `research-rail-Library-docs.png`); `research-rail-Research-UNBUILT-notice.png`; `research-sources-view.png`; `research-i18n-fr.png`; `research-sequential-strip.png`; `research-sequential-plan.png`; `research-plan-step.png`; `research-settings-tabs.png`; `research-404.png`; `research-palette-open.png`; `research-palette-reopen-failed.png`; `research-collapsed.png`; `theme-research-{dark-default,light,auto,dark-again}.png`; `theme-research-reload-light.png`; `light-research-*.png`.
- coding: `coding-00-home.png`; `coding-{overview,work,sources,review,runs,quality,cost,settings}-<sub>.png` for all 39 routes (incl. `coding-work-swarm_sequential.png`, `coding-work-sequential-full.png`); `coding-not-found.png`; `coding-help-open.png`; `coding-work-typed.png`; `coding-theme-light.png`; `coding-settings-light-compact.png`; `coding-settings-reload-persist.png`; `light-coding-*.png`; `probe-runs-row-detail.png`.

---

## 10. Limitations

- Read-only posture: no run was started (research plan POST only pre-run, model-free; coding composer submitted only with an empty/invalid task so no `/run` left the browser — verified with request capture). Paid paths and list mutations were therefore not exercised to completion; destructive controls were verified by presence + confirm/dismiss (where a confirm exists).
- The research sequence-pool failure (R-08) could not be worked around from the browser: the installed data directory has no `agents.yaml`, so the picker remains empty. Typed-sequence behaviour was still fully exercised.
- The research workbench tree/report/evidence tabs (PART 373) could not be exercised because no research session exists in the installed build; with no session the workbench renders its documented "NO RESEARCH SESSION / Paste a paper URL…" empty state and never mounts the tabs (`research-workbench.js` returns before `shell()` when `state.session` is absent). This is an honest empty state, not a blank panel, but the tab interaction itself remains untested.
- No responsive/mobile pass was performed (requirement was 1440×900 console views). No horizontal overflow at that viewport on any of the 56 views checked.
